"""Things on wheels: a deep body made from the drawing, and real wheels that turn as it goes."""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np
from mathutils import Matrix

from . import drawing, paint
from .paint import mix
from .shapes import Shape, ball, hoop, join, moved, pillow, slab, tube, turned
from .stage import Stage
from .things import Part, Thing

# As deep as a car is, next to its length. Anything else on wheels is as thin as its drawing.
DEEP: dict[str, float] = {
    **dict.fromkeys(("car", "taxi", "convertible"), 0.44),
    **dict.fromkeys(("van", "ambulance", "lorry", "fire-engine", "tractor", "digger"), 0.46),
    **dict.fromkeys(("bus", "train", "caravan"), 0.36),
    "boat": 0.42,
    "trolley": 0.6,
    "wheelbarrow": 0.5,
    "bath": 0.42,
}
LOW = {"car", "taxi", "convertible"}  # the roof is narrower than the doors


@dataclass
class Wheel:
    x: float
    z: float
    radius: float
    parts: dict[str, Part] = field(default_factory=dict)


@dataclass
class Rolling(Thing):
    wheels: list[Wheel] = field(default_factory=list)

    def roll(self, stage: Stage, key: str, at: Matrix, gone: float) -> None:
        """Draw it after it has gone this many metres (forwards is to its own right)."""
        self.draw(stage, key, at)
        for n, w in enumerate(self.wheels):
            turn = Matrix.Translation((w.x, 0, w.z)) @ Matrix.Rotation(gone / w.radius, 4, "Y")
            Thing(w.parts).draw(stage, f"{key} wheel {n}", at @ turn)


def _upright(shape: Shape, y: float = 0.0) -> Shape:
    """Turned on a lathe, then stood up to face the camera."""
    return moved(shape, (0, y, 0), (90, 0, 0))


def _tyre(r: float, wide: float, hub: str, sides: list[float]) -> dict[str, Part]:
    tyres, hubs, slots = [], [], []
    edge = min(r * 0.16, wide * 0.4)
    for y in sides:
        profile = [
            (0, -wide / 2),
            (r - edge, -wide / 2),
            (r - edge * 0.3, -wide / 2 + edge * 0.3),
            (r, -wide / 2 + edge),
            (r, wide / 2 - edge),
            (r - edge * 0.3, wide / 2 - edge * 0.3),
            (r - edge, wide / 2),
            (0, wide / 2),
        ]
        tyres.append(_upright(turned(profile), y))
        front = y - wide / 2
        hubs.append(_upright(turned([(0, 0), (r * 0.6, 0), (r * 0.56, r * 0.06), (0, r * 0.1)]), front))
        for a in range(5):
            slot = ball((r * 0.075, r * 0.05, r * 0.15), (0, front - r * 0.08, r * 0.36), rows=8, around=10)
            slots.append(moved(slot, turn=(0, a * 72, 0)))
    return {
        "tyre": Part(join(*tyres), paint.paint("#26252d", "plain")),
        "hub": Part(join(*hubs), paint.paint(hub, "plastic")),
        "slots": Part(join(*slots), paint.paint(mix(hub, "#1a1a26", 0.6), "plain")),
    }


def _spoked(r: float) -> dict[str, Part]:
    spokes = []
    for a in range(8):
        way = math.radians(a * 45)
        x, z = math.cos(way) * r * 0.92, math.sin(way) * r * 0.92
        spokes.append(tube([(0, 0, 0), (x, 0, z)], r * 0.018, around=6))
    return {
        "tyre": Part(_upright(hoop(r * 0.92, r * 0.08)), paint.paint("#26252d", "plain")),
        "spokes": Part(join(*spokes, ball(r * 0.09, rows=8, around=12)), paint.paint("#b9c0cc", "plastic")),
    }


def _shaped(shape: Shape, wide: float, belt: float, high: float, low: bool) -> Shape:
    """Off the boxiness: narrower towards both ends and, on a car, towards the roof."""
    v = shape[0].copy()
    ends = 1 - 0.16 * np.clip(np.abs(v[:, 0]) / (wide / 2), 0, 1.05) ** 5
    up = np.clip((v[:, 2] - belt) / max(high - belt, 1e-6), 0, 1)
    v[:, 1] *= ends * (1 - (0.26 if low else 0.06) * up)
    return v, shape[1]


def _seats(deep: float, unit: float) -> dict[str, Part]:
    """What is seen of the inside of an open car: dark round whoever sits there, and the back of the seat."""
    inside = slab((168, deep * 0.66, 12), (6, 0, 177), corner=5)
    back = moved(pillow((34, deep * 0.6, 92), power=5), (-88, 0, 208), (0, -10, 0))
    return {
        "inside": Part((inside[0] * unit, inside[1]), paint.paint("#3a2f33", "cloth")),
        "seat back": Part((back[0] * unit, back[1]), paint.paint("#5b4a44", "cloth")),
    }


def rolling(name: str, art: str, unit: float) -> Rolling | None:
    """The thing in this drawing with a real body and real wheels, or nothing if it needs neither."""
    found = drawing.wheels(art)
    share = DEEP.get(name)
    if not found and share is None:
        return None
    marks = drawing.read(art, wheels=False)
    every = [r.points for m in marks for r in m.rings]
    if not every:
        return None
    p = np.concatenate(every)
    wide, high = float(np.ptp(p[:, 0])), float(-p[:, 1].min())
    deep = share * wide if share else None
    # A boat's hull is broad, not its sails.
    tops = [
        float(-np.concatenate([r.points for r in m.rings])[:, 1].min()) if m.rings else high for m in marks
    ]
    line = 0.4 * high if deep and not found else math.inf
    sails = [m for m, top in zip(marks, tops, strict=True) if top > line]
    hull = [m for m, top in zip(marks, tops, strict=True) if top <= line]
    body = drawing.solid(hull, unit, deep=deep)
    if body is None:
        return None
    made = body.thing()
    if deep:
        belt = 0.6 * high * unit if name in LOW else 0.3 * high * unit
        made.parts = {
            k: replace(part, shape=_shaped(part.shape, wide * unit, belt, high * unit, name in LOW))
            for k, part in made.parts.items()
        }
    if sails and (above := drawing.solid(sails, unit)):
        back = Matrix.Translation((0, 0.3 * (deep or 0) * unit, 0))
        made.parts |= {f"sail {k}": replace(part, at=back) for k, part in above.parts.items()}
    if name == "convertible" and deep:
        made.parts |= _seats(deep, unit)
    wheels = []
    for x, y, r, hub in found:
        if hub == "thin":
            parts = _spoked(r * unit)
        else:
            broad = min(r * 0.62, deep * 0.24) if deep else r * 0.5
            side = (deep / 2 * 0.95 - broad / 2 + r * 0.06) if deep else 0.0
            parts = _tyre(r * unit, broad * unit, hub, [-side * unit, side * unit] if deep else [0.0])
        wheels.append(Wheel(x * unit, -y * unit, r * unit, parts))
    return Rolling(made.parts, made.size, wheels)
