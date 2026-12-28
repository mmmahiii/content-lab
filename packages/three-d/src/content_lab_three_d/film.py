"""Turning a scene that changes over time into finished frames."""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterable
from pathlib import Path

import bpy

# How much lighter the rough look is made, so that colours match the other looks.
LIFT = 1.2


def new_film(
    *,
    width: int = 1080,
    height: int = 1920,
    scale: float = 0.667,
    samples: int = 16,
    engine: str = "cycles",
    shadows: bool = True,
) -> None:
    """An empty scene with the camera, colour and quality settings every reel uses."""
    from . import paint, places

    bpy.ops.wm.read_factory_settings(use_empty=True)
    paint.forget()
    places.forget()
    scene = bpy.context.scene
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = width, height, round(scale * 100)
    r.image_settings.file_format = "JPEG"
    r.image_settings.quality = 94
    r.use_motion_blur = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"
    scene.view_settings.exposure = 0.85
    if engine == "workbench":
        _rough(scene, shadows)
        return
    if engine == "eevee":
        r.engine = "BLENDER_EEVEE"
        scene.eevee.taa_render_samples = samples
        scene.eevee.use_raytracing = True
        # No cleaning step: on the laptop it doubled the time and left blocky squares.
        return
    r.engine = "CYCLES"
    r.use_persistent_data = True
    c = scene.cycles
    c.samples = samples
    c.use_adaptive_sampling = False
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.denoising_prefilter = "FAST"
    c.max_bounces = 3
    c.diffuse_bounces = 2
    c.glossy_bounces = 2
    c.transmission_bounces = 1
    c.caustics_reflective = c.caustics_refractive = False
    c.sample_clamp_indirect = 4.0
    c.use_light_tree = True


def _rough(scene: bpy.types.Scene, shadows: bool) -> None:
    """The way Blender shows a model while somebody works on it: flat paint and one hard shadow."""
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = LIFT
    scene.view_settings.gamma = 1.25
    scene.display.render_aa = "8" if shadows else "OFF"  # the jagged edges are the look
    scene.display.light_direction = (0.45, 0.5, 0.74)
    scene.display.shadow_focus = 0.2
    look = scene.display.shading
    look.light = "STUDIO"
    look.color_type = "TEXTURE"
    look.show_shadows = shadows
    look.shadow_intensity = 0.3
    look.show_specular_highlight = shadows


def shoot(
    draw: Callable[[float], None],
    frames: Iterable[int],
    fps: float,
    folder: str | Path,
    *,
    say: Callable[[str], None] = print,
) -> None:
    """Draw the numbered frames into `folder`. Frames already there are kept, so a stopped film carries on."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for n in frames:
        path = folder / f"{n:05d}.jpg"
        if path.exists():
            continue
        start = time.perf_counter()
        draw(n / fps)
        part = folder / f".{n:05d}.part.jpg"
        bpy.context.scene.render.filepath = str(part)
        bpy.ops.render.render(write_still=True)
        os.replace(part, path)
        say(f"frame {n} {time.perf_counter() - start:.1f}s")
