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


# Words in a template that mean it is drawn, not filmed.
_ANIMATED = ("anim", "cartoon", "illustrat", "drawn", "2d", "3d render", "pixar", "anime")
ANIMATION_EFFECTS = ("parallax", "breathe", "sweep", "sparkle")


def is_animated(template: object) -> bool:
    """A drawn/animated template (the visionary pages, animated explainers)."""
    niche = str(getattr(template, "niche", "") or "").lower()
    text = " ".join(
        str(getattr(template, k, "") or "") for k in ("reel_type", "visual_style", "summary")
    ).lower()
    return niche == "visionary" or any(w in text for w in _ANIMATED)


def animation_effects(seed: str) -> list[str]:
    """Free motion for a drawn still: always depth sway and breathing, plus one accent."""
    rng = np.random.default_rng(int(hashlib.sha256(seed.encode()).hexdigest(), 16) % 2**32)
    return ["parallax", "breathe", ["sweep", "sparkle"][int(rng.integers(2))]]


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

    def prime(self) -> None:
        """Build every lazily made part now, in the order :meth:`apply` would make them.

        The random phase and star positions come from one generator, so they must be drawn
        in the same order whatever thread draws the first frame. Call before sharing this
        object between threads; frames are then identical to drawing them one by one.
        """
        if "parallax" in self.effects or "breathe" in self.effects:
            self._fields()
        if "sweep" in self.effects:
            self._make_band()
        if "sparkle" in self.effects:
            self._make_stars()

    def apply(self, frame: Image.Image, t: float) -> Image.Image:
        if "parallax" in self.effects or "breathe" in self.effects:
            frame = self._warp(frame, t)
        if "sweep" in self.effects:
            frame = self._sweep(frame, t)
        if "sparkle" in self.effects:
            frame = self._sparkle(frame, t)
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

    # ---- drawn stills: free "animation" ------------------------------------------------

    _FIELDS: tuple[np.ndarray, ...] | None = None  # shared by every cut: same frame size

    def _fields(self) -> None:
        """Per-pixel fields for the warp, built once per process; each frame only scales them."""
        if not hasattr(self, "_phase"):
            self._phase = float(self.rng.uniform(0, 2 * np.pi))
        if StillMotion._FIELDS is None:
            yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH].astype(np.float32)
            # 0 at the top (far), 1 at the bottom (near): the near part drifts more.
            depth = (yy / HEIGHT) ** 1.6
            cx, cy = WIDTH * 0.5, HEIGHT * 0.52
            rx, ry = xx - cx, yy - cy
            fall = np.exp(-(rx**2 / (WIDTH * 0.32) ** 2 + ry**2 / (HEIGHT * 0.24) ** 2))
            StillMotion._FIELDS = (xx, yy, depth, rx * fall, ry * fall)
        self._xx, self._yy, self._depth, self._bx, self._by = StillMotion._FIELDS

    def _warp(self, frame: Image.Image, t: float) -> Image.Image:
        """Depth sway (the lower, nearer part of the picture drifts more than the far top)
        and a slow breath around the subject, as one pixel remap."""
        self._fields()
        ax = ay = k = 0.0
        if "parallax" in self.effects:
            ax = 16.0 * np.sin(2 * np.pi * t / 5.5 + self._phase)
            ay = 5.0 * np.sin(2 * np.pi * t / 7.0 + self._phase)
        if "breathe" in self.effects:
            k = 0.014 * np.sin(2 * np.pi * t / 3.2 + self._phase)
        sx = self._xx + ax * self._depth - k * self._bx
        sy = self._yy + ay * self._depth - k * self._by
        np.clip(sx, 0, WIDTH - 1, out=sx)
        np.clip(sy, 0, HEIGHT - 1, out=sy)
        idx = sy.astype(np.int32) * WIDTH + sx.astype(np.int32)
        arr = np.asarray(frame).reshape(-1, 3)
        # The coordinates are already clamped. Gather whole RGB pixels without
        # NumPy's general multidimensional advanced-indexing loop.
        return Image.fromarray(np.take(arr, idx, axis=0, mode="clip"))

    def _sweep(self, frame: Image.Image, t: float) -> Image.Image:
        """A soft diagonal light sweep every few seconds."""
        period = 3.6
        p = ((t + 0.8) % period) / 1.4  # moves for 1.4 s, then rests
        if p > 1:
            return frame
        self._make_band()
        band = self._band.point(lambda v: int(v * 0.16))
        x = int(-band.width + (WIDTH + band.width) * p)
        frame.paste(
            self.white.crop((0, 0, band.width, min(band.height, HEIGHT))),
            (x, (HEIGHT - band.height) // 2),
            band.crop((0, 0, band.width, min(band.height, HEIGHT))),
        )
        return frame

    def _make_band(self) -> None:
        if not hasattr(self, "_band"):
            w = WIDTH // 4
            ramp = np.sin(np.linspace(0, np.pi, w)) ** 2
            band = np.tile((ramp * 255).astype(np.uint8), (HEIGHT // 4, 1))
            self._band = Image.fromarray(band, "L").resize((w * 4 // 3, HEIGHT // 4 * 4))
            self._band = self._band.rotate(18, expand=True, resample=Image.Resampling.BILINEAR)

    def _sparkle(self, frame: Image.Image, t: float) -> Image.Image:
        """A few soft star glints that twinkle in and out."""
        self._make_stars()
        for x, y, phase, size in self._stars:
            a = max(0.0, np.sin(2 * np.pi * (t / 2.2 + phase))) ** 3
            if a < 0.05:
                continue
            s = max(8, int(self._star.width * size * (0.7 + 0.3 * a)))
            m = self._star.resize((s, s)).point(lambda v, a=a: int(v * 0.85 * a))
            frame.paste(
                self.white.crop((0, 0, s, s)),
                (int(WIDTH * x) - s // 2, int(HEIGHT * y) - s // 2),
                m,
            )
        return frame

    def _make_stars(self) -> None:
        if not hasattr(self, "_stars"):
            r = 26
            yy, xx = np.mgrid[-r : r + 1, -r : r + 1].astype(np.float32)
            d = np.hypot(xx, yy)
            star = (
                np.exp(-d / 3.0)
                + 0.6 * np.exp(-np.abs(xx) / 1.2 - np.abs(yy) / 9)
                + 0.6 * np.exp(-np.abs(yy) / 1.2 - np.abs(xx) / 9)
            )
            self._star = Image.fromarray((np.clip(star, 0, 1) * 255).astype(np.uint8), "L")
            self._stars = [
                (
                    float(self.rng.uniform(0.1, 0.9)),
                    float(self.rng.uniform(0.12, 0.7)),
                    float(self.rng.uniform(0, 1)),
                    float(self.rng.uniform(0.6, 1.3)),
                )
                for _ in range(9)
            ]

    @staticmethod
    def _shimmer(frame: Image.Image, t: float) -> Image.Image:
        y0, y1 = int(HEIGHT * 0.42), int(HEIGHT * 0.8)
        rows = np.arange(y0, y1)
        taper = np.sin(np.pi * (rows - y0) / (y1 - y0))
        dx = np.round(2.4 * taper * np.sin(2 * np.pi * (rows / 37.0 + t * 1.7))).astype(np.int32)
        # Rows with the same displacement can move as one strip. Keep the
        # clamped edge pixel instead of building a full array of pixel indices.
        out = frame.copy()
        start = 0
        for stop in (np.flatnonzero(np.diff(dx)) + 1).tolist() + [len(dx)]:
            shift = int(dx[start])
            if shift:
                top, bottom = y0 + start, y0 + stop
                out.paste(frame.crop((0, top, WIDTH, bottom)), (-shift, top))
                if abs(shift) > 1:
                    x = WIDTH - 1 if shift > 0 else 0
                    edge = frame.crop((x, top, x + 1, bottom))
                    for offset in range(1, abs(shift)):
                        out.paste(edge, (x - offset if shift > 0 else offset, top))
            start = stop
        return out
