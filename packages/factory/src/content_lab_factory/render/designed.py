"""Renders a designed reel: footage plates in Python, the design in the browser (Remotion).

1. Every scene that shows footage gets its own short video "plate" from the existing editor
   (cuts, camera moves, clips, grade), with no text on it and a little extra at the end so a
   transition into the next scene has something to show.
2. The art director's scene document is rendered by the DesignedReel composition in
   packages/reel-templates (fonts, layout, motion, worlds, particles...).
3. The sound made by the sound director is laid under the result.

If Node or the browser render is unavailable, :func:`render_designed` raises and the reel
line falls back to the classic Python render, so a reel is never lost.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from PIL import Image

from content_lab_factory.render.captions import CaptionTrack
from content_lab_factory.render.edit import LOW_PRIORITY, Cut, render_reel

ROOT = Path(__file__).resolve().parents[5]
RENDERER = ROOT / "packages" / "reel-templates" / "render" / "designed-render.mjs"
CUES = RENDERER.with_name("cues.mjs")
TAIL = 0.5  # seconds of extra footage after each scene, for transitions


class DesignedRenderError(RuntimeError):
    pass


def node_binary() -> str | None:
    return os.environ.get("NODE_BIN") or shutil.which("node")


def browser_binary() -> str | None:
    """Prefer an explicit browser, then a local install, before Remotion downloads one."""
    return (
        os.environ.get("REMOTION_BROWSER_EXECUTABLE")
        or shutil.which("chromium")
        or shutil.which("chromium-browser")
        or shutil.which("google-chrome")
    )


def available() -> bool:
    if os.environ.get("CONTENT_LAB_DESIGNED") == "0":
        return False
    return (
        RENDERER.exists()
        and node_binary() is not None
        and (RENDERER.parent.parent / "node_modules" / "@remotion" / "renderer").exists()
    )


def scenes_using_media(design: dict[str, Any]) -> set[int]:
    used: set[int] = set()
    for scene in design["scenes"]:
        bg = scene["background"]
        if bg["kind"] in ("media", "split"):
            used.add(int(bg.get("media", 0)))
            if bg["kind"] == "split":
                used.add(int(bg.get("media2", bg.get("media", 0))))
        if bg["kind"] == "grid":
            used.update(int(m) for m in bg.get("tiles") or [])
        for layer in scene["layers"]:
            if layer["kind"] == "media":
                used.add(int(layer["media"]))
    return used


def render_plates(
    cuts_by_scene: Sequence[Sequence[Cut]],
    wanted: set[int],
    folder: Path,
    *,
    ffmpeg: str = "ffmpeg",
) -> list[dict[str, Any]]:
    """One silent plate per scene that needs footage; returns the composition's media list."""

    media: list[dict[str, Any]] = []
    for i, cuts in enumerate(cuts_by_scene):
        name = f"plate-{i}.mp4"
        if i in wanted and cuts:
            plate = [replace(c) for c in cuts]
            plate[0] = replace(plate[0], transition="cut")
            plate[-1] = replace(plate[-1], duration=plate[-1].duration + TAIL)
            render_reel(
                plate,
                CaptionTrack([]),
                folder / name,
                overlays=(),
                grain=0.0,
                ffmpeg=ffmpeg,
                plate=True,
            )
        media.append({"src": name, "type": "video"})
    return media


def stage_cues(props: dict[str, Any], folder: Path) -> list[list[dict[str, Any]]]:
    """What happens in each drawn scene and when (a mug lands, a door opens), asked of the same
    stage that draws it. Nothing is drawn; [] when it can't be worked out."""

    return list(_ask_stage(props, folder).get("cues") or [])


def stage_shots(props: dict[str, Any], folder: Path) -> list[list[dict[str, Any]] | None]:
    """When the camera moves to another view in each scene; None for scenes of words alone."""

    return list(_ask_stage(props, folder).get("shots") or [])


def _ask_stage(props: dict[str, Any], folder: Path, *, timeout: int = 40) -> dict[str, Any]:
    node = node_binary()
    if node is None or not CUES.exists():
        return {}
    path = folder / "cues-job.json"
    path.write_text(json.dumps({"props": props}), encoding="utf-8")
    try:
        proc = subprocess.run(
            [node, str(CUES), str(path)],
            cwd=str(CUES.parent.parent),
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        found = json.loads(proc.stdout.strip().splitlines()[-1])
    except (OSError, subprocess.TimeoutExpired, ValueError, IndexError):
        return {}
    finally:
        path.unlink(missing_ok=True)
    return found if found.get("ok") else {}


def _run_node(
    props: dict[str, Any], folder: Path, timeout: int, job: dict[str, Any]
) -> dict[str, Any]:
    node = node_binary()
    if node is None or not RENDERER.exists():
        raise DesignedRenderError("Node.js or the designed renderer is not installed")
    path = folder / "designed-job.json"
    path.write_text(
        json.dumps(
            {
                "props": props,
                "browser": browser_binary(),
                "dir": str(folder),
                "cache": str(ROOT / "packages" / "reel-templates" / ".bundle-cache"),
            }
            | job
        ),
        encoding="utf-8",
    )
    try:
        proc = subprocess.run(
            [node, str(RENDERER), str(path)],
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
        raise DesignedRenderError(f"designed render did not finish: {exc}") from None
    result: dict[str, Any] = {}
    for line in reversed(proc.stdout.strip().splitlines()):
        try:
            result = json.loads(line)
            break
        except ValueError:
            continue
    if proc.returncode != 0 or not result.get("ok"):
        raise DesignedRenderError(
            str(result.get("error") or proc.stderr[-1500:] or "designed render failed")[:1500]
        )
    return result


def draw_frames(
    props: dict[str, Any],
    folder: Path,
    frames: Sequence[int],
    out: Path,
    *,
    size: tuple[int, int] = (360, 640),
    timeout: int = 300,
) -> list[Path]:
    """Single frames of the reel, small, exactly as the full render will draw them."""

    out.mkdir(parents=True, exist_ok=True)
    stills = [{"frame": f, "out": str(out / f"full-{i}.jpg")} for i, f in enumerate(frames)]
    _run_node(props, folder, timeout, {"stills": stills})
    paths = []
    for i, still in enumerate(stills):
        path = out / f"{i + 1}.jpg"
        try:
            with Image.open(still["out"]) as image:
                image.convert("RGB").resize(size, Image.Resampling.BICUBIC).save(
                    path, quality=92
                )
        except OSError as exc:
            raise DesignedRenderError(f"frame {frames[i]} was not drawn: {exc}") from None
        Path(str(still["out"])).unlink(missing_ok=True)
        paths.append(path)
    return paths


def render_designed(
    props: dict[str, Any],
    folder: Path,
    out: Path,
    *,
    audio: Path | None,
    ffmpeg: str = "ffmpeg",
    timeout: int = 1500,
) -> dict[str, Any]:
    silent = folder / "designed-silent.mp4"
    result = _run_node(props, folder, timeout, {"out": str(silent)})
    if not silent.exists():
        raise DesignedRenderError("designed render failed")
    total = props["durationInFrames"] / props["fps"]
    cmd = [ffmpeg, "-y", "-v", "error", "-i", str(silent)]
    if audio is not None:
        cmd += [
            "-i",
            str(audio),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
        ]
    cmd += ["-c:v", "copy", "-t", f"{total:.3f}", "-movflags", "+faststart", str(out)]
    done = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if done.returncode != 0:
        raise DesignedRenderError(f"could not add the sound: {done.stderr[-600:]}")
    silent.unlink(missing_ok=True)
    return {k: result.get(k) for k in ("ms", "chip", "freeMb", "redrawn")}


def first_frame_jpeg(video: Path, out: Path, *, ffmpeg: str = "ffmpeg", at: float = 0.05) -> bool:
    done = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-ss",
            f"{at:.2f}",
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-q:v",
            "3",
            str(out),
        ],
        check=False,
        capture_output=True,
    )
    return done.returncode == 0 and out.exists()
