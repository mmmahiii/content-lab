"""The reel editor: many short cuts from a few pictures, camera moves, transitions on the
beat, animated text, grade, grain and light, piped straight into one H.264 encode.

A "cut" is one framing of one picture for a moment: a wide of the room, a close-up of a face,
a detail of hands on a cup. Several cuts from the same picture, each with its own move,
read as a filmed sequence instead of a slideshow, at no extra cost.
"""

from __future__ import annotations

import math
import os
import subprocess
from collections import deque
from collections.abc import Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from content_lab_factory.render.captions import CaptionTrack, font
from content_lab_factory.render.grade import apply_grade, blend_grain, grain_frames
from content_lab_factory.render.motion import ClipReader, StillMotion
from content_lab_factory.render.text import HEIGHT, WIDTH

FPS = 30
ASPECT = WIDTH / HEIGHT
# A cut never frames less than this share of its picture's width: closer than that and a
# 1K picture goes soft.
MIN_BOX_WIDTH = 0.5
CAMERAS = (
    "locked",
    "push_in",
    "push_slow",
    "pull_out",
    "pan_left",
    "pan_right",
    "drift_up",
    "drift_down",
    "handheld",
)
TRANSITIONS = ("cut", "punch", "flash", "fade", "whip", "dip")
# A finished reel's encode. Footage plates are only a step towards the designed render, so
# they use a lower CRF (more detail kept) with a quicker preset: about twice as fast to
# encode and measured closer to the drawn frames on every frame (PSNR 41.5 dB vs 40.8 dB).
FINAL_ENCODE = ("-preset", "medium", "-crf", "19")
PLATE_ENCODE = ("-preset", "veryfast", "-crf", "12")


@dataclass
class Cut:
    image: Image.Image
    duration: float
    box: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)  # fractions of the picture
    camera: str = "push_in"
    transition: str = "cut"  # how this cut comes in
    transform: dict[str, Any] = field(default_factory=dict)  # grade, grain, mirror
    # A real video clip for this cut (``image`` is then just one of its frames).
    video: Path | None = None
    video_start: float = 0.0  # where in the clip this cut starts, seconds
    # Life added to a still: "steam", "shimmer" (see render.motion).
    motion: tuple[str, ...] = ()


def _ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def _ease_out(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def camera(move: str, t: float, duration: float) -> tuple[float, float, float, float]:
    """(zoom, offset_x, offset_y, rotation) with offsets as fractions of the framed area."""

    p = _ease(t / duration) if duration > 0 else 0.0
    lin = min(max(t / duration, 0.0), 1.0) if duration > 0 else 0.0
    if move == "push_in":
        return 1.0 + 0.13 * (0.35 * lin + 0.65 * p), 0.0, 0.0, 0.0
    if move == "push_slow":
        return 1.0 + 0.06 * lin, 0.0, 0.0, 0.0
    if move == "pull_out":
        return 1.14 - 0.13 * p, 0.0, 0.0, 0.0
    if move == "pan_left":
        return 1.1, 0.04 - 0.08 * p, 0.0, 0.0
    if move == "pan_right":
        return 1.1, -0.04 + 0.08 * p, 0.0, 0.0
    if move == "drift_up":
        return 1.1, 0.0, 0.035 - 0.07 * p, 0.0
    if move == "drift_down":
        return 1.1, 0.0, -0.035 + 0.07 * p, 0.0
    if move == "handheld":
        w = 2 * math.pi * t
        return (
            1.07 + 0.012 * math.sin(w * 0.29) + 0.02 * lin,
            0.007 * math.sin(w * 0.53) + 0.003 * math.sin(w * 1.9),
            0.006 * math.cos(w * 0.41) + 0.002 * math.sin(w * 2.6),
            0.3 * math.sin(w * 0.37),
        )
    return 1.0, 0.0, 0.0, 0.0


def frame_box(
    box: tuple[float, float, float, float], size: tuple[int, int], min_width: float = MIN_BOX_WIDTH
) -> tuple[float, float, float, float]:
    """Grow a wanted box to the reel's 9:16 shape inside the picture: (cx, cy, w, h) in px."""

    iw, ih = size
    x0, y0, x1, y1 = (min(max(v, 0.0), 1.0) for v in box)
    cx, cy = (x0 + x1) / 2 * iw, (y0 + y1) / 2 * ih
    w, h = max((x1 - x0) * iw, 1.0), max((y1 - y0) * ih, 1.0)
    if w / h > ASPECT:
        h = w / ASPECT
    else:
        w = h * ASPECT
    if w < min_width * iw:
        w, h = min_width * iw, min_width * iw / ASPECT
    # Never ask for more than the picture has.
    fit = min(iw / w, ih / h, 1.0)
    w, h = w * fit, h * fit
    cx = min(max(cx, w / 2), iw - w / 2)
    cy = min(max(cy, h / 2), ih - h / 2)
    return cx, cy, w, h


def prepare(cut: Cut) -> Image.Image:
    img = cut.image
    if cut.transform.get("mirror"):
        img = ImageOps.mirror(img)
    img = apply_grade(img, cut.transform.get("grade"))
    # Upscale small pictures once (with a light sharpen) so close framings stay crisp.
    target = WIDTH / max(MIN_BOX_WIDTH, 0.5) * 1.05
    if img.width < target:
        scale = target / img.width
        img = img.resize(
            (round(img.width * scale), round(img.height * scale)), Image.Resampling.LANCZOS
        )
        img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2))
    return img.convert("RGB")


def render_cut_frame(
    img: Image.Image,
    cut: Cut,
    t: float,
    extra_zoom: float = 1.0,
    shift: float = 0.0,
    *,
    clip: bool = False,
) -> Image.Image:
    box = cut.box
    if cut.transform.get("mirror") and not clip:  # clip frames arrive already mirrored
        # Framings were found on the unmirrored picture; mirror them with it.
        box = (1.0 - box[2], box[1], 1.0 - box[0], box[3])
    cx, cy, w, h = frame_box(box, img.size, 0.8 if clip else MIN_BOX_WIDTH)
    zoom, ox, oy, rot = camera(cut.camera, t, cut.duration)
    zoom *= extra_zoom * float(cut.transform.get("crop_zoom") or 1.0)
    w, h = w / zoom, h / zoom
    cx += (ox + shift) * w
    cy += oy * h
    margin = abs(math.sin(math.radians(rot))) * max(w, h) * 0.35
    cx = min(max(cx, w / 2 + margin), img.width - w / 2 - margin)
    cy = min(max(cy, h / 2 + margin), img.height - h / 2 - margin)
    scale = WIDTH / w  # output px per source px
    theta = math.radians(rot)
    a, b = math.cos(theta) / scale, -math.sin(theta) / scale
    d, e = math.sin(theta) / scale, math.cos(theta) / scale
    c = cx - a * WIDTH / 2 - b * HEIGHT / 2
    f = cy - d * WIDTH / 2 - e * HEIGHT / 2
    return img.transform(
        (WIDTH, HEIGHT), Image.Transform.AFFINE, (a, b, c, d, e, f), Image.Resampling.BILINEAR
    )


def vignette(strength: float = 0.35) -> Image.Image:
    """An L mask: 255 in the middle, darker towards the corners."""

    small = Image.new("L", (108, 192), 0)
    d = ImageDraw.Draw(small)
    for i in range(40):
        v = int(255 * (1 - strength * (1 - i / 39) ** 1.8))
        inset = i * 1.3
        d.ellipse([-30 + inset, -40 + inset * 1.6, 138 - inset, 232 - inset * 1.6], fill=v)
    return small.filter(ImageFilter.GaussianBlur(10)).resize(
        (WIDTH, HEIGHT), Image.Resampling.BILINEAR
    )


def light_leak(t: float, total: float) -> Image.Image:
    """A warm, slowly drifting glow from one edge (screen-blended)."""

    small = Image.new("RGB", (54, 96), (0, 0, 0))
    d = ImageDraw.Draw(small)
    phase = t / max(total, 0.1)
    x = -10 + 70 * phase
    y = 10 + 20 * math.sin(phase * math.pi)
    strength = 0.22 + 0.16 * math.sin(t * 1.3) ** 2
    for r, a in ((46, 0.25), (32, 0.45), (20, 0.8)):
        col = tuple(int(c * a * strength) for c in (255, 150, 70))
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    return small.filter(ImageFilter.GaussianBlur(9)).resize(
        (WIDTH, HEIGHT), Image.Resampling.BILINEAR
    )


# Drawing a reel takes every core. Let whatever the person is doing go first; programs these
# start (browser tabs) inherit it.
LOW_PRIORITY: dict[str, Any] = (
    {"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS} if os.name == "nt" else {}
)


def render_threads() -> int:
    """Cores for drawing frames: CONTENT_LAB_RENDER_THREADS, else up to 4 of this machine's."""

    try:
        wanted = int(os.environ.get("CONTENT_LAB_RENDER_THREADS") or 0)
    except ValueError:
        wanted = 0
    return max(1, wanted or min(4, os.cpu_count() or 1))


SUBJECT_POSITION = (80, 150)


def subject_label(subject: str) -> Image.Image:
    text = " ".join(subject.split())
    size = min(52, int(52 * 800 / max(1, font("bold", 52).getlength(text))))
    face = font("bold", max(1, size))
    label = Image.new("RGBA", (int(face.getlength(text)) + 52, 84))
    draw = ImageDraw.Draw(label)
    draw.rounded_rectangle((0, 0, label.width - 1, 83), radius=24, fill="#151515")
    draw.text((26, 41), text, font=face, anchor="lm", fill="white")
    return label


def render_reel(
    cuts: Sequence[Cut],
    captions: CaptionTrack,
    out: Path,
    *,
    audio: Path | None = None,
    overlays: Sequence[str] = ("vignette",),
    grain: float = 0.0,
    ffmpeg: str = "ffmpeg",
    first_frame: Path | None = None,
    subject: str = "",
    plate: bool = False,
) -> Path:
    """Draw and encode the cuts. ``plate`` marks silent footage that the designed renderer
    will decode and encode again: it is stored at a higher quality with a quicker preset
    (see PLATE_ENCODE), so it is never softer than a finished reel's own encode."""

    total = sum(c.duration for c in cuts)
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
        *(PLATE_ENCODE if plate else FINAL_ENCODE),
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
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, **LOW_PRIORITY)
    assert proc.stdin is not None
    grains = grain_frames((WIDTH, HEIGHT)) if grain else []
    vig = vignette() if "vignette" in overlays else None
    black = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    flash = Image.new("RGB", (WIDTH, HEIGHT), (255, 246, 232))
    leak = "light_leak" in overlays

    def picture(
        base: Image.Image,
        cut: Cut,
        t: float,
        tg: float,
        clip: bool,
        life: StillMotion | None,
        previous: Image.Image | None,
        frame_index: int,
    ) -> Image.Image:
        """Everything on one frame below the captions. Reads shared pictures, writes none."""
        if clip:
            base = apply_grade(base, cut.transform.get("grade"))
        extra_zoom, shift = 1.0, 0.0
        if cut.transition == "punch":
            extra_zoom = 1.0 + 0.12 * (1 - _ease_out(t / 0.25))
        if cut.transition == "whip" and t < 0.2:
            shift = 0.35 * (1 - _ease_out(t / 0.2))
        frame = render_cut_frame(base, cut, t, extra_zoom, shift, clip=clip)
        if life is not None:
            frame = life.apply(frame, tg)
        if cut.transition == "whip" and t < 0.2:
            blur = int(40 * (1 - t / 0.2))
            if blur > 2:
                frame = frame.filter(ImageFilter.BoxBlur(blur // 3)).resize((WIDTH, HEIGHT))
        if cut.transition == "fade" and previous is not None and t < 0.33:
            frame = Image.blend(previous, frame, _ease(t / 0.33))
        elif cut.transition == "flash" and t < 0.22:
            frame = Image.blend(frame, flash, 0.7 * (1 - t / 0.22))
        elif cut.transition == "dip" and t < 0.3:
            frame = Image.blend(black, frame, _ease(t / 0.3))
        if vig is not None:
            frame = Image.composite(frame, black, vig)
        if leak:
            frame = ImageChops.screen(frame, light_leak(tg, total))
        amount = float(cut.transform.get("grain") or grain or 0.0)
        if amount and grains:
            frame = blend_grain(frame, grains[frame_index % len(grains)], amount)
        return frame

    # Frames are drawn on several cores at once and written in order. Captions, the
    # first-frame picture and the frame a fade starts from stay in this thread, in order,
    # so the movie is pixel for pixel the one a single core would draw.
    threads = render_threads()
    window = threads * 2
    pending: deque[tuple[Future[Image.Image], float, bool]] = deque()
    previous: Image.Image | None = None
    written = 0

    label = subject_label(subject) if subject else None

    def finish() -> None:
        nonlocal previous, written
        job, tg, last = pending.popleft()
        frame = job.result()
        if captions.items:  # Silent footage plates have no caption layers.
            rgba = frame.convert("RGBA")
            captions.draw(rgba, tg)
            frame = rgba.convert("RGB")
        if last:
            previous = frame
        if label is not None and written < 2 * FPS:
            frame = frame.copy()
            frame.paste(label, SUBJECT_POSITION, label)
        if written == 0 and first_frame is not None:
            frame.save(first_frame)
        proc.stdin.write(frame.tobytes())
        written += 1

    frame_index = 0
    start = 0.0
    prepared: dict[int, Image.Image] = {}
    pool = ThreadPoolExecutor(max_workers=threads, thread_name_prefix="frames")
    try:
        for n_cut, cut in enumerate(cuts):
            frames = max(1, round(cut.duration * FPS))
            clip = None
            if cut.video is not None:
                clip = iter(
                    ClipReader(
                        cut.video,
                        start=cut.video_start,
                        duration=frames / FPS,
                        speed=float(cut.transform.get("speed") or 1.0),
                        mirror=bool(cut.transform.get("mirror")),
                        ffmpeg=ffmpeg,
                    )
                )
                base = cut.image
            else:
                key = id(cut.image)
                if key not in prepared:
                    prepared[key] = prepare(cut)
                base = prepared[key]
            life = StillMotion(cut.motion, seed=f"{n_cut}") if cut.motion and clip is None else None
            if life is not None:
                life.prime()
            if cut.transition == "fade":
                # A fade starts from the finished last frame of the cut before.
                while pending:
                    finish()
            # Only share the immutable picture below the captions. finish() still
            # draws each timed caption and the opening label on a separate copy.
            static = (
                cut.camera == "locked"
                and cut.transition == "cut"
                and clip is None
                and life is None
                and not leak
                and not grains
            )
            still = None
            for i in range(frames):
                t = i / FPS
                if clip is not None:
                    base = next(clip)  # read in order, here; graded with the frame
                if still is None:
                    job = pool.submit(
                        picture,
                        base,
                        cut,
                        t,
                        start + t,
                        clip is not None,
                        life,
                        previous,
                        frame_index,
                    )
                    if static:
                        still = job
                else:
                    job = still
                pending.append((job, start + t, i == frames - 1))
                frame_index += 1
                while len(pending) >= window:
                    finish()
            start += frames / FPS
        while pending:
            finish()
        proc.stdin.close()
        err = proc.stderr.read() if proc.stderr else b""
        if proc.wait(timeout=600) != 0:
            raise RuntimeError(f"ffmpeg failed: {err.decode(errors='replace')[-800:]}")
    except BaseException:
        proc.kill()
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    return out
