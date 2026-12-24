"""Renders a text reel (notes app, texts, quiz, posters...) with the same drawing code as the
builder's live preview: packages/reel-templates/src/text, composition ``TextReel``."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from content_lab_factory.render.designed import (
    RENDERER,
    ROOT,
    DesignedRenderError,
    browser_binary,
    node_binary,
)
from content_lab_factory.render.edit import FPS, LOW_PRIORITY

FONTS = ROOT / "packages" / "reel-templates" / "assets" / "fonts"
SOUNDS = Path(__file__).resolve().parents[1] / "sounds" / "sfx_kit"


def render_text_reel(
    deck: dict[str, Any], folder: Path, out: Path, *, ffmpeg: str = "ffmpeg", timeout: int = 900
) -> dict[str, Any]:
    node = node_binary()
    if node is None or not RENDERER.exists():
        raise DesignedRenderError("Node.js or the text renderer is not installed")
    job = folder / "text-job.json"
    job.write_text(
        json.dumps(
            {
                "composition": "TextReel",
                "props": {"deck": deck, "fps": FPS},
                "browser": browser_binary(),
                "dir": str(folder),
                "sounds": str(SOUNDS),
                "audio": bool(deck.get("sounds")),
                "out": str(out),
                "cache": str(ROOT / "packages" / "reel-templates" / ".bundle-cache"),
            }
        ),
        encoding="utf-8",
    )
    try:
        proc = subprocess.run(
            [node, str(RENDERER), str(job)],
            cwd=str(RENDERER.parent.parent),
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            **LOW_PRIORITY,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DesignedRenderError(f"text render did not finish: {exc}") from None
    finally:
        job.unlink(missing_ok=True)
    result: dict[str, Any] = {}
    for line in reversed(proc.stdout.strip().splitlines()):
        try:
            result = json.loads(line)
            break
        except ValueError:
            continue
    if proc.returncode != 0 or not result.get("ok") or not out.exists():
        raise DesignedRenderError(
            str(result.get("error") or proc.stderr[-1500:] or "text render failed")[:1500]
        )
    if deck.get("sounds"):
        _lift(out, ffmpeg)
    return {k: result.get(k) for k in ("ms", "chip", "freeMb", "redrawn")}


def _lift(video: Path, ffmpeg: str) -> None:
    """The recorded clicks are quiet on their own: bring them up to a phone's level."""

    louder = video.with_name("louder.mp4")
    done = subprocess.run(
        [ffmpeg, "-y", "-v", "error", "-i", str(video), "-c:v", "copy", "-af",
         "volume=13dB,alimiter=limit=0.7:level=false", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", str(louder)],
        check=False, capture_output=True,
    )  # fmt: skip
    if done.returncode == 0:
        louder.replace(video)
    louder.unlink(missing_ok=True)
