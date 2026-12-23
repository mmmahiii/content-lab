"""Wires the factory's parts together once per process."""

from __future__ import annotations

import os
from contextlib import suppress
from dataclasses import dataclass, replace
from typing import Any

from content_lab_factory.assets.bank import AssetBank
from content_lab_factory.assets.maker import AssetMaker
from content_lab_factory.assets.resolve import AssetResolver
from content_lab_factory.backups import finish_interrupted_restore
from content_lab_factory.config import FactoryConfig
from content_lab_factory.db import Database
from content_lab_factory.eyes import EyesStore
from content_lab_factory.keys import KeyStore
from content_lab_factory.models import MODEL_OPTIONS
from content_lab_factory.models import SETTING as MODEL_SETTING
from content_lab_factory.models import describe as describe_models
from content_lab_factory.pilot.pages import PageStore
from content_lab_factory.pilot.schedule import Pilot
from content_lab_factory.providers.images import ImageProvider, build_image_provider
from content_lab_factory.providers.llm import ClaudeWriter
from content_lab_factory.providers.openai_llm import OpenAIWriter, RoutedWriter
from content_lab_factory.reels.line import ReelLine
from content_lab_factory.reels.templates import TemplateStore
from content_lab_factory.sounds import ensure_pack
from content_lab_factory.spend import SpendGuard


@dataclass
class Factory:
    config: FactoryConfig
    db: Database
    spend: SpendGuard
    bank: AssetBank
    resolver: AssetResolver
    maker: AssetMaker
    writer: RoutedWriter
    templates: TemplateStore
    line: ReelLine
    pages: PageStore
    pilot: Pilot
    keys: KeyStore
    eyes: EyesStore
    base_env: dict[str, str]
    image_provider_fixed: bool = False

    @classmethod
    def build(
        cls,
        config: FactoryConfig | None = None,
        *,
        image_provider: ImageProvider | None = None,
        llm_client: Any | None = None,
        resume: bool = True,
    ) -> Factory:
        config = config or FactoryConfig.from_env()
        keys = KeyStore(config.data_dir)
        base_env = dict(config.env)
        config = replace(config, env=keys.merged_env(config.env))
        if "anthropic" in keys.saved():
            # A key saved in Settings also reaches Quick Reel after a restart.
            _share_claude_key_with_quick_reel(config.env.get("ANTHROPIC_API_KEY"))
        # Before anything creates or reads the media folder: a restore may have been cut short.
        finish_interrupted_restore(config.data_dir)
        config.files_dir.mkdir(parents=True, exist_ok=True)
        db = Database(config.db_path)
        # Models chosen on the Settings page win over the defaults.
        config = replace(
            config,
            llm_model=str(db.get_setting("llm_model", config.llm_model)),
            image_model=str(db.get_setting("image_model", config.image_model)),
        )
        spend = SpendGuard(
            db,
            usd_to_gbp=config.usd_to_gbp,
            default_cap_gbp=config.default_monthly_cap_gbp,
            default_reel_cap_gbp=config.default_reel_cap_gbp,
            tz=config.timezone,
        )
        spend.settle_unfinished()
        bank = AssetBank(
            db, config.files_dir, ffmpeg_bin=config.ffmpeg_bin, ffprobe_bin=config.ffprobe_bin
        )
        ensure_pack(bank, db)
        provider = image_provider or build_image_provider(config)
        resolver = AssetResolver(bank)
        maker = AssetMaker(db=db, bank=bank, provider=provider, spend=spend)
        claude = ClaudeWriter(
            spend=spend,
            model=config.llm_model,
            enabled=config.has_anthropic,
            client=llm_client,
            api_key=config.env.get("ANTHROPIC_API_KEY") or None,
        )
        # Claude writes by default; ChatGPT once an OpenAI key is added and chosen (Settings).
        writer = RoutedWriter(
            claude,
            OpenAIWriter(
                spend=spend,
                api_key=None if llm_client is not None else (config.env.get("OPENAI_API_KEY") or None),
            ),
            db,
        )
        templates = TemplateStore(db)
        templates.ensure_starters()
        templates.archive_non_text()
        eyes = EyesStore(db=db, files_dir=config.files_dir, writer=writer, templates=templates)
        line = ReelLine(
            config=config,
            db=db,
            bank=bank,
            resolver=resolver,
            maker=maker,
            writer=writer,
            templates=templates,
            eyes=eyes,
        )
        line.resume_interrupted(run=resume)
        pages = PageStore(db=db, files_dir=config.files_dir, writer=writer, bank=bank, maker=maker)
        pages.ensure_test_page()
        pilot = Pilot(db=db, pages=pages, line=line, tz=config.timezone)
        return cls(
            config=config,
            db=db,
            spend=spend,
            bank=bank,
            resolver=resolver,
            maker=maker,
            writer=writer,
            templates=templates,
            line=line,
            pages=pages,
            pilot=pilot,
            keys=keys,
            eyes=eyes,
            base_env=base_env,
            image_provider_fixed=image_provider is not None,
        )

    def apply_keys(self) -> None:
        """Pick up keys saved in Settings straight away (no restart)."""

        env = self.keys.merged_env(self.base_env)
        self.config = replace(self.config, env=env)
        self.line.config = self.config
        self.writer.use_key(env.get("ANTHROPIC_API_KEY") or None, enabled=self.config.has_anthropic)
        self.writer.use_openai_key(env.get("OPENAI_API_KEY") or None)
        if not self.image_provider_fixed:
            self.maker.provider = build_image_provider(self.config)
        _share_claude_key_with_quick_reel(env.get("ANTHROPIC_API_KEY"))

    def set_models(self, choices: dict[str, str | None]) -> None:
        """Switch the Claude and/or Gemini model (from Settings), without a restart."""

        chosen = {name: model for name, model in choices.items() if model is not None}
        for name, model in chosen.items():  # check everything before saving anything
            if model not in {m for m, _ in MODEL_OPTIONS.get(name, [])}:
                raise ValueError(f"unknown model: {model}")
        for name, model in chosen.items():
            self.db.set_setting(MODEL_SETTING[name], model)
            self.db.log_event("network", "model_changed", {"which": name, "model": model})
        self._use_saved_models(self.config)

    def after_restore(self) -> None:
        """Bring what start-up set up in line with the data that was just put back."""

        self._use_saved_models(FactoryConfig.from_env(self.base_env))
        ensure_pack(self.bank, self.db)
        self.templates.ensure_starters()
        self.templates.archive_non_text()
        self.pages.ensure_test_page()

    def _use_saved_models(self, defaults: FactoryConfig) -> None:
        self.config = replace(
            self.config,
            llm_model=str(self.db.get_setting("llm_model", defaults.llm_model)),
            image_model=str(self.db.get_setting("image_model", defaults.image_model)),
        )
        self.line.config = self.config
        self.writer.model = self.config.llm_model
        if not self.image_provider_fixed:
            self.maker.provider = build_image_provider(self.config)

    def models(self) -> dict[str, Any]:
        return describe_models(
            {"anthropic": self.config.llm_model, "gemini": self.config.image_model},
            self.config.usd_to_gbp,
        )

    def capabilities(self) -> dict[str, Any]:
        """What works right now, in plain words for the control panel."""

        return {
            "image_maker": {
                "provider": self.maker.provider.name,
                "model": self.maker.provider.model,
                "real": not self.maker.is_placeholder,
                "note": (
                    "Free stand-in images (marked as placeholders). Add a Gemini key in Settings to make"
                    " real backgrounds and cast."
                    if self.maker.is_placeholder
                    else f"Real images with {self.maker.provider.model}."
                ),
            },
            "writer": {
                "model": self.writer.model,
                "real": self.writer.enabled,
                "provider": self.writer.active_name,
                "preferred": self.writer.preferred,
                "note": _writer_note(self.writer),
            },
        }


def _writer_note(writer: RoutedWriter) -> str:
    if not writer.enabled:
        name = "ChatGPT" if writer.preferred == "openai" else "Claude"
        return f"Add a {name} key in Settings to write plans and hooks. Built-in drafts are active."
    name = "ChatGPT" if writer.active_name == "openai" else "Claude"
    note = f"{name} ({writer.model}) writes plans, reads pictures and talks for the NPCs."
    if writer.preferred == "openai" and writer.active_name != "openai":
        note += " ChatGPT is chosen, but there's no OpenAI key yet, so Claude is used."
    return note


def _share_claude_key_with_quick_reel(key: str | None) -> None:
    """Quick Reel reads its Claude key from the process environment."""

    if key:
        os.environ["ANTHROPIC_API_KEY"] = key
    else:
        os.environ.pop("ANTHROPIC_API_KEY", None)
    with suppress(Exception):  # Quick Reel is optional
        from content_lab_quick_reel import server as quick_reel

        quick_reel._llm.cache_clear()
