"""Props: each is a list of parts standing on z = 0, its front towards the camera (-Y)."""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from mathutils import Matrix

from . import paint
from .paint import mix
from .shapes import Shape, ball, flat, hoop, join, loft, moved, pillow, slab, smooth_path, tube, turned
from .stage import Stage


@dataclass
class Part:
    shape: Shape
    material: Any
    flat: np.ndarray | None = None
    smooth: bool = True
    at: Matrix = field(default_factory=lambda: Matrix.Identity(4))


@dataclass
class Thing:
    parts: dict[str, Part]
    size: tuple[float, float, float] = (0.3, 0.3, 0.3)  # width, depth, height

    def draw(self, stage: Stage, key: str, at: Matrix) -> None:
        for name, part in self.parts.items():
            full = f"{key}/{name}"
            stage.put(
                full,
                None if stage.has(full) else part.shape,
                part.material,
                at @ part.at,
                flat=part.flat,
                smooth=part.smooth,
            )


def _p(shape: Shape, colour: str, kind: str = "plain", **k: Any) -> Part:
    return Part(shape, paint.paint(colour, kind), **k)


def panel(w: float, h: float, at: tuple[float, float, float] = (0, 0, 0)) -> tuple[Shape, np.ndarray]:
    """An upright rectangle facing the camera, with the flat coordinates a picture needs."""
    x, y, z = at
    v = np.array(
        [
            (x - w / 2, y, z - h / 2),
            (x + w / 2, y, z - h / 2),
            (x + w / 2, y, z + h / 2),
            (x - w / 2, y, z + h / 2),
        ],
        float,
    )
    return (v, [(0, 1, 2, 3)]), np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float)


# -- things people hold and use ---------------------------------------------------


def laptop(
    colour: str = "#5f7f8c", picture: str | None = None, open_: float = 104, shine: float = 2.0
) -> Thing:
    w, d = 0.46, 0.31
    body = mix(colour, "#ffffff", 0.15)
    parts = {"base": _p(slab((w, d, 0.022), (0, 0, 0.011), corner=0.01), body, "plastic")}
    keys = [
        slab(
            (0.034, 0.03, 0.008),
            (-w / 2 + 0.045 + c * 0.0412, 0.09 - r * 0.0385, 0.025),
            corner=0.004,
            steps=2,
        )
        for r in range(4)
        for c in range(10)
    ]
    parts["keys"] = _p(join(*keys), "#27303a", "plastic")
    parts["pad"] = _p(
        slab((0.13, 0.07, 0.004), (0, -0.105, 0.0225), corner=0.002), mix(body, "#000000", 0.18), "plastic"
    )
    hinge = Matrix.Translation((0, d / 2 - 0.008, 0.022)) @ Matrix.Rotation(math.radians(90 - open_), 4, "X")
    parts["lid"] = Part(
        slab((w, 0.016, 0.31), (0, 0.008, 0.157), corner=0.0078), paint.paint(body, "plastic"), at=hinge
    )
    parts["rim"] = Part(
        slab((w - 0.012, 0.006, 0.298), (0, -0.001, 0.157), corner=0.003),
        paint.paint("#101418", "plastic"),
        at=hinge,
    )
    screen, uv = panel(w - 0.04, 0.266, (0, -0.0055, 0.16))
    parts["screen"] = Part(
        screen,
        paint.picture(picture, shine=shine) if picture else paint.light("#7fd3e6", shine),
        flat=uv,
        smooth=False,
        at=hinge,
    )
    return Thing(parts, (w, d, 0.33))


def phone(colour: str = "#1d2630", picture: str | None = None, shine: float = 1.7) -> Thing:
    w, h = 0.125, 0.235
    screen, uv = panel(w - 0.014, h - 0.018, (0, -0.0101, h / 2))
    return Thing(
        {
            "body": _p(slab((w, 0.018, h), (0, 0, h / 2), corner=0.0088), colour, "gloss"),
            "screen": Part(
                screen,
                paint.picture(picture, shine=shine) if picture else paint.light("#e9f4f2", shine),
                flat=uv,
                smooth=False,
            ),
            "lens": _p(
                join(
                    *[
                        ball((0.012, 0.006, 0.012), (0.035, 0.01, h - 0.03 - i * 0.03), rows=8, around=16)
                        for i in range(2)
                    ]
                ),
                "#05070a",
                "gloss",
            ),
        },
        (w, 0.02, h),
    )


def coin(colour: str = "#f0b93a") -> Thing:
    return Thing(
        {
            "disc": _p(
                join(
                    turned(
                        [(0.0, 0), (0.034, 0), (0.037, 0.003), (0.037, 0.009), (0.034, 0.012), (0, 0.012)]
                    ),
                    hoop(0.03, 0.003, (0, 0, 0.012)),
                ),
                colour,
                "metal",
            )
        },
        (0.075, 0.075, 0.012),
    )


def mug(colour: str = "#d9483b") -> Thing:
    cup = turned(
        [
            (0.0, 0.0),
            (0.038, 0.0),
            (0.045, 0.008),
            (0.047, 0.09),
            (0.044, 0.095),
            (0.04, 0.09),
            (0.039, 0.02),
            (0.0, 0.015),
        ]
    )
    handle = tube(
        smooth_path([(0.044, 0, 0.075), (0.078, 0, 0.07), (0.08, 0, 0.035), (0.044, 0, 0.02)], 6),
        0.0085,
        around=10,
    )
    return Thing(
        {
            "cup": _p(join(cup, handle), colour, "gloss"),
            "drink": _p(turned([(0, 0.076), (0.0405, 0.076), (0.04, 0.074)]), "#4a2a17", "gloss"),
        },
        (0.12, 0.1, 0.095),
    )


def purse(colour: str = "#b8455f") -> Thing:
    bag = pillow((0.17, 0.09, 0.13), (0, 0, 0.066), power=3)
    clasp = tube(
        [(0.075 * math.cos(a), 0, 0.12 + 0.035 * math.sin(a)) for a in np.linspace(0, math.pi, 16)],
        0.008,
        around=10,
    )
    beads = [ball(0.013, (s * 0.012, 0, 0.167), rows=10, around=14) for s in (-1, 1)]
    return Thing(
        {"bag": _p(bag, colour, "cloth"), "clasp": _p(join(clasp, *beads), "#f0b93a", "metal")},
        (0.17, 0.09, 0.17),
    )


def book(colour: str = "#2f6fa8") -> Thing:
    return Thing(
        {
            "cover": _p(slab((0.15, 0.03, 0.21), (0, 0, 0.105), corner=0.006), colour, "cloth"),
            "pages": _p(slab((0.146, 0.022, 0.214), (0.006, 0, 0.105), corner=0.002), "#f6efdf"),
        },
        (0.15, 0.03, 0.21),
    )


def paper(colour: str = "#fbf7ee") -> Thing:
    lines = [slab((0.12, 0.002, 0.006), (0, -0.004, 0.05 + i * 0.025), corner=0.001) for i in range(6)]
    return Thing(
        {
            "sheet": _p(slab((0.17, 0.004, 0.23), (0, 0, 0.115), corner=0.002), colour),
            "words": _p(join(*lines), "#8a97a5"),
        },
        (0.17, 0.01, 0.23),
    )


def box(colour: str = "#c99a5f") -> Thing:
    return Thing(
        {
            "box": _p(slab((0.34, 0.28, 0.26), (0, 0, 0.13), corner=0.012), colour, "ground"),
            "tape": _p(
                slab((0.055, 0.284, 0.264), (0, 0, 0.13), corner=0.012),
                mix(colour, "#ffffff", 0.45),
                "plastic",
            ),
        },
        (0.34, 0.28, 0.26),
    )


def plant(pot: str = "#d9734e", leaf: str = "#3f8f58") -> Thing:
    rng = random.Random(4)
    leaves = []
    for i in range(15):
        a, tall, out = i * 2.4, rng.uniform(0.2, 0.36), rng.uniform(0.09, 0.19)
        x, y = math.cos(a), math.sin(a)
        spine = smooth_path(
            [
                (0, 0, 0.13),
                (x * out * 0.45, y * out * 0.45, 0.13 + tall * 0.75),
                (x * out * 1.25, y * out * 1.25, 0.13 + tall * 0.82),
            ],
            6,
        )
        k = np.linspace(0, 1, len(spine))
        w = 0.042 * np.sin(np.pi * k**1.4) + 0.004
        side = np.array([-y, x, 0.0])
        rows = [
            np.array([c - side * ww, c + np.array([0, 0, 0.008]), c + side * ww, c - np.array([0, 0, 0.006])])
            for c, ww in zip(spine, w, strict=True)
        ]
        leaves.append(loft(rows))
    vase = turned(
        [
            (0, 0),
            (0.06, 0),
            (0.07, 0.01),
            (0.092, 0.13),
            (0.1, 0.135),
            (0.1, 0.155),
            (0.088, 0.155),
            (0.082, 0.13),
            (0, 0.128),
        ]
    )
    return Thing(
        {
            "pot": _p(vase, pot, "plain"),
            "soil": _p(turned([(0, 0.135), (0.085, 0.133)]), "#3a2419", "ground"),
            "leaves": _p(join(*leaves), leaf, "leaf"),
        },
        (0.4, 0.4, 0.5),
    )


def desk_lamp(colour: str = "#e8a92c", on: bool = True) -> Thing:
    arm = tube(smooth_path([(0.0, 0.03, 0.02), (0.0, 0.05, 0.24), (-0.1, 0.0, 0.37)], 8), 0.009, around=10)
    shade = moved(
        turned([(0.03, 0.055), (0.04, 0.05), (0.088, -0.05), (0.083, -0.05), (0.036, 0.04), (0.01, 0.045)]),
        (-0.13, 0, 0.35),
        (0, 28, 0),
    )
    return Thing(
        {
            "foot": _p(
                turned([(0, 0), (0.075, 0), (0.078, 0.012), (0.02, 0.026), (0, 0.026)]), colour, "plastic"
            ),
            "arm": _p(arm, "#30343c", "metal"),
            "shade": _p(shade, colour, "plastic"),
            "bulb": Part(ball(0.032, (-0.142, 0, 0.32)), paint.light("#ffd694", 14.0 if on else 0.2)),
        },
        (0.25, 0.16, 0.42),
    )


def floor_lamp(colour: str = "#f4e3c0", on: bool = True) -> Thing:
    shade = turned([(0.1, 1.38), (0.17, 1.12), (0.166, 1.12), (0.097, 1.375)])
    return Thing(
        {
            "pole": _p(
                join(turned([(0, 0), (0.12, 0), (0.12, 0.02), (0.012, 0.035), (0.012, 1.3), (0, 1.3)])),
                "#30343c",
                "metal",
            ),
            "shade": Part(shade, paint.light(colour, 1.7) if on else paint.paint(colour, "cloth")),
        },
        (0.34, 0.34, 1.4),
    )


# -- furniture --------------------------------------------------------------------


def sofa(colour: str = "#2f8f94", cushions: str = "#e8a92c") -> Thing:
    w = 1.65
    legs = [
        turned([(0, 0), (0.02, 0), (0.028, 0.09), (0, 0.09)], (x, y, 0))
        for x in (-0.7, 0.7)
        for y in (-0.22, 0.24)
    ]
    body = [
        slab((w, 0.62, 0.16), (0, 0, 0.16), corner=0.05),
        pillow((w - 0.1, 0.24, 0.62), (0, 0.23, 0.44), power=8),
    ]
    seats = [pillow((0.68, 0.54, 0.17), (s * 0.345, -0.05, 0.305), power=7) for s in (-1, 1)]
    backs = [pillow((0.68, 0.19, 0.42), (s * 0.345, 0.14, 0.55), power=6) for s in (-1, 1)]
    arms = [pillow((0.2, 0.68, 0.47), (s * 0.79, -0.01, 0.31), power=7) for s in (-1, 1)]
    small = [
        moved(pillow((0.34, 0.12, 0.32), power=4.5), (-0.5, -0.02, 0.53), (-14, -12, 8)),
        moved(pillow((0.3, 0.12, 0.3), power=4.5), (0.52, -0.02, 0.52), (-14, 10, -8)),
    ]
    return Thing(
        {
            "legs": _p(join(*legs), "#8a5a35", "wood"),
            "body": _p(join(*body), mix(colour, "#000000", 0.08), "cloth"),
            "seats": _p(join(*seats, *backs), colour, "cloth"),
            "arms": _p(join(*arms), mix(colour, "#000000", 0.05), "cloth"),
            "cushion 1": _p(small[0], cushions, "cloth"),
            "cushion 2": _p(small[1], "#f0dfc0", "cloth"),
        },
        (1.8, 0.68, 0.76),
    )


def desk(colour: str = "#b9794a", w: float = 1.25) -> Thing:
    top = slab((w, 0.6, 0.045), (0, 0, 0.5275), corner=0.016)
    legs = [
        tube([(-w / 2 + 0.07, y, 0.0), (-w / 2 + 0.09, y * 0.92, 0.51)], [0.018, 0.027], around=14)
        for y in (-0.23, 0.23)
    ]
    chest = slab((0.34, 0.5, 0.45), (w / 2 - 0.2, 0.02, 0.28), corner=0.014)
    fronts = [
        slab((0.3, 0.02, 0.125), (w / 2 - 0.2, -0.235, 0.13 + i * 0.142), corner=0.008) for i in range(3)
    ]
    knobs = [ball(0.015, (w / 2 - 0.2, -0.255, 0.13 + i * 0.142), rows=10, around=14) for i in range(3)]
    return Thing(
        {
            "top": _p(top, colour, "wood"),
            "legs": _p(join(*legs), mix(colour, "#000000", 0.25), "wood"),
            "chest": _p(chest, mix(colour, "#000000", 0.12), "wood"),
            "drawers": _p(join(*fronts), mix(colour, "#ffffff", 0.12), "wood"),
            "knobs": _p(join(*knobs), "#f0c662", "metal"),
        },
        (w, 0.6, 0.55),
    )


def table(colour: str = "#b9794a", w: float = 1.1) -> Thing:
    top = slab((w, 0.62, 0.05), (0, 0, 0.525), corner=0.02)
    legs = [
        tube(
            [(sx * (w / 2 - 0.07), sy * 0.25, 0.0), (sx * (w / 2 - 0.1), sy * 0.22, 0.51)],
            [0.02, 0.032],
            around=14,
        )
        for sx in (-1, 1)
        for sy in (-1, 1)
    ]
    return Thing(
        {"top": _p(top, colour, "wood"), "legs": _p(join(*legs), mix(colour, "#000000", 0.2), "wood")},
        (w, 0.62, 0.55),
    )


def chair(colour: str = "#d9734e") -> Thing:
    """Its back is towards +Y, so somebody sitting on it faces the camera."""
    legs = [
        tube([(sx * 0.17, sy * 0.15, 0), (sx * 0.14, sy * 0.12, 0.27)], [0.014, 0.02], around=12)
        for sx in (-1, 1)
        for sy in (-1, 1)
    ]
    posts = [tube([(sx * 0.15, 0.15, 0.28), (sx * 0.16, 0.21, 0.72)], 0.016, around=12) for sx in (-1, 1)]
    return Thing(
        {
            "legs": _p(join(*legs, *posts), "#8a5a35", "wood"),
            "seat": _p(pillow((0.4, 0.38, 0.075), (0, 0, 0.285), power=6), colour, "cloth"),
            "back": _p(
                moved(pillow((0.36, 0.06, 0.24), power=5), (0, 0.195, 0.6), (-7, 0, 0)), colour, "cloth"
            ),
        },
        (0.42, 0.42, 0.75),
    )


def bookcase(colour: str = "#8f5b38", w: float = 0.85, h: float = 1.5, seed: int = 3) -> Thing:
    rng = random.Random(seed)
    frame = [slab((0.04, 0.28, h), (s * (w / 2), 0, h / 2), corner=0.008) for s in (-1, 1)]
    levels = [0.03 + i * (h - 0.06) / 4 for i in range(5)]
    frame += [slab((w, 0.28, 0.035), (0, 0, z), corner=0.008) for z in levels] + [
        slab((w, 0.02, h), (0, 0.13, h / 2), corner=0.004)
    ]
    colours = ["#d9483b", "#2f8f94", "#e8a92c", "#33507a", "#f0dfc0", "#7a4a6b", "#5b8f52"]
    stacks: dict[str, list[Shape]] = {}
    for z in levels[:-1]:
        x = -w / 2 + 0.05
        while x < w / 2 - 0.09:
            thick, tall = rng.uniform(0.028, 0.05), rng.uniform(0.18, 0.27)
            if rng.random() < 0.1:
                x += 0.07
                continue
            tip = rng.choice((0, 0, 0, 0, 7))
            stacks.setdefault(rng.choice(colours), []).append(
                moved(
                    slab((thick, 0.17, tall), (0, 0, tall / 2), corner=0.006, steps=2),
                    (x + thick / 2, -0.02 + rng.uniform(-0.015, 0.015), z + 0.018),
                    (0, tip, 0),
                )
            )
            x += thick + 0.004 + (0.03 if tip else 0)
    parts = {"frame": _p(join(*frame), colour, "wood")}
    parts |= {f"books {c}": _p(join(*s), c, "cloth") for c, s in stacks.items()}
    return Thing(parts, (w, 0.28, h))


def frame(colour: str = "#f4ead2", picture: int = 0, w: float = 0.4, h: float = 0.5) -> Thing:
    """A framed print, to hang on a wall: its middle is at the origin."""
    border = [slab((w, 0.03, 0.03), (0, 0, s * (h / 2 - 0.015)), corner=0.006) for s in (-1, 1)] + [
        slab((0.03, 0.03, h), (s * (w / 2 - 0.015), 0, 0), corner=0.006) for s in (-1, 1)
    ]
    parts = {
        "border": _p(join(*border), "#3a2a22", "wood"),
        "mount": _p(slab((w - 0.03, 0.01, h - 0.03), (0, 0.004, 0), corner=0.002), colour),
    }
    y = -0.004
    if picture == 0:
        hills = [
            flat(
                [
                    (-0.15, -0.14),
                    (0.15, -0.14),
                    (0.15, -0.05),
                    (0.05, 0.05),
                    (-0.03, -0.02),
                    (-0.09, 0.03),
                    (-0.15, -0.04),
                ],
                0.006,
            )
        ]
        parts["hills"] = _p(moved(join(*hills), (0, y, 0)), "#2f8f94", smooth=False)
        parts["sun"] = _p(ball((0.045, 0.004, 0.045), (0.05, y, 0.11)), "#d9483b")
    else:
        parts["dot"] = _p(
            ball((w * 0.26, 0.004, w * 0.26), (0, y, 0.02)), ("#d9483b", "#e8a92c", "#33507a")[picture % 3]
        )
    return Thing(parts, (w, 0.03, h))


def clock(hours: float = 7.5) -> Thing:
    face = moved(turned([(0, 0), (0.15, 0), (0.15, 0.02), (0, 0.02)]), (0, 0.0, 0), (90, 0, 0))
    ticks = [
        moved(slab((0.008, 0.006, 0.022), (0, 0, 0.12), corner=0.002), (0, -0.023, 0), (0, i * 30, 0))
        for i in range(12)
    ]
    parts = {
        "rim": _p(moved(hoop(0.155, 0.016), (0, -0.01, 0), (90, 0, 0)), "#2a2f3a", "plastic"),
        "face": _p(face, "#f7f1e3"),
        "ticks": _p(join(*ticks), "#2a2f3a"),
    }
    for name, long, thick, turn in (("hour", 0.07, 0.014, hours * 30), ("minute", 0.11, 0.009, hours * 360)):
        parts[name] = Part(
            slab((thick, 0.006, long), (0, -0.03, long / 2 - 0.01), corner=0.002),
            paint.paint("#2a2f3a"),
            at=Matrix.Rotation(math.radians(turn), 4, "Y"),
        )
    return Thing(parts, (0.33, 0.04, 0.33))


def rug(colour: str = "#d9604a", edge: str = "#f4e3c0", r: float = 1.0, squash: float = 0.62) -> Thing:
    disc = [turned([(0, 0), (r, 0), (r + 0.012, 0.008), (r, 0.018), (0, 0.018)], around=64)]
    disc = [(d[0] * np.array([1, squash, 1]), d[1]) for d in disc]
    rings = [
        moved(hoop(r * k, 0.02, around=64), (0, 0, 0.012), (0, 0, 0), (1, squash, 0.6)) for k in (0.9, 0.55)
    ]
    return Thing(
        {"rug": _p(disc[0], colour, "rug"), "rings": _p(join(*rings), edge, "rug")},
        (2 * r, 2 * r * squash, 0.02),
    )


# -- out of doors -----------------------------------------------------------------


def bench(colour: str = "#b9794a", w: float = 1.3) -> Thing:
    slats = [slab((w, 0.085, 0.03), (0, -0.13 + i * 0.1, 0.29), corner=0.01) for i in range(4)]
    slats += [slab((w, 0.026, 0.085), (0, 0.2 + i * 0.018, 0.42 + i * 0.105), corner=0.01) for i in range(3)]
    legs = [
        tube(
            smooth_path(
                [
                    (s * (w / 2 - 0.12), -0.16, 0),
                    (s * (w / 2 - 0.12), -0.13, 0.27),
                    (s * (w / 2 - 0.12), 0.18, 0.27),
                    (s * (w / 2 - 0.12), 0.24, 0.66),
                ],
                6,
            ),
            0.018,
            around=12,
        )
        for s in (-1, 1)
    ]
    legs += [
        tube([(s * (w / 2 - 0.12), 0.18, 0.27), (s * (w / 2 - 0.12), 0.22, 0)], 0.018, around=12)
        for s in (-1, 1)
    ]
    return Thing(
        {"slats": _p(join(*slats), colour, "wood"), "legs": _p(join(*legs), "#2d3a44", "metal")},
        (w, 0.45, 0.68),
    )


def bus_stop(colour: str = "#d9483b") -> Thing:
    pole = turned([(0, 0), (0.028, 0), (0.028, 1.95), (0, 1.96)])
    sign = slab((0.5, 0.05, 0.3), (0.16, 0, 1.8), corner=0.02)
    white = slab((0.32, 0.054, 0.17), (0.16, 0, 1.83), corner=0.02)
    bus = [slab((0.24, 0.06, 0.1), (0.16, 0, 1.84), corner=0.02)]
    glass = [
        slab((0.045, 0.064, 0.04), (0.08 + i * 0.053, 0, 1.853), corner=0.006, steps=2) for i in range(4)
    ]
    wheels = [
        moved(
            turned([(0, -0.032), (0.021, -0.032), (0.021, 0.032), (0, 0.032)], around=20),
            (x, 0, 1.785),
            (90, 0, 0),
        )
        for x in (0.09, 0.23)
    ]
    times = slab((0.24, 0.03, 0.34), (0, -0.03, 1.1), corner=0.01)
    return Thing(
        {
            "pole": _p(pole, "#3b4754", "metal"),
            "sign": _p(sign, colour, "plastic"),
            "white": _p(white, "#fbf7ee", "plastic"),
            "bus": _p(join(*bus, *wheels), "#22303f", "plastic"),
            "glass": _p(join(*glass), "#bfe3ea", "gloss"),
            "times": _p(times, "#fbf7ee", "plastic"),
        },
        (0.5, 0.06, 1.95),
    )


def bin_(colour: str = "#3f8f7a") -> Thing:
    return Thing(
        {
            "bin": _p(
                turned(
                    [
                        (0, 0),
                        (0.14, 0),
                        (0.17, 0.42),
                        (0.185, 0.43),
                        (0.185, 0.46),
                        (0.15, 0.46),
                        (0.14, 0.4),
                        (0, 0.38),
                    ]
                ),
                colour,
                "plastic",
            ),
            "lid": _p(
                turned([(0, 0.6), (0.08, 0.585), (0.185, 0.5), (0.185, 0.47), (0.12, 0.47)]),
                mix(colour, "#000000", 0.25),
                "plastic",
            ),
        },
        (0.37, 0.37, 0.6),
    )


def tree(leaf: str = "#5a9e57", tall: float = 2.2, seed: int = 1) -> Thing:
    rng = random.Random(seed)
    crown = [
        ball(
            rng.uniform(0.3, 0.46) * tall / 2.2,
            (rng.uniform(-0.32, 0.32), rng.uniform(-0.25, 0.25), tall * rng.uniform(0.66, 0.92)),
            rows=14,
            around=20,
        )
        for _ in range(9)
    ]
    return Thing(
        {
            "trunk": _p(
                tube([(0, 0, 0), (0.02, 0, tall * 0.35), (0, 0, tall * 0.7)], [0.085, 0.06, 0.05]),
                "#7a5236",
                "wood",
            ),
            "crown": _p(join(*crown), leaf, "grass"),
        },
        (1.2, 1.0, tall),
    )


def house(
    wall: str = "#f0d9b5", roof: str = "#c9503c", w: float = 1.7, h: float = 1.5, door: str = "#2f8f94"
) -> Thing:
    d = 1.2
    body = slab((w, d, h), (0, 0, h / 2), corner=0.02)
    tiles = flat([(-w / 2 - 0.12, h - 0.03), (w / 2 + 0.12, h - 0.03), (0, h + 0.75)], d + 0.2)
    chimney = slab((0.18, 0.18, 0.5), (w * 0.27, 0, h + 0.5), corner=0.015)
    panes, rims = [], []
    for x in (-w * 0.27, w * 0.27):
        for z in ((h * 0.7),) if x < 0 else (h * 0.7, h * 0.3):
            rims.append(slab((0.4, 0.05, 0.4), (x, -d / 2 - 0.005, z), corner=0.012))
            panes += [
                slab(
                    (0.155, 0.06, 0.155),
                    (x + a * 0.087, -d / 2 - 0.008, z + b * 0.087),
                    corner=0.008,
                    steps=2,
                )
                for a in (-1, 1)
                for b in (-1, 1)
            ]
    return Thing(
        {
            "body": _p(body, wall, "wall"),
            "roof": _p(tiles, roof, "ground", smooth=False),
            "chimney": _p(chimney, mix(roof, "#000000", 0.2), "ground"),
            "rims": _p(join(*rims), "#fbf7ee"),
            "panes": _p(join(*panes), "#7fb6c9", "gloss"),
            "door": _p(
                slab((0.36, 0.06, 0.7), (-w * 0.27, -d / 2 - 0.005, 0.35), corner=0.02), door, "plastic"
            ),
            "knob": _p(ball(0.02, (-w * 0.27 + 0.12, -d / 2 - 0.045, 0.35)), "#f0c662", "metal"),
        },
        (w, d, h + 0.75),
    )


def cloud(seed: int = 1) -> Thing:
    rng = random.Random(seed)
    puffs = [
        ball(
            (r := rng.uniform(0.28, 0.5), r * 0.7, r * 0.72),
            (-0.75 + i * 0.3, rng.uniform(-0.1, 0.1), rng.uniform(0, 0.16) + 0.2 * math.sin(i / 5 * math.pi)),
            rows=12,
            around=20,
        )
        for i in range(6)
    ]
    return Thing({"cloud": _p(join(*puffs), "#ffffff", "plain")}, (2.2, 0.8, 0.8))


def lamp_post(colour: str = "#2d3a44", on: bool = False) -> Thing:
    return Thing(
        {
            "post": _p(
                turned(
                    [(0, 0), (0.09, 0), (0.09, 0.08), (0.035, 0.14), (0.028, 2.1), (0.09, 2.14), (0, 2.15)]
                ),
                colour,
                "metal",
            ),
            "lamp": Part(ball((0.1, 0.1, 0.13), (0, 0, 2.25)), paint.light("#ffdf9e", 6 if on else 0.6)),
        },
        (0.2, 0.2, 2.4),
    )


MAKERS: dict[str, Callable[..., Thing]] = {
    "laptop": laptop, "phone": phone, "coin": coin, "mug": mug, "purse": purse, "book": book, "paper": paper, "box": box, "plant": plant,
    "desk-lamp": desk_lamp, "floor-lamp": floor_lamp, "sofa": sofa, "desk": desk, "table": table, "chair": chair, "bookcase": bookcase,
    "clock": clock, "rug": rug, "bench": bench, "bus-stop": bus_stop, "bin": bin_, "tree": tree, "house": house, "cloud": cloud, "lamp-post": lamp_post,
}  # fmt: skip
