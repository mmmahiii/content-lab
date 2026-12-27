"""Where a scene happens: rooms and outdoors, built to be seen from the front, and their light."""

from __future__ import annotations

import math
import random
from typing import Any

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import film, paint, things
from .paint import mix
from .shapes import ball, join, slab, tube, turned
from .stage import Stage


def put(x: float, y: float, z: float = 0.0, turn: float = 0.0, size: float = 1.0) -> Matrix:
    return Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(turn), 4, "Z") @ Matrix.Scale(size, 4)


class Lights:
    """Lamps by name, so they can change through a scene (night falling, a window's daylight)."""

    def __init__(self) -> None:
        self.lamps: dict[str, Any] = {}
        world = bpy.data.worlds.new("sky")
        bpy.context.scene.world = world
        if world.node_tree is None:
            world.use_nodes = True
        self.sky = world.node_tree.nodes["Background"]

    def ambient(self, colour: str, strength: float, night: float = 0.0) -> None:
        self.sky.inputs[0].default_value = paint.rgb(colour)
        self.sky.inputs[1].default_value = strength
        if paint.flat():
            # No lamps there, so the whole picture is dimmed instead.
            bpy.context.scene.view_settings.exposure = film.LIFT - 1.3 * night

    def start(self) -> None:
        for lamp in self.lamps.values():
            lamp.hide_render = True

    def area(
        self,
        name: str,
        at: tuple[float, float, float],
        aim: tuple[float, float, float],
        power: float,
        size: float,
        colour: str,
    ) -> None:
        self._lamp(name, "AREA", at, aim, power, size, colour)

    def sun(
        self,
        name: str,
        at: tuple[float, float, float],
        aim: tuple[float, float, float],
        power: float,
        soft: float,
        colour: str,
    ) -> None:
        self._lamp(name, "SUN", at, aim, power, soft, colour)

    def _lamp(
        self,
        name: str,
        kind: str,
        at: tuple[float, float, float],
        aim: tuple[float, float, float],
        power: float,
        size: float,
        colour: str,
    ) -> None:
        lamp = self.lamps.get(name)
        if lamp is None:
            lamp = bpy.data.objects.new(name, bpy.data.lights.new(name, kind))
            bpy.context.scene.collection.objects.link(lamp)
            self.lamps[name] = lamp
        lamp.hide_render = power <= 0
        lamp.location = at
        lamp.rotation_euler = (Vector(aim) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
        lamp.data.energy = power
        lamp.data.color = paint.rgb(colour)[:3]
        if kind == "AREA":
            lamp.data.size = size
            lamp.data.spread = math.radians(100 if name in ("window light", "rim") else 180)
        else:
            lamp.data.angle = size


def room(
    stage: Stage,
    wall: str,
    floor: str,
    *,
    kind: str = "wall",
    boards: str = "planks",
    back: float = 1.35,
    wide: float = 6.0,
    window: tuple[float, float, float, float] | None = None,
    skirting: str = "#fbf3e4",
) -> None:
    """A back wall with a hole for a window (x, z, width, height), a floor, and a skirting board."""
    stage.put(
        "floor",
        None if stage.has("floor") else slab((wide, 5, 0.1), (0, back - 2.5, -0.05), corner=0.005),
        paint.paint(floor, boards),
    )
    h = 3.2
    pieces = []
    if window:
        x, z, w, t = window
        left, right = x - w / 2, x + w / 2
        pieces = [
            slab((left + wide / 2, 0.1, h), ((left - wide / 2) / 2, back + 0.05, h / 2), corner=0.001),
            slab((wide / 2 - right, 0.1, h), ((right + wide / 2) / 2, back + 0.05, h / 2), corner=0.001),
            slab((w, 0.1, z - t / 2), (x, back + 0.05, (z - t / 2) / 2), corner=0.001),
            slab((w, 0.1, h - z - t / 2), (x, back + 0.05, (h + z + t / 2) / 2), corner=0.001),
        ]
        bars = [
            slab((w + 0.12, 0.14, 0.05), (x, back + 0.01, z + s * (t / 2 + 0.01)), corner=0.01)
            for s in (-1, 1)
        ]
        bars += [
            slab((0.05, 0.14, t + 0.06), (x + s * (w / 2 + 0.01), back + 0.01, z), corner=0.01)
            for s in (-1, 1)
        ]
        bars += [
            slab((0.03, 0.05, t), (x, back + 0.04, z), corner=0.006),
            slab((w, 0.05, 0.03), (x, back + 0.04, z), corner=0.006),
            slab((w + 0.2, 0.2, 0.04), (x, back - 0.03, z - t / 2 - 0.03), corner=0.012),
        ]
        stage.put("window", None if stage.has("window") else join(*bars), paint.paint("#fbf3e4", "plastic"))
    else:
        pieces = [slab((wide, 0.1, h), (0, back + 0.05, h / 2), corner=0.001)]
    stage.put("wall", None if stage.has("wall") else join(*pieces), paint.paint(wall, kind), smooth=False)
    stage.put(
        "skirting",
        None if stage.has("skirting") else slab((wide, 0.035, 0.12), (0, back - 0.017, 0.06), corner=0.01),
        paint.paint(skirting, "plastic"),
    )


def curtains(stage: Stage, x: float, z: float, w: float, h: float, colour: str, back: float = 1.35) -> None:
    for s in (-1, 1):
        key = f"curtain{s}"
        shape = None
        if not stage.has(key):
            n = 60
            line = np.linspace(-0.2, 0.2, n)
            fold = 0.03 * np.sin(np.linspace(0, 7 * 2 * math.pi, n))
            rows = []
            for zz in np.linspace(z - h / 2 - 0.22, z + h / 2 + 0.16, 8):
                pinch = 1 - 0.12 * math.sin(math.pi * (zz - z + h / 2) / h)
                rows.append(
                    np.stack(
                        [x + s * (w / 2 + 0.12) + line * pinch, back - 0.09 + fold, np.full(n, zz)], axis=-1
                    )
                )
            from .shapes import loft

            shape = loft(rows, closed=False)
        stage.put(key, shape, paint.paint(colour, "cloth"))
    stage.put(
        "rail",
        None
        if stage.has("rail")
        else tube(
            [
                (x - w / 2 - 0.4, back - 0.09, z + h / 2 + 0.18),
                (x + w / 2 + 0.4, back - 0.09, z + h / 2 + 0.18),
            ],
            0.014,
        ),
        paint.paint("#8a5a35", "wood"),
    )


def city(stage: Stage, x: float, z: float, night: float, back: float = 1.35) -> None:
    """Buildings beyond a window; `night` runs from 0 (day) to 1."""
    sky = mix("#a9dcf0", "#141c3a", night)
    stage.put(
        "beyond",
        None if stage.has("beyond") else slab((5, 0.02, 4), (x, back + 1.9, z), corner=0.001),
        paint.light(sky, 1.0 + 0.6 * (1 - night)),
    )
    rng = random.Random(8)
    blocks, lit = [], []
    for i in range(7):
        w, h, bx = rng.uniform(0.28, 0.42), rng.uniform(0.5, 1.15), x - 1.15 + i * 0.36
        blocks.append(slab((w, 0.2, h), (bx, back + 1.4, z - 0.75 + h / 2), corner=0.01))
        for c in range(3):
            for r in range(int(h / 0.13)):
                if rng.random() < 0.55:
                    lit.append(
                        slab(
                            (0.05, 0.02, 0.06),
                            (bx + (c - 1) * 0.1, back + 1.295, z - 0.68 + r * 0.13),
                            corner=0.003,
                            steps=1,
                        )
                    )
    stage.put(
        "blocks",
        None if stage.has("blocks") else join(*blocks),
        paint.paint(mix("#7fa7ba", "#1c2544", night)),
    )
    if night > 0.4:
        stage.put(
            "lit windows", None if stage.has("lit windows") else join(*lit), paint.light("#ffcf7a", 1.6)
        )
        stage.put(
            "moon",
            None if stage.has("moon") else ball(0.11, (x + 0.26, back + 1.6, z + 0.33)),
            paint.light("#fff3cf", 2.6),
        )


def living_room(stage: Stage, lights: Lights, t: float = 0.0, colours: dict[str, str] | None = None) -> None:
    c = {"wall": "#efd9b4", "floor": "#c08a5c", "sofa": "#2f8f94", "rug": "#d9604a", "curtain": "#d9734e"} | (
        colours or {}
    )
    room(stage, c["wall"], c["floor"], window=(-1.15, 1.42, 0.8, 1.0))
    curtains(stage, -1.15, 1.42, 0.8, 1.0, c["curtain"])
    city(stage, -1.15, 1.42, 0.0)
    for name, make, at in (
        ("sofa", lambda: things.sofa(c["sofa"]), put(0.35, 0.85)),
        ("rug", lambda: things.rug(c["rug"]), put(0.1, -0.25)),
        ("lamp", lambda: things.floor_lamp(), put(1.42, 0.95)),
        ("print", lambda: things.frame(picture=0, w=0.5, h=0.42), put(0.1, 1.33, 1.42)),
        ("print 2", lambda: things.frame(picture=1), put(0.66, 1.33, 1.48)),
        ("plant", lambda: things.plant(), put(-1.0, 0.85, 0, 20, 1.45)),
    ):
        furnish(stage, name, make, at)
    lights.ambient("#cfe4ff", 0.42)
    lights.area("window light", (-2.4, -1.6, 2.7), (0.1, 0.2, 0.6), 150, 1.1, "#ffdfb0")
    lights.area("fill", (2.6, -2.6, 1.9), (0, 0, 0.8), 38, 2.2, "#c9defa")
    lights.area("rim", (1.2, 1.15, 2.7), (0, 0, 1.0), 28, 0.8, "#ffe6bf")


_kept: dict[str, things.Thing] = {}


def furnish(stage: Stage, name: str, make: Any, at: Matrix) -> None:
    if name not in _kept:
        _kept[name] = make()
    _kept[name].draw(stage, name, at)


def forget() -> None:
    _kept.clear()


def study(
    stage: Stage,
    lights: Lights,
    t: float = 0.0,
    night: float = 1.0,
    colours: dict[str, str] | None = None,
    hours: float = 1.3,
) -> None:
    c = {"wall": "#b9c6b4", "floor": "#a8744c", "desk": "#b9794a", "curtain": "#33507a"} | (colours or {})
    room(stage, c["wall"], c["floor"], window=(0.55, 1.5, 0.85, 0.95))
    curtains(stage, 0.55, 1.5, 0.85, 0.95, c["curtain"])
    city(stage, 0.55, 1.5, night)
    furnish(stage, "bookcase", lambda: things.bookcase(), put(-1.05, 1.17))
    furnish(stage, "clock face", lambda: things.clock(hours), put(-0.28, 1.33, 1.78))
    furnish(stage, "study plant", lambda: things.plant("#e8a92c"), put(1.3, 0.95, 0, 0, 1.4))
    for name, turn in (("hour", hours * 30), ("minute", hours * 360)):
        _kept["clock face"].parts[name].at = Matrix.Rotation(math.radians(turn), 4, "Y")
    day = 1 - night
    lights.ambient(mix("#dcebff", "#5a6fb8", night), 0.2 + 0.26 * day, night)
    lights.area(
        "window light",
        (0.85, 1.15, 2.3),
        (0.0, -0.3, 0.6),
        26 + 14 * day,
        0.7,
        mix("#fff0d0", "#7d9cff", night),
    )
    lights.area(
        "sun in",
        (-2.6, -2.2, 2.6),
        (0.1, 0.1, 0.6),
        130 * day + 16 * night,
        1.2,
        mix("#ffe3b8", "#8aa4ff", night),
    )
    lights.area(
        "fill",
        (2.4, -2.6, 1.6),
        (0, 0, 0.7),
        26 * day + 13 * night,
        2.0,
        mix("#d4e4ff", "#ffb27a", night * 0.7),
    )


def street(stage: Stage, lights: Lights, t: float = 0.0, colours: dict[str, str] | None = None) -> None:
    stage.put(
        "pavement",
        None if stage.has("pavement") else slab((9, 2.6, 0.12), (0, 0.2, -0.06), corner=0.02),
        paint.paint("#d3c3ab", "ground"),
    )
    joints = [
        slab((0.012, 2.6, 0.004), (-4.2 + i * 0.7, 0.2, 0.001), corner=0.001, steps=1) for i in range(13)
    ] + [slab((9, 0.012, 0.004), (0, y, 0.001), corner=0.001, steps=1) for y in (-0.6, 0.1, 0.8)]
    stage.put("joints", None if stage.has("joints") else join(*joints), paint.paint("#a39378"))
    stage.put(
        "lawn",
        None if stage.has("lawn") else slab((16, 9, 0.1), (0, 6.0, -0.07), corner=0.01),
        paint.paint("#8cbb62", "grass"),
    )
    stage.put(
        "road",
        None if stage.has("road") else slab((16, 3, 0.1), (0, -2.65, -0.14), corner=0.01),
        paint.paint("#5c6470", "ground"),
    )
    stage.put(
        "sky",
        None if stage.has("sky") else slab((40, 0.1, 24), (0, 14, 6), corner=0.001),
        paint.light("#86cdf2", 1.0),
    )
    for name, make, at in (
        ("house 1", lambda: things.house("#f3dcb4", "#c9503c"), put(-1.75, 3.6, 0, 6)),
        (
            "house 2",
            lambda: things.house("#e9b9a0", "#5a6f8c", door="#e8a92c", h=1.75),
            put(0.45, 4.0, 0, -3),
        ),
        ("house 3", lambda: things.house("#cfe0d0", "#c9503c", door="#33507a"), put(2.6, 3.7, 0, -8)),
        ("tree 1", lambda: things.tree(), put(-2.75, 2.4)),
        ("tree 2", lambda: things.tree("#74ae4f", 1.8, 5), put(1.6, 2.5)),
        ("tree 3", lambda: things.tree("#4f9560", 1.5, 9), put(-0.62, 2.7)),
        ("bench", lambda: things.bench(), put(0.0, 0.62)),
        ("bus stop", lambda: things.bus_stop(), put(-0.92, 0.55)),
        ("bin", lambda: things.bin_(), put(1.0, 0.72)),
        ("cloud 1", lambda: things.cloud(1), put(-2.6 + 0.02 * t, 11, 5.2, 0, 1.2)),
        ("cloud 2", lambda: things.cloud(6), put(2.4 + 0.02 * t, 11.5, 6.3, 0, 1.0)),
    ):
        furnish(stage, name, make, at)
    lights.ambient("#bfe0ff", 0.62)
    lights.sun("sun", (-3, -4, 5), (0, 0, 0), 4.2, 0.09, "#ffe7c0")
    lights.area("fill", (2.8, -2.6, 1.8), (0, 0, 0.9), 30, 2.2, "#dbeaff")


def glow(
    lights: Lights, name: str, at: Vector, aim: Vector, power: float, colour: str, size: float = 0.3
) -> None:
    """Light from a screen onto a face."""
    lights.area(name, tuple(at), tuple(aim), power, size, colour)


__all__ = ["Lights", "living_room", "street", "study", "turned"]
