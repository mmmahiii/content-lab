"""Bring a finished video from elsewhere (Quick Reel) into a page's review queue.

The reel goes through the same rule-based checks and gets the same ready-to-post package
as a factory-made reel, so approving, posting and the 48-hour numbers work the same way.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from content_lab_factory.config import FactoryConfig
from content_lab_factory.db import Database, dumps, now_iso
from content_lab_factory.reels import qa
from content_lab_factory.reels.planner import ReelPlan
from content_lab_factory.reels.spec import SOFT_LUXURY_POV

_TAG = re.compile(r"#[\w]+", re.UNICODE)


class ImportError_(ValueError):
    pass


def _plan(hook: str, caption: str, page: dict[str, Any] | None) -> ReelPlan:
    tags = list(dict.fromkeys(t.lower() for t in _TAG.findall(caption)))
    page_tags = list(((page or {}).get("dna") or {}).get("hashtags") or [])
    text = _TAG.sub("", caption).strip()
    text = re.sub(r"[ \t]+\n", "\n", text).strip() or hook
    return ReelPlan(
        subject=hook,
        subject_visuals=[hook],
        concept=f"Made in Quick Reel: {hook}",
        hook=hook,
        beats=[],
        captions=[text],
        hashtags=(tags or page_tags)[:5],
        pinned_comment="",
        alt_text=f"Short vertical video. On-screen text: {hook}",
        cover_text=hook,
        music_mood="",
        posting_note="",
    )


def import_video(
    *,
    db: Database,
    config: FactoryConfig,
    file: Path,
    page: dict[str, Any] | None,
    hook: str,
    caption: str,
    source: str = "quick_reel",
    detail: dict[str, Any] | None = None,
) -> str:
    hook = " ".join(hook.split())[:200]
    if not hook:
        raise ImportError_("the reel needs its hook")
    if page and page["status"] == "paused":
        raise ImportError_(f"{page['handle']} is paused")
    reel_id = db.next_id("REEL")
    folder = config.files_dir / "reels" / reel_id
    folder.mkdir(parents=True, exist_ok=True)
    video = folder / "reel.mp4"
    shutil.copyfile(file, video)

    template = SOFT_LUXURY_POV.model_copy(deep=True)
    template.min_seconds, template.max_seconds = 3, 90
    template.sound.mode = "music"
    findings, media = qa.check_media(
        video, template, ffmpeg=config.ffmpeg_bin, ffprobe=config.ffprobe_bin
    )
    if not media:
        shutil.rmtree(folder, ignore_errors=True)
        raise ImportError_("that file isn't a video the factory can read")
    subprocess.run(
        [
            config.ffmpeg_bin,
            "-y",
            "-loglevel",
            "error",
            "-ss",
            "0.5",
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-q:v",
            "3",
            str(folder / "cover.jpg"),
        ],
        check=False,
        capture_output=True,
    )
    plan = _plan(hook, caption, page)
    tags = " ".join(plan.hashtags)
    (folder / "captions.txt").write_text(
        f"REEL PACKAGE · Quick Reel\n\nHook: {hook}\n\nCaption A:\n{plan.captions[0]}\n\n{tags}\n",
        encoding="utf-8",
    )
    recipe = {
        "reel_id": reel_id,
        "page_id": page["id"] if page else None,
        "plan_source": source,
        "made_in": "Quick Reel",
        "source_detail": detail or {},
        "made_at": now_iso(),
    }
    (folder / "recipe.json").write_text(json.dumps(recipe, indent=2), encoding="utf-8")
    findings += qa.check_package(folder, plan, placeholders=[], weak_matches=[])
    blockers = [f for f in findings if f.severity == "blocker"]
    report = {"findings": [f.as_dict() for f in findings], "media": media, "postable": not blockers}
    with zipfile.ZipFile(folder / f"{reel_id}.zip", "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in qa.PACKAGE_FILES:
            if (folder / name).exists():
                zf.write(folder / name, f"{reel_id}/{name}")
    today = datetime.now(UTC).astimezone(ZoneInfo(config.timezone)).date().isoformat()
    stamp = now_iso()
    db.execute(
        "INSERT INTO reels(id, page_id, template_id, status, plan, recipe, qa, package_dir,"
        " cost_gbp, error, for_date, created_at, updated_at)"
        " VALUES (?, ?, NULL, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)",
        (
            reel_id,
            page["id"] if page else None,
            "failed" if blockers else "ready",
            dumps(plan.model_dump() | {"source": source}),
            dumps(recipe),
            dumps(report),
            str(folder.relative_to(config.files_dir)),
            "; ".join(f.message for f in blockers) or None,
            today,
            stamp,
            stamp,
        ),
    )
    db.log_event(
        reel_id, "imported", {"from": "Quick Reel", "page_id": page["id"] if page else None}
    )
    return reel_id
