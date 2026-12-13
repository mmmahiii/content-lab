"""Frame-by-frame rendering: camera moves, grades, grain and text, piped into one encode."""

from __future__ import annotations

import math
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from content_lab_factory.render.camera import camera_at
from content_lab_factory.render.grade import apply_grade, blend_grain, grain_frames
from content_lab_factory.render.text import HEIGHT, WIDTH

FPS = 30
_REFRAME = {
    "left": (-0.04, 0.0),
    "right": (0.04, 0.0),
    "top": (0.0, -0.035),
    "bottom": (0.0, 0.035),
}


@dataclass
class ShotRender:
    image: Image.Image  # already composed (background + layers, or a scene still)
    duration: float
    transform: dict[str, Any] = field(default_factory=dict)
    camera: str = "push_in"


@dataclass
class TextCue:
    layer: Image.Image  # RGBA full frame
    start: float
    end: float
    fade: float = 0.2


def prepare(shot: ShotRender) -> Image.Image:
    img = shot.image
    if shot.transform.get("mirror"):
        img = ImageOps.mirror(img)
    img = apply_grade(img, shot.transform.get("grade"))
    # Keep enough resolution for a 1.3x zoom without wasting time on huge stills.
    cover = max(WIDTH / img.width, HEIGHT / img.height) * 1.3
    if cover < 1:
        img = img.resize(
            (round(img.width * cover), round(img.height * cover)), Image.Resampling.LANCZOS
        )
    return img.convert("RGB")


def frame_at(img: Image.Image, shot: ShotRender, t: float) -> Image.Image:
    zoom, ox, oy, rot = camera_at(shot.camera, t, shot.duration)
    zoom *= float(shot.transform.get("crop_zoom") or 1.0)
    rx, ry = _REFRAME.get(str(shot.transform.get("reframe") or ""), (0.0, 0.0))
    bw, bh = img.size
    scale = max(WIDTH / bw, HEIGHT / bh) * zoom  # output px per source px
    half_w, half_h = WIDTH / scale / 2, HEIGHT / scale / 2
    cx = bw / 2 + (ox + rx) * bw
    cy = bh / 2 + (oy + ry) * bh
    margin = abs(math.sin(math.radians(rot))) * max(half_w, half_h) * 0.6
    cx = min(max(cx, half_w + margin), bw - half_w - margin)
    cy = min(max(cy, half_h + margin), bh - half_h - margin)
    theta = math.radians(rot)
    cos_t, sin_t = math.cos(theta) / scale, math.sin(theta) / scale
    # source = centre + R(theta) * (out - out_centre) / scale
    a, b = cos_t, -sin_t
    d, e = sin_t, cos_t
    c = cx - a * WIDTH / 2 - b * HEIGHT / 2
    f = cy - d * WIDTH / 2 - e * HEIGHT / 2
    return img.transform(
        (WIDTH, HEIGHT), Image.Transform.AFFINE, (a, b, c, d, e, f), Image.Resampling.BILINEAR
    )


def _with_alpha(layer: Image.Image, factor: float) -> Image.Image:
    if factor >= 0.999:
        return layer
    out = layer.copy()
    out.putalpha(layer.getchannel("A").point(lambda v: int(v * factor)))
    return out


def render_video(
    shots: Sequence[ShotRender],
    cues: Sequence[TextCue],
    out: Path,
    *,
    audio: Path | None = None,
    ffmpeg: str = "ffmpeg",
    first_frame: Path | None = None,
) -> Path:
    total = sum(s.duration for s in shots)
    cmd = [
        ffmpeg,
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-r",
        str(FPS),
        "-i",
        "-",
    ]
    if audio is not None:
        cmd += ["-i", str(audio)]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-profile:v",
        "high",
        "-r",
        str(FPS),
    ]
    if audio is not None:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest"]
    cmd += ["-movflags", "+faststart", "-t", f"{total:.3f}", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    grain = grain_frames((WIDTH, HEIGHT))
    frame_index = 0
    start = 0.0
    try:
        for shot in shots:
            base = prepare(shot)
            amount = float(shot.transform.get("grain") or 0.0)
            frames = max(1, round(shot.duration * FPS))
            for i in range(frames):
                t_local = i / FPS
                t_global = start + t_local
                frame = frame_at(base, shot, t_local)
                if amount:
                    frame = blend_grain(frame, grain[frame_index % len(grain)], amount)
                active = [c for c in cues if c.start <= t_global < c.end]
                if active:
                    rgba = frame.convert("RGBA")
                    for cue in active:
                        fade_in = (t_global - cue.start) / cue.fade if cue.fade else 1
                        fade_out = (cue.end - t_global) / cue.fade if cue.fade else 1
                        rgba.alpha_composite(
                            _with_alpha(cue.layer, max(0.0, min(1.0, fade_in, fade_out)))
                        )
                    frame = rgba.convert("RGB")
                if frame_index == 0 and first_frame is not None:
                    frame.save(first_frame)
                proc.stdin.write(frame.tobytes())
                frame_index += 1
            start += frames / FPS
        proc.stdin.close()
        err = proc.stderr.read() if proc.stderr else b""
        if proc.wait(timeout=600) != 0:
            raise RuntimeError(f"ffmpeg failed: {err.decode(errors='replace')[-800:]}")
    except BaseException:
        proc.kill()
        raise
    return out
