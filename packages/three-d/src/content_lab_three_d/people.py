"""A person: a big-headed toy figure whose every part is shaped from a pose, frame by frame.

`Look` says who they are and never changes in a reel. `Pose` says what the body and face do now.
Lengths are metres for a grown-up about 1.55 tall. In a pose, x is the viewer's right when the
person faces the camera, f is forward and z is up, all from the spot they stand on.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
from mathutils import Matrix, Vector

from . import paint, wardrobe
from .shapes import Shape, ball, bend, join, loft, moved, patch, smooth_path, tube
from .stage import Stage

HEAD = (0.29, 0.265, 0.3)
EYE = 0.078
EYES = ((-0.112, -0.196, 0.03), (0.112, -0.196, 0.03))


@dataclass(frozen=True)
class Look:
    skin: str = "#c98d63"
    hair: str = "curly"
    hair_colour: str = "#2a1714"
    outfit: str = "sweater"
    top: str = "#e8a92c"
    bottom: str = "#2b7f86"
    shoes: str = "#23304a"
    accent: str = "#f4ead2"
    eye_colour: str = "#5a3418"
    beard: str = "none"
    accessory: str = "none"
    size: float = 1.0
    build: float = 1.0
    lashes: bool = False
    seed: int = 1


@dataclass(frozen=True)
class Pin:
    """A hand held at a spot in the world, fully (weight 1) or on its way there."""

    wrist: tuple[float, float, float]
    palm: tuple[float, float, float]
    fingers: tuple[float, float, float]
    grip: float = 0.4
    weight: float = 1.0


def grab(spot: Any, palm: Any, fingers: Any, grip: float = 0.4, weight: float = 1.0) -> Pin:
    """The pin that puts the middle of the palm on `spot`."""
    p, q, w = Vector(palm).normalized(), Vector(fingers).normalized(), Vector(spot)
    return Pin(tuple(w - q * 0.055 - p * 0.028), tuple(p), tuple(q), grip, weight)


@dataclass(frozen=True)
class Pose:
    # Whole body
    lift: float = 0.0  # hips up or down from standing
    slide: float = 0.0  # hips forward or back
    sway: float = 0.0  # hips to the side
    lean: float = 0.0  # degrees forward
    side: float = 0.0  # degrees to the viewer's right
    twist: float = 0.0  # degrees, chest towards the viewer's right
    # Off their feet, degrees over the way they face, or below 0 on to their back. Set by scene.py.
    down: float = 0.0
    # Head, degrees
    nod: float = 0.0  # down
    turn: float = 0.0  # towards the viewer's right
    tilt: float = 0.0
    # Hands and feet: (x, f, z). `left` is the hand on the viewer's left.
    left: tuple[float, float, float] = (-0.27, 0.06, 0.5)
    right: tuple[float, float, float] = (0.27, 0.06, 0.5)
    left_grip: float = 0.35
    right_grip: float = 0.35
    left_palm: tuple[float, float, float] = (0.7, 0.2, 0.0)
    right_palm: tuple[float, float, float] = (-0.7, 0.2, 0.0)
    left_elbow: tuple[float, float, float] = (-1.0, -0.6, -0.5)
    right_elbow: tuple[float, float, float] = (1.0, -0.6, -0.5)
    left_foot: tuple[float, float, float] = (-0.1, 0.0, 0.0)
    right_foot: tuple[float, float, float] = (0.1, 0.0, 0.0)
    left_toe: float = 0.0  # degrees, heel up
    right_toe: float = 0.0
    # Face
    brow: float = 0.0  # up
    worry: float = 0.0  # inner ends up (sad) or, below 0, down (angry)
    lid: float = 0.12  # 0 wide open, 1 shut
    low_lid: float = 0.0  # cheeks pushing the lower lid up
    look_x: float = 0.0
    look_z: float = 0.0
    smile: float = 0.15
    open: float = 0.0
    wide: float = 0.5
    # Hands put on something in the scene
    hold: dict[str, Pin] = field(default_factory=dict, compare=False)


def _head_size(z: np.ndarray | float) -> Any:
    """Cheeks a little fuller than the crown, and a soft chin."""
    k = np.clip(np.asarray(z, float) / HEAD[2], -1, 1)
    return 1.0 + 0.075 * np.exp(-((k + 0.35) ** 2) / 0.12) - 0.05 * np.clip(k, 0, 1) ** 2


def face_at(x: float, z: float, out: float = 0.0) -> tuple[float, float, float]:
    """The spot on the front of the head at this x and z."""
    g = float(_head_size(z))
    inside = 1 - (x / (HEAD[0] * g)) ** 2 - (z / HEAD[2]) ** 2
    return (x, -HEAD[1] * g * math.sqrt(max(inside, 0.0)) - out, z)


def _skull() -> Shape:
    v, f = ball(1.0, rows=30, around=48)
    v = v * np.array(HEAD)
    grow = _head_size(v[:, 2])
    v[:, 0] *= grow
    v[:, 1] *= grow
    return v, f


def _cap(
    thick: Callable[[np.ndarray, np.ndarray, np.ndarray], np.ndarray], *, rows: int = 60, around: int = 96
) -> Shape:
    """Something worn on the skull: `thick(turn, up, front)` is how far it stands off, below 0 where there is none."""
    v, f = ball(1.0, rows=rows, around=around)
    unit = v / np.linalg.norm(v, axis=1, keepdims=True)
    turn = np.degrees(np.arctan2(unit[:, 0], -unit[:, 1]))
    up = np.degrees(np.arcsin(unit[:, 2]))
    skull = v * np.array(HEAD)
    grow = _head_size(skull[:, 2])
    skull[:, 0] *= grow
    skull[:, 1] *= grow
    t = np.clip(thick(turn, up, -unit[:, 1]), -0.03, 0.4)
    return skull + unit * t[:, None], f


def _spot(radius: float, wide: float) -> Shape:
    """A round patch on the front of an eyeball."""
    return patch(
        lambda a, b: (
            radius * math.sin(b) * math.cos(a),
            -radius * math.cos(b),
            radius * math.sin(b) * math.sin(a),
        ),
        (0.0, 2 * math.pi),
        (0.0, wide),
        nu=22,
        nv=6,
    )


def _edge(up: np.ndarray, line: np.ndarray, soft: float = 7.0) -> np.ndarray:
    """1 well above the hairline, falling below 0 under it."""
    return np.clip((up - line) / soft, -1, 1)


def _hairline(turn: np.ndarray, front: float, side: float, back: float) -> np.ndarray:
    a = np.abs(turn) / 180
    return np.where(
        a < 0.42,
        front + (side - front) * np.clip((a - 0.16) / 0.26, 0, 1) ** 1.5,
        side + (back - side) * np.clip((a - 0.42) / 0.3, 0, 1),
    )


def _curls(
    rng: random.Random, front: float, size: float, puff: float, count: int = 210, low: float = -35
) -> Shape:
    parts = []
    golden = math.pi * (3 - math.sqrt(5))
    for i in range(count):
        z = 1 - 2 * (i + 0.5) / count
        up = math.degrees(math.asin(z))
        a = (i * golden + rng.uniform(-0.12, 0.12)) % (2 * math.pi)
        turn = math.degrees(math.atan2(math.sin(a), math.cos(a)))
        if up < float(_hairline(np.array([turn]), front, 2, low)[0]):
            continue
        r = math.cos(math.radians(up))
        base = np.array([math.sin(a) * r * HEAD[0], -math.cos(a) * r * HEAD[1], z * HEAD[2]])
        s = size * rng.uniform(0.78, 1.2)
        parts.append(ball((s, s, s * 0.95), base * (1 + puff * rng.uniform(0.55, 1.1)), rows=9, around=12))
    return join(*parts)


def _strands(
    turn: np.ndarray, up: np.ndarray, deep: float, count: float = 15, lean: float = 0.5
) -> np.ndarray:
    wave = np.sin(np.radians(turn) * count + np.radians(up) * count * lean)
    return deep * (np.abs(wave) ** 0.6 - 0.5)


def hair(look: Look) -> list[Shape]:
    rng = random.Random(look.seed)
    kind = look.hair
    base = 0.05

    def swept(
        front: float, side: float, back: float, thick: float = base, top: float = 0.0, strands: float = 0.008
    ) -> Shape:
        def how(turn: np.ndarray, up: np.ndarray, ahead: np.ndarray) -> np.ndarray:
            line = _hairline(turn, front, side, back) + 4 * np.sin(np.radians(turn) * 5 + 1)
            body = thick + top * np.clip(up / 90, 0, 1) + _strands(turn, up, strands)
            return body * _edge(up, line)

        return _cap(how)

    if kind in ("bald", "none"):
        return []
    if kind == "buzz":
        return [swept(34, 5, -28, 0.012, strands=0.0)]
    if kind in ("curly", "messy", "afro", "locs", "wavy") and kind != "wavy":
        size, puff = {
            "curly": (0.068, 0.2),
            "messy": (0.055, 0.14),
            "afro": (0.09, 0.42),
            "locs": (0.06, 0.16),
        }[kind]
        parts = [swept(45, 6, -34, 0.03), _curls(rng, 47, size, puff)]
        if kind == "locs":
            for i in range(16):
                a = math.radians(70 + i * 220 / 15)
                x, y = math.sin(a) * 0.27, -math.cos(a) * 0.25
                parts.append(
                    tube(
                        smooth_path(
                            [(x, y, 0.12), (x * 1.18, y * 1.18, -0.1), (x * 1.12, y * 1.15, -0.34)], 5
                        ),
                        0.028,
                        around=9,
                    )
                )
        return parts
    if kind in ("cap", "beanie"):
        return []
    long = kind in ("long", "wavy", "bob", "braids", "ponytail", "bun", "hijab")
    if not long:
        lift = {"quiff": 0.09, "mohawk": 0.02, "side-part": 0.05, "pixie": 0.03}.get(kind, 0.035)
        parts = [swept(30 if kind != "pixie" else 24, 2, -30, 0.042, lift)]
        if kind in ("quiff", "short", "side-part"):
            tall = 0.1 if kind == "quiff" else 0.03
            for i in range(6):
                k = i / 5
                x = -0.19 + 0.33 * k
                z = 0.2 - abs(x) * 0.25
                sweep = 0.0 if kind == "quiff" else 0.1
                back = (x * 0.75 - 0.02, 0.0, 0.315)
                crest = (x + sweep * 0.3, face_at(x, z)[1] - 0.005, z + 0.065 + tall * 0.7)
                tip = (
                    x + sweep,
                    face_at(min(x + sweep, 0.25), z - 0.02)[1] - 0.016,
                    z + 0.0 + tall * rng.uniform(0.7, 1.0) - 0.03 * k,
                )
                path = smooth_path([back, crest, tip], 7)
                parts.append(
                    tube(
                        path,
                        np.interp(
                            np.linspace(0, 1, len(path)), [0, 0.45, 0.8, 1], [0.05, 0.062, 0.045, 0.012]
                        ),
                        around=14,
                    )
                )
        if kind == "mohawk":
            parts = [swept(34, 5, -28, 0.01, strands=0.0)]
            for i in range(9):
                a = math.radians(-48 + i * 22)
                y, z = math.sin(a) * HEAD[1], math.cos(a) * HEAD[2]
                parts.append(
                    tube(
                        [(0, y * 0.9, z * 0.9), (0, y * 1.25, z * 1.25), (0, y * 1.5 + 0.02, z * 1.55)],
                        [0.055, 0.045, 0.008],
                        around=10,
                    )
                )
        return parts
    tied = kind in ("ponytail", "bun")
    fringe = 30 if tied else 26
    parts = [swept(fringe, -4 if tied else -12, -38, 0.045, 0.02)]
    if kind == "bun":
        parts.append(moved(ball((0.115, 0.11, 0.1), rows=16, around=24), (0, 0.1, 0.36)))
    elif kind == "ponytail":
        path = smooth_path(
            [(0, 0.24, 0.17), (0, 0.38, 0.17), (0, 0.44, 0.0), (0, 0.4, -0.2), (0, 0.37, -0.33)], 6
        )
        parts.append(
            tube(
                path,
                np.interp(np.linspace(0, 1, len(path)), [0, 0.25, 0.7, 1], [0.045, 0.085, 0.07, 0.015]),
                around=14,
            )
        )
    elif kind == "braids":
        for s in (-1, 1):
            for i in range(9):
                parts.append(
                    ball(
                        (0.05 - i * 0.0025,) * 3,
                        (s * (0.275 + 0.012 * math.sin(i)), -0.04 - i * 0.008, -0.08 - i * 0.055),
                        rows=9,
                        around=12,
                    )
                )
    else:
        length = {"bob": -0.2, "long": -0.46, "wavy": -0.4}.get(kind, -0.42)
        for i in range(17):
            a = math.radians(78 + i * 204 / 16)
            x, y = math.sin(a) * HEAD[0], -math.cos(a) * HEAD[1]
            wave = 0.03 if kind == "wavy" else 0.0
            points = [(x * 0.98, y, 0.1), (x * 1.13, y * 1.13, -0.08)]
            for k in range(1, 4):
                z = -0.08 + (length + 0.08) * k / 3
                points.append(
                    (x * (1.12 + wave * math.sin(k * 3 + i)), y * (1.14 + wave * math.cos(k * 3 + i)), z)
                )
            parts.append(
                tube(
                    smooth_path(points, 5), [0.062] * 15 + [0.055, 0.05, 0.045, 0.035, 0.028, 0.02], around=10
                )
            )
    return parts


COVERS = {"party-hat", "wizard-hat", "witch-hat", "santa-hat", "top-hat", "cowboy-hat", "graduation-cap", "hard-hat", "helmet", "detective-hat", "sun-hat", "pirate-hat", "chef-hat"}  # fmt: skip


def _hat(look: Look) -> list[tuple[str, Shape, str, str]]:
    kind = look.hair if look.hair in ("cap", "beanie") else look.accessory
    out: list[tuple[str, Shape, str, str]] = []
    if kind == "beanie":
        shell = _cap(
            lambda t, u, a: (0.055 + 0.03 * np.clip(u / 90, 0, 1)) * _edge(u, np.full_like(u, 19), 3)
        )
        ribs = _cap(
            lambda t, u, a: (
                (0.076 + 0.005 * np.sin(np.radians(t) * 44)) * np.clip((9 - np.abs(u - 25)) / 3, -1, 1)
            )
        )
        out += [
            ("hat", shell, look.accent, "knit"),
            ("hat rim", ribs, paint.mix(look.accent, "#000000", 0.12), "cloth"),
        ]
    elif kind == "cap":
        shell = _cap(lambda t, u, a: 0.045 * _edge(u, np.full_like(u, 22), 3))
        peak = patch(
            lambda u, v: (
                u * 0.2,
                -0.24 - v * 0.2 * math.sqrt(max(0, 1 - (u * 0.85) ** 2)),
                0.135 - 0.05 * v - 0.04 * u * u,
            ),
            (-1, 1),
            (0, 1),
            nu=18,
        )
        under = moved(peak, (0, 0, -0.012))
        out += [
            ("hat", shell, look.accent, "cloth"),
            ("hat peak", join(peak, under), paint.mix(look.accent, "#000000", 0.15), "cloth"),
        ]
    elif kind == "chef-hat":
        band = _cap(lambda t, u, a: 0.05 * np.clip((13 - np.abs(u - 38)) / 3, -1, 1))
        puffs = [
            ball((0.13, 0.13, 0.11), (0.13 * math.cos(i), 0.13 * math.sin(i), 0.43), rows=12, around=18)
            for i in np.arange(6) * math.pi / 3
        ]
        out += [("hat", join(band, *puffs, ball((0.17, 0.17, 0.16), (0, 0, 0.42))), "#f7f4ee", "cloth")]
    elif kind in wardrobe.HATS:
        # Made for a bare head: wider over hair.
        room = 1.0 if look.hair in ("bald", "buzz", "none") or kind in ("earrings", "helmet") else 1.13
        out += [
            (part, moved(shape, size=(room, room, 1)), colour, how)
            for part, shape, colour, how in wardrobe.HATS[kind](look.accent)
        ]
    return out


class Person:
    def __init__(self, name: str, look: Look):
        self.name, self.look = name, replace(look, **wardrobe.spare(look.outfit))
        self.neck = Vector((0, 0, 1))
        self.hands: dict[str, Matrix] = {}
        self.head_at = Matrix.Identity(4)
        self.root = Matrix.Identity(4)

    # -- drawing -----------------------------------------------------------

    def draw(self, stage: Stage, pose: Pose, spot: Matrix) -> None:
        """Show the person in this pose. `spot` is where they stand and which way they face."""
        look, n = self.look, self.name
        root = spot @ Matrix.Scale(look.size, 4)
        put: Callable[..., Any] = lambda part, shape, mat, at=root, **k: stage.put(
            f"{n}.{part}", shape, mat, at, **k
        )
        local = root.inverted()
        self.root = root

        hips = Vector((pose.sway, -pose.slide, 0.53 + pose.lift))
        chest = (
            Matrix.Translation(hips)
            @ Matrix.Rotation(math.radians(pose.twist), 4, "Z")
            @ Matrix.Rotation(math.radians(pose.side), 4, "Y")
            @ Matrix.Rotation(math.radians(pose.lean), 4, "X")
        )
        neck = chest @ Vector((0, 0, 0.42))
        self.neck = root @ neck
        self._torso(put, pose, hips, chest, neck)
        self._head(stage, put, pose, chest, neck, root)
        for side, s in (("left", -1), ("right", 1)):
            self._leg(put, pose, side, s, hips)
            self._arm(put, pose, side, s, chest, root, local)

    def _torso(self, put: Any, pose: Pose, hips: Vector, chest: Matrix, neck: Vector) -> None:
        look = self.look
        fat = look.build
        outfit = look.outfit
        up = chest.to_3x3() @ Vector((0, 0, 1))
        belly = hips + Vector((0, 0, 1)) * 0.17
        skirt = outfit in ("dress", "skirt", "gown", "robe", "coat", "lab-coat")
        # (height 0..1, half width, half depth)
        shape = [
            (-0.09, 0.03, 0.03),
            (-0.075, 0.12, 0.1),
            (-0.03, 0.165, 0.14),
            (0.1, 0.182, 0.152),
            (0.35, 0.18, 0.15),
            (0.6, 0.172, 0.138),
            (0.8, 0.155, 0.118),
            (0.92, 0.115, 0.09),
            (1.0, 0.07, 0.065),
            (1.04, 0.05, 0.05),
        ]
        if outfit in ("sweater", "hoodie", "jacket", "coat", "turtleneck", "lab-coat"):
            shape = [
                (-0.02, 0.05, 0.05),
                (-0.045, 0.165, 0.138),
                (-0.03, 0.178, 0.15),
                (0.0, 0.18, 0.152),
                (0.055, 0.176, 0.149),
                (0.07, 0.195, 0.166),
                (0.3, 0.194, 0.163),
                (0.6, 0.182, 0.148),
                (0.8, 0.165, 0.125),
                (0.92, 0.125, 0.098),
                (1.0, 0.08, 0.074),
                (1.04, 0.06, 0.06),
            ]
        if skirt:
            shape[:3] = [(-0.62, 0.02, 0.02), (-0.6, 0.27, 0.24), (-0.35, 0.235, 0.205)]
            shape = [s for i, s in enumerate(shape) if i < 3 or s[0] > -0.1]

        def spine(t: float) -> Vector:
            if t < 0:
                return hips + Vector((0, 0, 1)) * 0.42 * t
            return (1 - t) ** 2 * hips + 2 * t * (1 - t) * belly + t * t * neck

        across = chest.to_3x3() @ Vector((1, 0, 0))

        def ring(t: float, w: float, d: float, around: int = 40) -> np.ndarray:
            c = spine(t)
            along = (
                (spine(min(t + 0.05, 1.0)) - spine(max(t - 0.05, 0.0))).normalized()
                if t > 0
                else up.lerp(Vector((0, 0, 1)), 0.8).normalized()
            )
            x = (across - along * across.dot(along)).normalized()
            y = along.cross(x)
            a = np.arange(around) * 2 * math.pi / around
            return (
                np.array(c)
                + np.outer(np.cos(a) * w * fat, np.array(x))
                + np.outer(np.sin(a) * d * fat, np.array(y))
            )

        cloth = "knit" if outfit in ("sweater", "turtleneck") else "cloth"
        top = paint.paint(look.top, cloth)
        put("torso", loft([ring(*s) for s in shape]), top, weave=40)
        if not skirt:
            put(
                "seat",
                loft(
                    [
                        ring(t, w, d)
                        for t, w, d in (
                            (-0.17, 0.03, 0.03),
                            (-0.15, 0.11, 0.1),
                            (-0.08, 0.168, 0.143),
                            (0.03, 0.17, 0.143),
                            (0.12, 0.15, 0.12),
                        )
                    ]
                ),
                paint.paint(look.bottom, "cloth"),
            )
        put("neck", tube([spine(0.92), neck + up * 0.07], 0.058, around=20), paint.paint(look.skin, "skin"))

        def on(u: float, v: float, out: float = 0.006) -> Vector:
            """A spot on the front: u degrees round from the middle, v up the spine."""
            v0 = float(min(max(v, 0.0), 1.0))
            w = float(np.interp(v0, [s[0] for s in shape], [s[1] for s in shape])) * fat + out
            d = float(np.interp(v0, [s[0] for s in shape], [s[2] for s in shape])) * fat + out
            c = spine(v0)
            along = (spine(min(v0 + 0.05, 1.0)) - spine(max(v0 - 0.05, 0.0))).normalized()
            x = (across - along * across.dot(along)).normalized()
            y = along.cross(x)
            a = math.radians(float(u))
            return c + x * (math.sin(a) * w) - y * (math.cos(a) * d)

        collar = [neck + up * h for h in (-0.045, -0.02, 0.0)]
        trim = paint.paint(paint.mix(look.top, "#000000", 0.14), cloth)
        rim = np.arange(25) * 2 * math.pi / 24
        fwd = up.cross(across)
        if outfit not in ("tank", "dress", "gown"):
            r = 0.078 if outfit != "turtleneck" else 0.07
            put(
                "collar",
                tube(
                    [
                        collar[1] + across * (math.cos(a) * r) + fwd * (math.sin(a) * r)
                        for a in map(float, rim)
                    ],
                    0.019 if outfit != "turtleneck" else 0.035,
                    around=10,
                    round_ends=False,
                ),
                trim,
            )
        if outfit in ("hoodie", "jacket", "coat"):
            hood = [
                neck
                + across * (math.sin(a) * 0.125)
                + fwd * (-0.02 + 0.115 * math.cos(a))
                + up * (-0.01 - 0.02 * math.cos(a))
                for a in map(float, np.linspace(-2.6, 2.6, 24))
            ]
            if outfit == "hoodie":
                put(
                    "hood",
                    tube(hood, [0.03 + 0.032 * math.sin(math.pi * i / 23) for i in range(24)], around=14),
                    top,
                )
                put(
                    "pocket",
                    loft(
                        [
                            np.array(
                                [
                                    on(
                                        u,
                                        v,
                                        0.013
                                        - 0.012 * (abs(u) / 40) ** 6
                                        - 0.012 * abs((v - 0.22) / 0.13) ** 8,
                                    )
                                    for u in np.linspace(-40 + 12 * k, 40 - 12 * k, 20)
                                ]
                            )
                            for k, v in zip(np.linspace(0, 1, 9), np.linspace(0.09, 0.35, 9), strict=True)
                        ],
                        closed=False,
                    ),
                    trim,
                )
                for s in (-1, 1):
                    put(
                        f"string{s}",
                        tube(
                            [on(s * 16, 0.9, 0.012), on(s * 15, 0.78, 0.01), on(s * 13, 0.66, 0.01)],
                            0.0075,
                            around=8,
                        ),
                        paint.paint(look.accent, "cloth"),
                    )
            else:
                put(
                    "zip",
                    tube([on(0, v, 0.004) for v in np.linspace(0.02, 0.9, 12)], 0.007, around=8),
                    paint.paint(look.accent, "metal"),
                )
        if outfit in ("shirt", "suit", "tuxedo", "overalls", "apron", "chef"):
            if outfit in ("suit", "tuxedo"):
                put(
                    "front",
                    loft(
                        [
                            np.array([on(u, v, 0.005) for u in np.linspace(-1, 1, 9) * (2 + 24 * (v - 0.35))])
                            for v in np.linspace(0.4, 0.93, 10)
                        ],
                        closed=False,
                    ),
                    paint.paint("#f7f4ee", "cloth"),
                )
                put(
                    "tie",
                    loft(
                        [
                            np.array([on(u, v, 0.013) for u in np.linspace(-1, 1, 5) * w])
                            for v, w in ((0.42, 0.5), (0.48, 5), (0.7, 4), (0.88, 2.6), (0.9, 5), (0.95, 5))
                        ],
                        closed=False,
                    ),
                    paint.paint(look.accent, "cloth"),
                )
            elif outfit in ("overalls", "apron"):
                bib = paint.paint(look.bottom if outfit == "overalls" else look.accent, "cloth")
                put(
                    "bib",
                    loft(
                        [
                            np.array([on(u, v, 0.012) for u in np.linspace(-w, w, 24)])
                            for v, w in ((0.0, 80), (0.3, 75), (0.4, 45), (0.72, 38))
                        ],
                        closed=False,
                    ),
                    bib,
                )
                for s in (-1, 1):
                    put(
                        f"strap{s}",
                        tube(
                            [on(s * 36, 0.7, 0.012), on(s * 48, 0.85, 0.012), on(s * 80, 0.95, 0.012)],
                            0.014,
                            around=8,
                        ),
                        bib,
                    )
            else:
                for i, v in enumerate((0.2, 0.4, 0.6, 0.78)):
                    put(
                        f"button{i}",
                        ball(0.011, on(0, v, 0.004), rows=8, around=12),
                        paint.paint(look.accent, "plastic"),
                    )
        if outfit in ("stripes", "sweater"):
            for i, v in enumerate((0.3, 0.46, 0.62) if outfit == "stripes" else (0.66,)):
                w = float(np.interp(v, [s[0] for s in shape], [s[1] for s in shape])) + 0.0035
                d = float(np.interp(v, [s[0] for s in shape], [s[2] for s in shape])) + 0.0035
                band = 0.035
                put(
                    f"stripe{i}",
                    loft(
                        [
                            ring(v - band, w - 0.004, d - 0.004),
                            ring(v - band * 0.8, w, d),
                            ring(v + band * 0.8, w, d),
                            ring(v + band, w - 0.004, d - 0.004),
                        ],
                        caps=False,
                    ),
                    paint.paint(look.accent, cloth),
                )

        for part, shape, colour, how in wardrobe.on_the_body(look.accessory, look.accent):
            put(part, shape, paint.paint(colour, how), self.root @ chest)
        if look.accessory == "cape" or outfit == "superhero":
            put(
                "cape",
                wardrobe.cape(math.sin(math.radians(pose.twist * 6)) + pose.sway * 12),
                paint.paint(look.accent, "cloth"),
                self.root @ chest,
            )

    def _head(self, stage: Stage, put: Any, pose: Pose, chest: Matrix, neck: Vector, root: Matrix) -> None:
        look = self.look
        upright = chest.to_3x3().to_4x4().lerp(Matrix.Identity(4), 0.55)
        head = (
            Matrix.Translation(neck + (chest.to_3x3() @ Vector((0, 0, 1))) * 0.02)
            @ upright
            @ Matrix.Rotation(math.radians(pose.turn), 4, "Z")
            @ Matrix.Rotation(math.radians(pose.tilt), 4, "Y")
            @ Matrix.Rotation(math.radians(pose.nod), 4, "X")
            @ Matrix.Translation((0, -0.035, 0.285))
        )
        at = root @ head
        self.head_at = at
        first = not stage.has(f"{self.name}.head")
        skin = paint.paint(look.skin, "skin")
        put("head", _skull() if first else None, paint.paint(look.skin, "skin", blush=0.45), at)
        if first:
            ears = [
                join(
                    moved(
                        ball((0.035, 0.05, 0.068), rows=14, around=20),
                        (s * 0.297, 0.02, -0.015),
                        (0, 0, s * -18),
                    ),
                )
                for s in (-1, 1)
            ]
            put("ears", join(*ears), skin, at)
            put(
                "nose",
                ball((0.036, 0.034, 0.03), face_at(0, -0.045, 0.012), rows=14, around=20),
                paint.paint(paint.mix(look.skin, "#d0503c", 0.18), "skin"),
                at,
            )
            under = (
                replace(look, hair="cap")
                if look.accessory in COVERS
                and look.hair in ("curly", "afro", "messy", "mohawk", "quiff", "short", "side-part", "beanie")
                else look
            )
            shapes = hair(under)
            if shapes:
                put("hair", join(*shapes), paint.paint(look.hair_colour, "hair"), at)
            for part, shape, colour, kind in _hat(look):
                put(part, shape, paint.paint(colour, kind), at)
            self._extras(put, at)
        else:
            for key in list(stage.things):
                if key.startswith(f"{self.name}.") and key.split(".", 1)[1].split(" ")[0] in (
                    "ears",
                    "nose",
                    "hair",
                    "hat",
                    "jewels",
                    "extra",
                    "lens",
                    "beard",
                ):
                    stage.put(key, None, None, at)

        gaze = Matrix.Rotation(math.radians(pose.look_x * 32), 4, "Z") @ Matrix.Rotation(
            math.radians(-pose.look_z * 26), 4, "X"
        )
        lid_mat = paint.paint(paint.mix(look.skin, "#7a3a2a", 0.1), "skin")
        for i, (x, y, z) in enumerate(EYES):
            spot = at @ Matrix.Translation((x, y, z))
            toe = Matrix.Rotation(math.radians(5 if x < 0 else -5), 4, "Z")
            put(
                f"eye{i}",
                ball(EYE, rows=28, around=36) if first else None,
                paint.eye(look.eye_colour),
                spot @ toe @ gaze,
            )
            if paint.flat():
                for part, wide, colour in (("iris", 39, look.eye_colour), ("pupil", 27, "#0b0b0d")):
                    out = EYE * (1.012 if part == "iris" else 1.024)
                    put(
                        f"{part}{i}",
                        _spot(out, math.radians(wide)) if first else None,
                        paint.paint(colour, "gloss"),
                        spot @ toe @ gaze,
                    )
            put(
                f"spark{i}",
                ball(0.011, (-0.022, -EYE * 0.93, 0.03), rows=8, around=12) if first else None,
                paint.light("#ffffff", 1.6),
                spot,
            )
            # The upper lid is half a shell that swings down over the eye.
            shell = None
            if first:
                r = EYE * 1.07
                shell = patch(
                    lambda a, b, r=r: (
                        r * math.cos(b) * math.sin(a),
                        -r * math.cos(b) * math.cos(a),
                        r * math.sin(b),
                    ),
                    (-math.pi, math.pi),
                    (0.0, math.pi / 2 - 0.02),
                    nu=40,
                    nv=14,
                )
            slant = pose.worry * 13 * (1 if x < 0 else -1)
            put(
                f"lid{i}",
                shell,
                lid_mat,
                spot
                @ Matrix.Rotation(math.radians(slant), 4, "Y")
                @ Matrix.Rotation(math.radians(-68 + 88 * pose.lid), 4, "X"),
            )
            put(
                f"low lid{i}",
                moved(shell, (0, 0, 0), (180, 0, 0)) if shell else None,
                lid_mat,
                spot @ Matrix.Rotation(math.radians(72 - 62 * pose.low_lid), 4, "X"),
            )
            if look.lashes:
                lash = None
                if first:
                    out = 1 if x > 0 else -1
                    lash = join(
                        *[
                            tube(
                                [
                                    (EYE * 1.08 * math.sin(a), -EYE * 1.08 * math.cos(a), 0.0),
                                    (EYE * 1.42 * math.sin(a), -EYE * 1.3 * math.cos(a), 0.018),
                                ],
                                [0.006, 0.0015],
                                around=6,
                            )
                            for a in (out * 0.55, out * 0.85, out * 1.15)
                        ]
                    )
                put(
                    f"lash{i}",
                    lash,
                    paint.paint("#1a1210", "plain"),
                    spot
                    @ Matrix.Rotation(math.radians(slant), 4, "Y")
                    @ Matrix.Rotation(math.radians(-68 + 88 * pose.lid), 4, "X"),
                )
        self._brows(put, pose, at)
        self._mouth(put, pose, at)

    def _brows(self, put: Any, pose: Pose, at: Matrix) -> None:
        colour = paint.paint(self.look.hair_colour if self.look.hair != "bald" else "#3a2a22", "hair")
        for i, s in enumerate((-1, 1)):
            points = []
            for k in np.linspace(0, 1, 7):  # inner end to outer end
                x = s * (0.05 + 0.125 * k)
                z = (
                    0.128
                    + pose.brow * 0.04
                    + 0.02 * math.sin(math.pi * k)
                    + pose.worry * 0.045 * (0.5 - k) * 1.4
                )
                points.append(face_at(x, z, 0.012))
            put(
                f"brow{i}",
                tube(points, [0.011, 0.017, 0.0195, 0.019, 0.017, 0.013, 0.008], around=10),
                colour,
                at,
            )

    def _mouth(self, put: Any, pose: Pose, at: Matrix) -> None:
        w = 0.045 + 0.075 * pose.wide
        base = -0.128 + 0.012 * pose.open
        n = 21
        t = np.linspace(-1, 1, n)
        corner = pose.smile * 0.042
        middle = base + corner * (t**2 - 0.45)
        gap = pose.open * 0.105 * np.sqrt(np.clip(1 - t**2, 0, 1))
        high, low = middle + gap * (0.32 - 0.12 * pose.smile), middle - gap * 0.68
        top = [face_at(float(a * w), float(b), 0.004) for a, b in zip(t, high, strict=True)]
        bottom = [face_at(float(a * w), float(b), 0.004) for a, b in zip(t, low, strict=True)]
        lip = paint.paint(paint.mix(self.look.skin, "#7d1f22", 0.55), "skin")
        thick = 0.0065 + 0.0015 * pose.open
        ends = np.clip(1.15 - np.abs(t) ** 6 * 0.75, 0.3, 1.0)
        put("lip top", tube(top, thick * ends, around=8), lip, at)
        put("lip low", tube(bottom, thick * 1.15 * ends, around=8), lip, at)

        def inside(a0: np.ndarray, a1: np.ndarray, out: float, narrow: float = 1.0) -> Shape:
            rows = []
            for k in np.linspace(0, 1, 6):
                z = a0 * (1 - k) + a1 * k
                rows.append(
                    np.array(
                        [face_at(float(x * w * narrow), float(zz), out) for x, zz in zip(t, z, strict=True)]
                    )
                )
            return loft(rows, closed=False)

        put("mouth", inside(high, low, 0.0015), paint.paint("#3a0c12", "plain"), at)
        if pose.open > 0.08:
            tall = np.minimum(0.026, gap * 0.36)
            put("teeth", inside(high, high - tall, 0.0028, 0.93), paint.paint("#fbf7ee", "gloss"), at)
            put(
                "tongue",
                inside(low + gap * 0.34 * np.sqrt(np.clip(1 - t**2, 0, 1)), low, 0.0026, 0.8),
                paint.paint("#d8505a", "gloss"),
                at,
            )

    def _extras(self, put: Any, at: Matrix) -> None:
        look = self.look
        if look.beard in ("beard", "stubble", "goatee"):
            deep = {"beard": 0.055, "stubble": 0.006, "goatee": 0.05}[look.beard]
            reach = 28 if look.beard == "goatee" else 88

            def how(turn: np.ndarray, up: np.ndarray, ahead: np.ndarray) -> np.ndarray:
                line = -33 + 26 * np.clip((np.abs(turn) - 24) / 40, 0, 1)
                side = np.clip((ahead + (0.02 if reach > 40 else -0.35)) / 0.3, -1, 1)
                return (
                    (deep + _strands(turn, up, 0.007, 18))
                    * np.minimum(np.clip((line - up) / 9, -1, 1), side)
                    * np.clip(1.25 - np.clip(-up - 45, 0, 90) / 60, 0.25, 1)
                )

            put("beard", _cap(how), paint.paint(look.hair_colour, "hair"), at)
        elif look.beard == "moustache":
            put(
                "beard",
                join(
                    *[
                        tube(
                            [
                                face_at(0, -0.085, 0.02),
                                face_at(s * 0.05, -0.088, 0.024),
                                face_at(s * 0.1, -0.115, 0.014),
                            ],
                            [0.018, 0.022, 0.006],
                            around=10,
                        )
                        for s in (-1, 1)
                    ]
                ),
                paint.paint(look.hair_colour, "hair"),
                at,
            )
        if look.accessory in ("glasses", "sunglasses"):
            rims, a = [], np.arange(33) * 2 * math.pi / 32
            for x, y, z in EYES:
                rims.append(
                    tube(
                        [
                            (
                                x + 0.092 * math.cos(b),
                                y - 0.082 + abs(x + 0.092 * math.cos(b)) * 0.12,
                                z + 0.085 * math.sin(b),
                            )
                            for b in a
                        ],
                        0.0095,
                        around=8,
                        round_ends=False,
                    )
                )
            rims.append(
                tube([(-0.022, -0.27, 0.05), (0, -0.28, 0.058), (0.022, -0.27, 0.05)], 0.0085, around=8)
            )
            rims += [
                tube(
                    [(s * 0.2, -0.25, 0.05), (s * 0.29, -0.12, 0.055), (s * 0.31, 0.03, 0.035)],
                    0.008,
                    around=8,
                )
                for s in (-1, 1)
            ]
            put("extra", join(*rims), paint.paint("#1c1c24", "plastic"), at)
            if look.accessory == "sunglasses":
                put(
                    "lens",
                    join(*[ball((0.09, 0.008, 0.083), (x, y - 0.074, z)) for x, y, z in EYES]),
                    paint.paint("#0b0b10", "gloss"),
                    at,
                )
        elif look.accessory in ("headphones", "headset"):
            band = tube(
                [(0.33 * math.sin(b), 0.02, 0.36 * math.cos(b)) for b in np.linspace(-1.6, 1.6, 24)],
                0.018,
                around=10,
            )
            put(
                "extra",
                join(band, *[ball((0.045, 0.085, 0.095), (s * 0.33, 0.02, -0.01)) for s in (-1, 1)]),
                paint.paint(look.accent, "plastic"),
                at,
            )

    def _leg(self, put: Any, pose: Pose, side: str, s: int, hips: Vector) -> None:
        look = self.look
        x, f, z = getattr(pose, f"{side}_foot")
        toe = math.radians(getattr(pose, f"{side}_toe"))
        hip = hips + Vector((s * 0.083, 0.0, -0.03))
        ankle = Vector((x, -f, z + 0.075)) + Vector((0, math.sin(toe) * 0.09, math.sin(max(toe, 0)) * 0.09))
        knee = _joint(hip, ankle, 0.23, 0.225, Vector((s * 0.12, -1, 0.05)))
        bare = look.outfit in ("shorts", "dress", "skirt", "football-kit", "gown")
        path = bend(hip, knee, ankle, 12, 0.7)
        along = np.linspace(0, 1, len(path))
        if bare:
            put(
                f"leg {side}",
                tube(path, np.interp(along, [0, 0.5, 1], [0.062, 0.052, 0.04])),
                paint.paint(look.skin, "skin"),
            )
            if look.outfit in ("shorts", "football-kit"):
                part = path[: max(4, len(path) // 2)]
                put(
                    f"short {side}",
                    tube(part, np.linspace(0.096, 0.1, len(part)), round_ends=False),
                    paint.paint(look.bottom, "cloth"),
                )
        else:
            put(
                f"leg {side}",
                tube(
                    path,
                    np.interp(along, [0, 0.25, 0.6, 0.93, 1], [0.092, 0.09, 0.074, 0.07, 0.064]),
                    around=20,
                ),
                paint.paint(look.bottom, "cloth"),
            )
        foot = (
            Matrix.Translation(ankle)
            @ Matrix.Rotation(math.radians(s * 10), 4, "Z")
            @ Matrix.Rotation(toe, 4, "X")
        )
        shoe = join(
            moved(ball((0.066, 0.115, 0.062), rows=16, around=24), (0, -0.045, -0.02)),
            moved(ball((0.058, 0.06, 0.055), rows=12, around=20), (0, 0.025, 0.0)),
        )
        v = shoe[0].copy()
        v[:, 2] = np.maximum(v[:, 2], -0.055)
        rot = np.array(foot.to_3x3())
        move = np.array(foot.translation)
        put(f"shoe {side}", (v @ rot.T + move, shoe[1]), paint.paint(look.shoes, "plastic"))
        sole = ball((0.07, 0.125, 0.03), (0, -0.038, -0.055), rows=10, around=28)
        sv = sole[0].copy()
        sv[:, 2] = np.clip(sv[:, 2], -0.074, -0.045)
        put(f"sole {side}", (sv @ rot.T + move, sole[1]), paint.paint("#f3efe6", "plain"))

    def _arm(
        self, put: Any, pose: Pose, side: str, s: int, chest: Matrix, root: Matrix, local: Matrix
    ) -> None:
        look = self.look
        shoulder = chest @ Vector((s * 0.138 * look.build, 0.0, 0.345))
        x, f, z = getattr(pose, side)
        wrist = Vector((x, -f, z))
        px, pf, pz = getattr(pose, f"{side}_palm")
        palm, fingers, weight = Vector((px, -pf, pz)).normalized(), None, 0.0
        pin = pose.hold.get(side)
        if pin is not None and pin.weight > 0:
            weight = pin.weight
            wrist = wrist.lerp(local @ Vector(pin.wrist), weight)
            palm = palm.lerp((local.to_3x3() @ Vector(pin.palm)).normalized(), weight).normalized()
            fingers = (local.to_3x3() @ Vector(pin.fingers)).normalized()
        ex, ef, ez = getattr(pose, f"{side}_elbow")
        reach = wrist - shoulder
        if reach.length > 0.468:
            wrist = shoulder + reach.normalized() * 0.468
        elbow = _joint(shoulder, wrist, 0.235, 0.235, Vector((ex, -ef, ez)))
        path = bend(shoulder, elbow, wrist, 12, 0.72)
        along = np.linspace(0, 1, len(path))
        short = look.outfit in (
            "tee",
            "tank",
            "dress",
            "apron",
            "stripes",
            "football-kit",
            "crop",
            "overalls",
            "shorts",
            "scrubs",
            "vest",
        )
        kind = "knit" if look.outfit in ("sweater", "turtleneck") else "cloth"
        if short:
            put(
                f"arm {side}",
                tube(path, np.interp(along, [0, 1], [0.05, 0.034])),
                paint.paint(look.skin, "skin"),
            )
            if look.outfit != "tank":
                part = path[:7]
                put(
                    f"sleeve {side}",
                    tube(part, np.linspace(0.066, 0.074, 7), round_ends=True),
                    paint.paint(look.top, kind),
                )
        else:
            put(
                f"arm {side}",
                tube(path, np.interp(along, [0, 0.4, 0.8, 1], [0.068, 0.062, 0.058, 0.052]), around=18),
                paint.paint(look.top, kind),
                weave=18,
            )
            d = np.array((wrist - elbow).normalized())
            w = np.array(wrist)
            put(
                f"cuff {side}",
                tube(
                    [w - d * 0.04, w - d * 0.03, w - d * 0.005, w + d * 0.003],
                    [0.05, 0.057, 0.057, 0.05],
                    round_ends=False,
                ),
                paint.paint(paint.mix(look.top, "#000000", 0.14), kind),
            )
        ahead = (wrist - elbow).normalized()
        if fingers is not None:
            ahead = ahead.lerp(fingers, weight).normalized()
        flat = palm - ahead * palm.dot(ahead)
        if flat.length < 0.05:
            flat = Vector((0, 0, -1)) - ahead * -ahead.z
        flat.normalize()
        thumb_side = ahead.cross(flat) * (1 if s < 0 else -1)
        hand = Matrix((thumb_side, ahead, flat)).transposed().to_4x4()
        hand.translation = wrist
        self.hands[side] = root @ hand
        grip = getattr(pose, f"{side}_grip")
        if weight and pin is not None:
            grip += (pin.grip - grip) * weight
        v, faces = _hand(grip)
        rot = np.array(hand.to_3x3())
        put(f"hand {side}", (v @ rot.T + np.array(wrist), faces), paint.paint(look.skin, "skin"))


def _hand(grip: float) -> Shape:
    """x towards the thumb, y along the fingers, z out of the palm."""
    parts = [
        ball((0.05, 0.052, 0.03), (0, 0.045, 0), rows=14, around=20),
        ball((0.032, 0.03, 0.028), (0, 0.0, 0), rows=10, around=16),
    ]
    curl = math.radians(12 + 82 * grip)
    for i, x in enumerate((0.034, 0.0115, -0.0115, -0.034)):
        long = (0.036, 0.04, 0.038, 0.031)[i]
        points = [np.array([x, 0.08, 0.002])]
        angle = 0.0
        for k in range(3):
            angle += curl * (0.75 if k == 0 else 0.62)
            points.append(
                points[-1]
                + long * (1 - 0.15 * k) * np.array([x * 0.25 * (1 - grip), math.cos(angle), math.sin(angle)])
            )
        parts.append(tube(smooth_path(points, 3), np.linspace(0.0165, 0.0135, 10), around=10))
    t = 0.25 + 0.75 * grip
    parts.append(
        tube(
            smooth_path(
                [
                    (0.035, 0.02, 0.005),
                    (0.062, 0.045, 0.012 + 0.014 * t),
                    (0.068 - 0.03 * t, 0.082, 0.014 + 0.036 * t),
                ],
                4,
            ),
            np.linspace(0.02, 0.0145, 9),
            around=10,
        )
    )
    return join(*parts)


def _joint(a: Vector, c: Vector, one: float, two: float, towards: Vector) -> Vector:
    """The elbow or knee between a and c."""
    line = c - a
    d = min(max(line.length, 0.02), one + two - 1e-4)
    way = line.normalized()
    along = (one * one - two * two + d * d) / (2 * d)
    off = math.sqrt(max(one * one - along * along, 0.0))
    pole = towards - way * towards.dot(way)
    if pole.length < 1e-4:
        pole = Vector((0, -1, 0)) - way * -way.y
    return a + way * along + pole.normalized() * off


def between(a: Pose, b: Pose, k: float) -> Pose:
    """The pose part of the way from a to b."""
    out: dict[str, Any] = {}
    for name in a.__dataclass_fields__:
        x, y = getattr(a, name), getattr(b, name)
        if name == "hold":
            continue
        out[name] = (
            tuple(p + (q - p) * k for p, q in zip(x, y, strict=True))
            if isinstance(x, tuple)
            else x + (y - x) * k
        )
    return replace(a, **out)
