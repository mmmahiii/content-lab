"""The camera: where it stands, what it looks at, and small moves that keep a shot alive."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import bpy
from mathutils import Vector


@dataclass(frozen=True)
class View:
    at: tuple[float, float, float]
    aim: tuple[float, float, float]
    lens: float = 50.0
    roll: float = 0.0
    focus: float | None = None  # metres; None is on whatever it is aimed at
    blur: float = 2.8  # f-stop: lower is blurrier behind


def ease(k: float) -> float:
    k = min(max(k, 0.0), 1.0)
    return k * k * (3 - 2 * k)


def glide(a: View, b: View, k: float) -> View:
    def m(p: Any, q: Any) -> Any:
        return (
            tuple(x + (y - x) * k for x, y in zip(p, q, strict=True))
            if isinstance(p, tuple)
            else p + (q - p) * k
        )

    return View(
        m(a.at, b.at),
        m(a.aim, b.aim),
        m(a.lens, b.lens),
        m(a.roll, b.roll),
        None if a.focus is None or b.focus is None else m(a.focus, b.focus),
        m(a.blur, b.blur),
    )


class Camera:
    def __init__(self) -> None:
        data = bpy.data.cameras.new("camera")
        self.thing = bpy.data.objects.new("camera", data)
        bpy.context.scene.collection.objects.link(self.thing)
        bpy.context.scene.camera = self.thing
        data.sensor_fit = "VERTICAL"
        data.sensor_height = 36
        data.dof.use_dof = True

    def look(self, view: View, shake: float = 0.0, t: float = 0.0) -> None:
        at, aim = Vector(view.at), Vector(view.aim)
        if shake:
            at = at + Vector((math.sin(t * 61), 0, math.cos(t * 53))) * shake
        turn = (aim - at).to_track_quat("-Z", "Y").to_euler()
        self.thing.location = at
        self.thing.rotation_euler = turn
        if view.roll:
            self.thing.rotation_euler = (turn.to_matrix().to_4x4() @ _roll(view.roll)).to_euler()
        data = self.thing.data
        data.lens = view.lens
        data.dof.focus_distance = view.focus or (aim - at).length
        # The world is toy-sized, so the opening is scaled to keep a film-like depth.
        data.dof.aperture_fstop = view.blur


def _roll(degrees: float) -> Any:
    from mathutils import Matrix

    return Matrix.Rotation(math.radians(degrees), 4, "Z")
