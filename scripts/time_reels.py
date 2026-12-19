"""Time two template reels on this machine in an isolated folder. Never posts.

Run from the repo root with .venv/bin/python scripts/time_reels.py --live
(or .venv/Scripts/python.exe on Windows). The default run uses no paid providers.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import tempfile
import threading
from collections.abc import Iterator
from contextlib import ExitStack, closing, contextmanager
from contextvars import ContextVar
from dataclasses import replace
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path
from time import perf_counter
from typing import Any
from unittest.mock import patch
from zoneinfo import ZoneInfo

from content_lab_factory.config import FactoryConfig
from content_lab_factory.factory import Factory
from content_lab_factory.keys import KeyStore
from content_lab_factory.reels import line
from content_lab_factory.reels.spec import TemplateSpec
from content_lab_factory.render import prewarm
from content_lab_factory.studio.formats import ensure_demo_templates

_subject: ContextVar[str] = ContextVar("timed_reel", default="batch")


@contextmanager
def measure(factory: Factory) -> Iterator[None]:
    """Emit start offsets and elapsed seconds. Concurrent and nested spans overlap."""
    start = perf_counter()
    lock = threading.Lock()

    def log(stage: str, at: float, subject: str | None = None) -> None:
        event = {
            "reel": subject or _subject.get(),
            "stage": stage,
            "start": round(at - start, 3),
            "seconds": round(perf_counter() - at, 3),
        }
        with lock:
            print(json.dumps(event), flush=True)

    # Preserve the real locks. A reel waiting for a slot isn't rendering yet.
    class TimedLock:
        def __init__(self, name: str):
            self.name = name
            self.inner = getattr(factory.line, name)

        def __enter__(self) -> None:
            at = perf_counter()
            self.inner.acquire()
            try:
                log(self.name.lstrip("_") + "_wait", at)
            except BaseException:
                self.inner.release()
                raise

        def __exit__(self, *args: Any) -> None:
            self.inner.release()

    with ExitStack() as stack:
        for name in ("_planning", "_browser", "_checking"):
            stack.enter_context(patch.object(factory.line, name, TimedLock(name)))

        def watch(obj: Any, name: str, label: str | None = None) -> None:
            original = getattr(obj, name)

            @wraps(original)
            def timed(*args: Any, **kwargs: Any) -> Any:
                token = _subject.set(args[0]) if name == "make" else None
                at = perf_counter()
                try:
                    return original(*args, **kwargs)
                finally:
                    subject = kwargs.get("subject")
                    if name in ("_soundtrack", "_hear"):
                        subject = args[3 if name == "_soundtrack" else 2]
                    stage = label or name.lstrip("_")
                    if "purpose" in kwargs:
                        stage = "api_" + kwargs["purpose"]
                    log(stage, at, subject)
                    if token is not None:
                        _subject.reset(token)

            stack.enter_context(patch.object(obj, name, timed))

        for method in (
            "make",
            "_context",
            "_pictures",
            "_hook_asset",
            "_edit",
            "_soundtrack",
            "_hear",
            "_designed",
            "_score_sound",
            "_cover",
            "_package",
            "_zip",
        ):
            watch(factory.line, method)
        for method in ("plan_reel", "police", "render_designed", "render_reel", "first_frame_jpeg"):
            watch(line, method)
        watch(line.builder, "write_copy")
        watch(line.builder, "card_cut")
        watch(prewarm, "_prepare", "bundle_build")
        watch(factory.line._bundle, "wait", "bundle_wait")
        watch(factory.line._plates, "render", "plates")
        watch(line.art, "design_reel", "design")
        watch(line.art, "police_design")
        watch(line.qa, "check_media")
        watch(line.qa, "check_package")
        watch(line.frame_check, "inspect", "frame_checks")
        watch(factory.writer.active, "structured")
        watch(factory.maker.provider, "generate", "image")
        yield
        elapsed = perf_counter() - start
        print(json.dumps({"batch_seconds": round(elapsed, 3)}))


def run(factory: Factory, template_id: str, topic: str, kind: str) -> None:
    ensure_demo_templates(factory.templates, factory.db)
    template = factory.templates.spec(template_id)
    template.sound.mode = "none"
    factory.templates.update(template_id, spec=template)
    with measure(factory):
        ids = factory.line.queue(
            template_id=template_id, count=2, brief={"kind": kind, "topic": topic}
        )
        factory.line.wait_idle()
    for rid in ids:
        row = factory.line.require(rid)
        design = (row["recipe"] or {}).get("design") or {}
        print(
            json.dumps(
                {
                    "reel": rid,
                    "status": row["status"],
                    "cost_gbp": row["cost_gbp"],
                    "browser": design.get("rendered"),
                    "designer": design.get("designer"),
                    "media": (row["qa"] or {}).get("media"),
                }
            )
        )
    if any(factory.line.require(r)["status"] not in ("ready", "needs_look") for r in ids):
        raise SystemExit("Incomplete batch. Check the last completed stage for each reel.")


def live_config(config: FactoryConfig) -> FactoryConfig:
    """Read settings without opening the live queue. Respect tighter local budgets."""
    env = KeyStore(config.data_dir).merged_env(config.env)
    settings = {}
    spent = 0.0
    if config.db_path.is_file():
        month = datetime.now(UTC).astimezone(ZoneInfo(config.timezone)).strftime("%Y-%m")
        with closing(sqlite3.connect(config.db_path.as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute(
                "SELECT key, value FROM settings WHERE key IN ('llm_model', 'image_model',"
                " 'per_reel_cap_gbp', 'monthly_cap_gbp', 'network_paused')"
            )
            settings = {key: json.loads(value) for key, value in rows}
            spent = db.execute(
                "SELECT COALESCE(SUM(cost_gbp), 0) FROM spend WHERE month=? AND status!='blocked'",
                (month,),
            ).fetchone()[0]
    if settings.get("network_paused"):
        raise SystemExit("Paid calls are paused in Settings.")
    monthly = settings.get("monthly_cap_gbp", config.default_monthly_cap_gbp)
    per_reel = settings.get("per_reel_cap_gbp", config.default_reel_cap_gbp)
    return replace(
        config,
        env=env,
        llm_model=settings.get("llm_model", config.llm_model),
        image_model=settings.get("image_model", config.image_model),
        default_monthly_cap_gbp=min(0.20, max(0, monthly - spent)),
        default_reel_cap_gbp=min(0.10, per_reel),
    )


def saved_builder(config: FactoryConfig, template_id: str) -> TemplateSpec:
    """Copy only the chosen template. Do not start jobs from the owner's database."""
    if config.db_path.is_file():
        with closing(sqlite3.connect(config.db_path.as_uri() + "?mode=ro", uri=True)) as db:
            row = db.execute("SELECT spec FROM templates WHERE id=?", (template_id,)).fetchone()
            if row:
                template = TemplateSpec.model_validate_json(row[0])
                if template.cards:
                    return template
    raise SystemExit("Choose a saved Template builder ID, for example TPL_061.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Use configured real keys, up to 10p per reel"
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--template", default="TPL_018", help="Built-in template ID")
    source.add_argument("--builder", help="Saved Template builder ID, requires --live")
    parser.add_argument("--topic", default="How to rescue leftover rice for a cheap crispy dinner")
    parser.add_argument("--kind", choices=("text", "animation"), default="text")
    args = parser.parse_args()
    if args.builder and not args.live:
        parser.error("Template builder needs --live to write fresh copy.")
    config = FactoryConfig.from_env()
    saved = saved_builder(config, args.builder) if args.builder else None
    config = live_config(config) if args.live else replace(config, env={})
    with tempfile.TemporaryDirectory(prefix="reel-times-") as tmp:
        config = replace(config, data_dir=Path(tmp))
        if args.live and not config.has_anthropic:
            raise SystemExit("Configure Claude first.")
        if args.live and not saved and not config.gemini_key:
            raise SystemExit("Configure Gemini first.")
        factory = Factory.build(config, resume=False)
        try:
            template_id = args.template
            if saved:
                ensure_demo_templates(factory.templates, factory.db)
                template_id = factory.templates.create(name="Timed copy", spec=saved)["id"]
            run(factory, template_id, args.topic, args.kind)
        finally:
            factory.db.close()


if __name__ == "__main__":
    main()
