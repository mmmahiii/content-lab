"""Turning a scene that changes over time into finished frames."""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterable
from pathlib import Path

import bpy


def new_film(
    *, width: int = 1080, height: int = 1920, scale: float = 0.667, samples: int = 16, engine: str = "cycles"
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
    if engine == "eevee":
        r.engine = "BLENDER_EEVEE"
        scene.eevee.taa_render_samples = samples
        scene.eevee.use_raytracing = True
        _clean(scene)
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


def _clean(scene: bpy.types.Scene) -> None:
    """Take the grain out of each picture. Half the samples and this look better than all of them raw."""
    tree = bpy.data.node_groups.new("clean", "CompositorNodeTree")
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    seen, clean, out = (
        tree.nodes.new(kind) for kind in ("CompositorNodeRLayers", "CompositorNodeDenoise", "NodeGroupOutput")
    )
    layer = scene.view_layers[0]
    layer.use_pass_normal = layer.use_pass_diffuse_color = True
    tree.links.new(seen.outputs["Image"], clean.inputs["Image"])
    tree.links.new(seen.outputs["Normal"], clean.inputs["Normal"])
    tree.links.new(seen.outputs["Diffuse Color"], clean.inputs["Albedo"])
    tree.links.new(clean.outputs["Image"], out.inputs["Image"])
    scene.compositing_node_group = tree
    scene.render.use_compositing = True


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
