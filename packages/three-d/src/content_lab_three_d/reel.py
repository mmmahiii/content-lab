"""Draw the scenes of a reel, as pictures in a folder for each scene. Runs inside Blender:

    blender --background --python reel.py -- job.json

or `python reel.py job.json` where `bpy` is installed. The job:

    {"blocking": path of what render/blocking.mjs wrote, "out": folder, "scenes": [0, 2] or null for
     all, "engine": "eevee" or "cycles", "samples": 16, "scale": 0.667,
     "shadows": true, "boxes": 0, "shake": 0.0}

Pictures already there are kept, so a stopped reel carries on where it was.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bpy  # noqa: F401  (brings mathutils with it)

from content_lab_three_d import film
from content_lab_three_d.places import Lights
from content_lab_three_d.scene import Planned
from content_lab_three_d.shots import Camera
from content_lab_three_d.stage import Stage


def draw_reel(job: dict) -> None:
    plans = json.loads(Path(job["blocking"]).read_text(encoding="utf-8"))
    wanted = job.get("scenes")
    for n, plan in enumerate(plans):
        if plan is None or (wanted is not None and n not in wanted):
            continue
        film.new_film(
            scale=job.get("scale", 0.667),
            samples=job.get("samples", 16),
            engine=job.get("engine", "eevee"),
            shadows=job.get("shadows", True),
        )
        scene = Planned(
            plan,
            Stage(boxes=job.get("boxes", 0), shake=job.get("shake", 0.0)),
            Lights(),
            Camera(),
            f"scene {n}",
        )
        frames = range(max(1, math.ceil(plan["seconds"] * plan["fps"])))
        film.shoot(
            scene.draw,
            frames,
            plan["fps"],
            Path(job["out"]) / f"scene-{n}",
            say=lambda text, n=n: print(f"3d scene {n} {text}", flush=True),
        )
    print("3d done", flush=True)


def main() -> None:
    words = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    try:
        draw_reel(json.loads(Path(words[0]).read_text(encoding="utf-8")))
    except Exception:  # noqa: BLE001
        import traceback

        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
