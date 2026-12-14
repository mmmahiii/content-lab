"""Wires the factory's parts together once per process."""

from __future__ import annotations

import os
from contextlib import suppress
from dataclasses import dataclass, replace
from typing import Any

from content_lab_factory.assets.bank import AssetBank
from content_lab_factory.assets.maker import AssetMaker
from content_lab_factory.assets.resolve import AssetResolver
from content_lab_factory.config import FactoryConfig
from content_lab_factory.db import Database
from content_lab_factory.keys import KeyStore
from content_lab_factory.pilot.pages import PageStore
from content_lab_factory.pilot.schedule import Pilot
from content_lab_factory.providers.images import ImageProvider, build_image_provider
from content_lab_factory.providers.llm import ClaudeWriter
from content_lab_factory.reels.line import ReelLine
from content_lab_factory.reels.templates import TemplateStore
from content_lab_factory.spend import SpendGuard


@dataclass
class Factory:
    config: FactoryConfig
    db: Database
    spend: SpendGuard
    bank: AssetBank
    resolver: AssetResolver
    maker: AssetMaker
    writer: ClaudeWriter
    templates: TemplateStore
    line: ReelLine
    pages: PageStore
    pilot: Pilot
    keys: KeyStore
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
        config.files_dir.mkdir(parents=True, exist_ok=True)
        db = Database(config.db_path)
        spend = SpendGuard(
            db,
            usd_to_gbp=config.usd_to_gbp,
            default_cap_gbp=config.default_monthly_cap_gbp,
            default_reel_cap_gbp=config.default_reel_cap_gbp,
            tz=config.timezone,
        )
        bank = AssetBank(
            db, config.files_dir, ffmpeg_bin=config.ffmpeg_bin, ffprobe_bin=config.ffprobe_bin
        )
        provider = image_provider or build_image_provider(config)
        resolver = AssetResolver(bank)
        maker = AssetMaker(db=db, bank=bank, provider=provider, spend=spend)
        writer = ClaudeWriter(
            spend=spend,
            model=config.llm_model,
            enabled=config.has_anthropic,
            client=llm_client,
            api_key=config.env.get("ANTHROPIC_API_KEY") or None,
        )
        templates = TemplateStore(db)
        templates.ensure_starters()
        line = ReelLine(
            config=config,
            db=db,
            bank=bank,
            resolver=resolver,
            maker=maker,
            writer=writer,
            templates=templates,
        )
        line.resume_interrupted(run=resume)
        pages = PageStore(db=db, files_dir=config.files_dir, writer=writer, bank=bank, maker=maker)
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
            base_env=base_env,
            image_provider_fixed=image_provider is not None,
        )

    def apply_keys(self) -> None:
        """Pick up keys saved in Settings straight away (no restart)."""

        env = self.keys.merged_env(self.base_env)
        self.config = replace(self.config, env=env)
        self.line.config = self.config
        self.writer.use_key(env.get("ANTHROPIC_API_KEY") or None, enabled=self.config.has_anthropic)
        if not self.image_provider_fixed:
            self.maker.provider = build_image_provider(self.config)
        _share_claude_key_with_quick_reel(env.get("ANTHROPIC_API_KEY"))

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
                "model": self.config.llm_model,
                "real": self.writer.enabled,
                "note": (
                    f"Claude ({self.config.llm_model}) writes plans and reads your page."
                    if self.writer.enabled
                    else "No Claude key yet (add one in Settings): built-in drafts are used for plans and hooks."
                ),
            },
        }


def _share_claude_key_with_quick_reel(key: str | None) -> None:
    """Quick Reel reads its Claude key from the process environment."""

    if key:
        os.environ["ANTHROPIC_API_KEY"] = key
    else:
        os.environ.pop("ANTHROPIC_API_KEY", None)
    with suppress(Exception):  # Quick Reel is optional
        from content_lab_quick_reel import server as quick_reel

        quick_reel._llm.cache_clear()
