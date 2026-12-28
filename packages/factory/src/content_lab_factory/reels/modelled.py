"""The Real 3D level: the finished design acted out by modelled people, drawn by this computer.

The stage that draws a reel says where everybody, every thing and the camera is
(packages/reel-templates, toon/blocking.ts). packages/three-d builds that in Blender and draws it,
one clip a scene. The clips take the place of the drawing, as an AI film's do (reels/film.py):
words, voice, sounds and timing stay as they are. It costs no money, only time.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from content_lab_factory.reels import quality
from content_lab_factory.render import blender
from content_lab_factory.render.designed import node_binary

ROOT = Path(__file__).resolve().parents[5]
BLOCKING = ROOT / "packages/reel-templates/render/blocking.mjs"
DRAWER = ROOT / "packages/three-d/src/content_lab_three_d/reel.py"


@dataclass(frozen=True)
class Look:
    """How Blender draws one level."""

    # "workbench": flat paint, as Blender shows a model being worked on. "cycles": real light,
    # worked out by the processor. "eevee": its quick stand-in, for a graphics chip.
    engine: str
    # How often each picture is gone over before it is cleaned up. This is nearly all of the time.
    samples: int
    # Sharpness against the 1080 x 1920 movie.
    scale: float
    # Pictures a second. The movie has 30, so at 10 each is shown three times, as in stop motion.
    fps: int
    shadows: bool = True
    # How many boxes every shape is cut into along each side; its corners in one box become one.
    # 0 leaves it as it was made.
    boxes: int = 0
    # How far each piece is off its place, in metres, somewhere else on every picture.
    shake: float = 0.0
    # How many colours there are, for the look of an old screen. 0 for all of them.
    colours: int = 0
    # Colour put back into the pictures afterwards: real light comes out paler than flat paint.
    grade: str = ""


LOOKS = {
    quality.ROUGH: Look("workbench", 1, 0.15, 5, shadows=False, boxes=3, shake=0.012, colours=24),
    quality.QUICK: Look("workbench", 1, 0.4, 10, shadows=False, boxes=5),
    quality.GOOD: Look("workbench", 1, 0.667, 15),
    # Two goes over and a clean-up can't be told from the sixteen it had, which took five times as long.
    quality.MODELLED: Look("cycles", 2, 0.5, 30, grade="eq=contrast=1.15:saturation=1.12"),
}
# The first picture takes about a minute on the laptop and the rest seconds, so this long with
# nothing new means that it is stuck.
STUCK_S = 900


class ModelledError(RuntimeError):
    pass


def available() -> bool:
    return node_binary() is not None and BLOCKING.exists() and DRAWER.exists()


def _run(cmd: list[str], *, timeout: int) -> str:
    try:
        done = subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=timeout,
            encoding="utf-8", errors="replace",
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ModelledError(str(exc)[:400]) from None
    if done.returncode:
        raise ModelledError((done.stdout + done.stderr)[-600:])
    return done.stdout


def plan(
    props: dict[str, Any], folder: Path, fps: int = 15
) -> tuple[Path, list[dict[str, Any] | None]]:
    """Where everybody and everything is in each scene; None for scenes of words alone."""

    node = node_binary()
    if node is None or not BLOCKING.exists():
        raise ModelledError("Node.js or the 3D planner is not installed")
    job, out = folder / "blocking-job.json", folder / "blocking.json"
    job.write_text(json.dumps({"props": props, "fps": fps}), encoding="utf-8")
    try:
        _run([node, str(BLOCKING), str(job), str(out)], timeout=180)
        plans = json.loads(out.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ModelledError(f"the scenes could not be worked out in 3D: {exc}") from None
    finally:
        job.unlink(missing_ok=True)
    if not any(plans):
        raise ModelledError("no scene in this reel has a place or people in it to build")
    return out, plans


def _draw(program: str, job: Path, say: Callable[[int], None]) -> None:
    """Run Blender, counting its pictures; one that stops making any is ended."""

    log: list[str] = []
    drawn = 0
    proc = subprocess.Popen(
        [program, "--background", "--factory-startup", "--python-exit-code", "1",
         "--python", str(DRAWER), "--", str(job)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace", **blender.quietly(),
    )  # fmt: skip
    stuck = threading.Event()

    def give_up() -> None:
        stuck.set()
        proc.kill()

    timer = threading.Timer(STUCK_S, give_up)
    timer.daemon = True
    timer.start()
    finished = False
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            if line.startswith("3d scene"):
                drawn += 1
                say(drawn)
                timer.cancel()
                timer = threading.Timer(STUCK_S, give_up)
                timer.daemon = True
                timer.start()
            elif line.startswith("3d done"):
                finished = True
            else:
                log = [*log[-30:], line]
        code = proc.wait()
    finally:
        timer.cancel()
        if proc.poll() is None:
            proc.kill()
    if stuck.is_set():
        raise ModelledError(f"Blender stopped answering after {drawn} pictures")
    if code or not finished:
        raise ModelledError("Blender stopped: " + "".join(log)[-500:])


def _finish(look: Look) -> str:
    """From the drawn pictures to the movie's size and speed. An old screen has few colours, mixed
    from dots, and its pixels stay square when they are blown up."""

    sharpen = "scale=1080:1920:flags=lanczos"
    if look.grade:
        sharpen = f"{look.grade},{sharpen}"
    if look.colours:
        few = f"palettegen=max_colors={look.colours}"
        dots = "paletteuse=dither=bayer:bayer_scale=2,format=rgb24"
        sharpen = f"split[a][b];[a]{few}[p];[b][p]{dots},scale=1080:1920:flags=neighbor"
    return f"{sharpen},fps=30,tpad=stop_mode=clone:stop_duration=0.5"


def build(
    props: dict[str, Any],
    folder: Path,
    *,
    tools: Path,
    level: str = quality.MODELLED,
    ffmpeg: str = "ffmpeg",
    say: Callable[[int, int], None] = lambda done, of: None,
) -> dict[str, Any]:
    """Draw the reel's scenes in 3D into ``folder``. Returns what the browser needs to show them
    (``filmed``) and a record of it. Raises ModelledError: then the reel is drawn the usual way."""

    look = LOOKS[level]
    blocking, plans = plan(props, folder, look.fps)
    try:
        program = blender.ready(tools)
    except blender.BlenderError as exc:
        raise ModelledError(str(exc)) from None
    of = sum(math.ceil(p["seconds"] * p["fps"] - 1e-6) for p in plans if p)
    pictures = folder / "modelled"
    job = folder / "modelled-job.json"
    # Pictures from a drawing that was interrupted are kept, but never another design's or look's.
    mark = folder / "modelled-for.txt"
    made_for = hashlib.sha256(blocking.read_bytes() + repr(look).encode()).hexdigest()
    if not mark.exists() or mark.read_text(encoding="utf-8") != made_for:
        shutil.rmtree(pictures, ignore_errors=True)
        mark.write_text(made_for, encoding="utf-8")
    job.write_text(
        json.dumps(
            {"blocking": str(blocking), "out": str(pictures), "scenes": None}
            | {"engine": look.engine, "samples": look.samples, "scale": look.scale}
            | {"shadows": look.shadows, "boxes": look.boxes, "shake": look.shake}
        ),
        encoding="utf-8",
    )
    with blender.awake():
        _draw(program, job, lambda done: say(done, of))
    filmed: list[str | None] = []
    for n, scene in enumerate(plans):
        if scene is None:
            filmed.append(None)
            continue
        name = f"modelled-{n}.mp4"
        # A little longer than its scene, so the movie never runs out of it.
        _run(
            [ffmpeg, "-y", "-v", "error", "-framerate", str(look.fps),
             "-i", str(pictures / f"scene-{n}" / "%05d.jpg"),
             "-vf", _finish(look),
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p",
             str(folder / name)],
            timeout=600,
        )  # fmt: skip
        filmed.append(name)
    shutil.rmtree(pictures, ignore_errors=True)
    return {
        "filmed": filmed,
        "record": {
            "scenes": sum(p is not None for p in plans),
            "pictures": of,
            "engine": look.engine,
        },
    }
