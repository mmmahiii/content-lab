"""Movement for the reel: real video clips, and life added to stills when no clip exists.

* :class:`ClipReader` streams a video clip's frames (already cropped to 9:16 and a little
  larger than the reel, so camera moves and framings still work) straight into the editor.
  Nothing is held in memory beyond one frame.
* :class:`StillMotion` makes a still picture feel filmed for free: steam curling up off hot
  food, a heat shimmer over a pan, picked from what the scene sounds like (a sizzling pan
  steams; a plated salad doesn't).
"""

from __future__ import annotations

import hashlib
import subprocess
from collections.abc import Iterator, Sequence
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from content_lab_factory.render.text import HEIGHT, WIDTH

FPS = 30
# Clip frames are decoded this much bigger than the reel, so a gentle push-in stays sharp.
CLIP_SCALE = 1.15
CLIP_W = int(WIDTH * CLIP_SCALE) // 2 * 2
CLIP_H = int(HEIGHT * CLIP_SCALE) // 2 * 2


class ClipReader:
    """Frames of ``path`` from ``start`` seconds, at the reel's frame rate, looping if short."""

    def __init__(
        self,
        path: Path,
        *,
        start: float = 0.0,
        duration: float,
        speed: float = 1.0,
        mirror: bool = False,
        ffmpeg: str = "ffmpeg",
    ) -> None:
        self.frames_wanted = max(1, round(duration * FPS))
        speed = min(max(speed, 0.5), 2.0)
        vf = [
            f"setpts=PTS/{speed:.3f}",
            f"fps={FPS}",
            f"scale={CLIP_W}:{CLIP_H}:force_original_aspect_ratio=increase",
            f"crop={CLIP_W}:{CLIP_H}",
        ]
        if mirror:
            vf.append("hflip")
        self.cmd = [
            ffmpeg,
            "-v",
            "error",
            "-stream_loop",
            "-1",
            "-ss",
            f"{max(start, 0.0):.3f}",
            "-i",
            str(path),
            "-an",
            "-vf",
            ",".join(vf),
            "-frames:v",
            str(self.frames_wanted),
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]

    def __iter__(self) -> Iterator[Image.Image]:
        size = CLIP_W * CLIP_H * 3
        proc = subprocess.Popen(self.cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        assert proc.stdout is not None
        last: Image.Image | None = None
        try:
            for _ in range(self.frames_wanted):
                data = proc.stdout.read(size)
                if len(data) == size:
                    last = Image.frombytes("RGB", (CLIP_W, CLIP_H), data)
                if last is None:  # unreadable clip: a black frame rather than a crash
                    last = Image.new("RGB", (CLIP_W, CLIP_H))
                yield last
        finally:
            proc.stdout.close()
            proc.kill()
            proc.wait(timeout=10)


def first_frame(path: Path, *, at: float = 0.5, ffmpeg: str = "ffmpeg") -> Image.Image:
    """One frame of a clip, as a picture (for framing, listening and the cover)."""

    reader = ClipReader(path, start=at, duration=1 / FPS, ffmpeg=ffmpeg)
    return next(iter(reader)).copy()


def motion_energy(path: Path, *, duration: float, ffmpeg: str = "ffmpeg") -> list[float]:
    """How much the picture changes, per frame, for the first ``duration`` seconds.

    Peaks are where something visibly happens (a knife coming down, a pour starting), so the
    sound can land on them.
    """

    w, h = 72, 128
    proc = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-stream_loop",
            "-1",
            "-i",
            str(path),
            "-an",
            "-vf",
            f"fps={FPS},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},format=gray",
            "-frames:v",
            str(max(2, round(duration * FPS))),
            "-f",
            "rawvideo",
            "-",
        ],
        capture_output=True,
        timeout=120,
        check=False,
    )
    data = np.frombuffer(proc.stdout, dtype=np.uint8)
    n = len(data) // (w * h)
    if n < 2:
        return []
    frames = data[: n * w * h].reshape(n, h, w).astype(np.float32)
    diff = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2))
    return [0.0, *diff.tolist()]


def peaks(energy: Sequence[float], *, min_gap: float = 0.18, limit: int = 12) -> list[float]:
    """Times (s) of the clearest motion peaks, strongest first, at least ``min_gap`` apart."""

    if len(energy) < 3:
        return []
    e = np.asarray(energy)
    base = np.median(e)
    spread = float(np.percentile(e, 90) - base) or 1.0
    cands = [
        i
        for i in range(1, len(e) - 1)
        if e[i] >= e[i - 1] and e[i] >= e[i + 1] and (e[i] - base) / spread > 0.6
    ]
    cands.sort(key=lambda i: -e[i])
    out: list[int] = []
    for i in cands:
        if all(abs(i - j) / FPS >= min_gap for j in out):
            out.append(i)
        if len(out) >= limit:
            break
    return sorted(i / FPS for i in out)


# ---- life for stills ------------------------------------------------------------------

# Which sounds mean hot food (steam) or a hot pan (shimmer).
STEAMY = {"sizzle", "simmer", "boil", "stir", "clink", "pour"}
SHIMMERY = {"sizzle", "boil"}


def effects_for(heard: Sequence[str]) -> list[str]:
    words = set(heard)
    out = []
    if words & STEAMY:
        out.append("steam")
    if words & SHIMMERY:
        out.append("shimmer")
    return out


class StillMotion:
    """Steam and heat shimmer over a still, drawn per frame in the reel's own pixels."""

    def __init__(self, effects: Sequence[str], seed: str = "") -> None:
        self.effects = list(effects)
        rng = np.random.default_rng(int(hashlib.sha256(seed.encode()).hexdigest(), 16) % 2**32)
        self.rng = rng
        self.wisps: list[tuple[Image.Image, float, float, float, float]] = []
        if "steam" in self.effects:
            for _ in range(7):
                self.wisps.append(
                    (
                        self._wisp(rng),
                        float(rng.uniform(0.22, 0.78)),  # x centre, fraction of width
                        float(rng.uniform(0, 1)),  # phase in its rise
                        float(rng.uniform(0.11, 0.2)),  # rise speed, heights per second
                        float(rng.uniform(0.5, 1.0)),  # strength
                    )
                )
        self.white = Image.new("RGB", (WIDTH, HEIGHT), (255, 252, 246))

    @staticmethod
    def _wisp(rng: np.random.Generator) -> Image.Image:
        w, h = 140, 260
        noise = rng.random((h // 10, w // 10)).astype(np.float32)
        img = Image.fromarray((noise * 255).astype(np.uint8), "L").resize(
            (w, h), Image.Resampling.BICUBIC
        )
        img = img.filter(ImageFilter.GaussianBlur(14))
        arr = np.asarray(img, dtype=np.float32) / 255.0
        yy = np.linspace(0, 1, h)[:, None]
        xx = np.linspace(-1, 1, w)[None, :]
        shape = np.exp(-(xx**2) / 0.18) * np.sin(np.pi * yy) ** 1.4
        mask = np.clip((arr - 0.35) * 2.2, 0, 1) * shape
        return Image.fromarray((mask * 255).astype(np.uint8), "L").resize(
            (w * 3, h * 3), Image.Resampling.BICUBIC
        )

    def apply(self, frame: Image.Image, t: float) -> Image.Image:
        if "shimmer" in self.effects:
            frame = self._shimmer(frame, t)
        for mask, x, phase, speed, strength in self.wisps:
            p = (phase + t * speed) % 1.0
            # Rises from the food (lower middle) and fades as it goes.
            y = int(HEIGHT * (0.72 - 0.55 * p)) - mask.height // 2
            sway = int(40 * np.sin(2 * np.pi * (t * 0.35 + phase)))
            alpha = strength * 0.22 * np.sin(np.pi * p) ** 1.2
            if alpha < 0.01:
                continue
            m = mask.point(lambda v, a=alpha: int(v * a))
            frame.paste(
                self.white.crop((0, 0) + m.size), (int(WIDTH * x) - m.width // 2 + sway, y), m
            )
        return frame

    @staticmethod
    def _shimmer(frame: Image.Image, t: float) -> Image.Image:
        arr = np.asarray(frame)
        y0, y1 = int(HEIGHT * 0.42), int(HEIGHT * 0.8)
        rows = np.arange(y0, y1)
        taper = np.sin(np.pi * (rows - y0) / (y1 - y0))
        dx = np.round(2.4 * taper * np.sin(2 * np.pi * (rows / 37.0 + t * 1.7))).astype(np.int32)
        cols = np.clip(np.arange(WIDTH)[None, :] + dx[:, None], 0, WIDTH - 1)
        out = arr.copy()
        out[y0:y1] = arr[rows[:, None], cols]
        return Image.fromarray(out)
