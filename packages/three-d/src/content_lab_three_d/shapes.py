"""Shapes made from numbers: every 3D thing in a reel is built from these, so nothing is downloaded.

A shape is `(verts, faces)`. Z is up, and people face -Y (towards the camera).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence

import numpy as np

Shape = tuple[np.ndarray, list[tuple[int, ...]]]
Point = Sequence[float]


def _sheet(rows: int, around: int, *, closed: bool = True, caps: bool = True) -> list[tuple[int, ...]]:
    faces: list[tuple[int, ...]] = []
    span = around if closed else around - 1
    for r in range(rows - 1):
        for a in range(span):
            b = (a + 1) % around
            faces.append((r * around + a, r * around + b, (r + 1) * around + b, (r + 1) * around + a))
    if closed and caps:
        faces.append(tuple(reversed(range(around))))
        faces.append(tuple((rows - 1) * around + a for a in range(around)))
    return faces


def ball(radius: Point | float = 1.0, at: Point = (0, 0, 0), *, rows: int = 20, around: int = 32) -> Shape:
    r = np.array((radius,) * 3 if isinstance(radius, (int, float)) else radius, float)
    up = np.linspace(-math.pi / 2 + 0.02, math.pi / 2 - 0.02, rows)
    turn = np.arange(around) * 2 * math.pi / around
    v = np.stack(
        [
            np.outer(np.cos(up), np.cos(turn)),
            np.outer(np.cos(up), np.sin(turn)),
            np.outer(np.sin(up), np.ones(around)),
        ],
        axis=-1,
    ).reshape(-1, 3)
    return v * r + np.array(at, float), _sheet(rows, around)


def loft(rings: Sequence[np.ndarray], *, closed: bool = True, caps: bool = True) -> Shape:
    """A skin over rings of the same number of points."""
    return np.concatenate(rings), _sheet(len(rings), len(rings[0]), closed=closed, caps=caps)


def _frames(path: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Two directions across a path at every point, carried along it so a tube never twists."""
    along = np.gradient(path, axis=0)
    along /= np.maximum(np.linalg.norm(along, axis=1, keepdims=True), 1e-9)
    first = np.cross(along[0], (0.0, 0.0, 1.0) if abs(along[0][2]) < 0.9 else (0.0, 1.0, 0.0))
    side = [first / np.linalg.norm(first)]
    for direction in along[1:]:
        s = side[-1] - direction * float(np.dot(side[-1], direction))
        side.append(s / max(float(np.linalg.norm(s)), 1e-9))
    sides = np.array(side)
    return sides, np.cross(along, sides)


def tube(
    path: Iterable[Point], radius: float | Sequence[float], *, around: int = 16, round_ends: bool = True
) -> Shape:
    p = np.array(list(path), float)
    r = np.full(len(p), radius, float) if isinstance(radius, (int, float)) else np.array(radius, float)
    if round_ends:
        first, last = p[0] - p[1], p[-1] - p[-2]
        first, last = first / max(np.linalg.norm(first), 1e-9), last / max(np.linalg.norm(last), 1e-9)
        bend = np.array([0.99, 0.8, 0.45])
        fall = np.sqrt(1 - bend**2)
        p = np.concatenate(
            [p[0] + np.outer(bend * r[0], first), p, p[-1] + np.outer(bend[::-1] * r[-1], last)]
        )
        r = np.concatenate([fall * r[0], r, fall[::-1] * r[-1]])
    side, over = _frames(p)
    turn = np.arange(around) * 2 * math.pi / around
    rings = p[:, None] + r[:, None, None] * (
        np.cos(turn)[None, :, None] * side[:, None] + np.sin(turn)[None, :, None] * over[:, None]
    )
    return rings.reshape(-1, 3), _sheet(len(p), around)


def bend(a: Point, b: Point, c: Point, steps: int = 14, roundness: float = 0.75) -> np.ndarray:
    """A limb from a to c through a joint at b, with a soft bend instead of a corner."""
    p, q, s = (np.array(x, float) for x in (a, b, c))
    m, n = q + (p - q) * roundness, q + (s - q) * roundness
    t = np.linspace(0, 1, steps)[:, None]
    curve = (1 - t) ** 2 * m + 2 * t * (1 - t) * q + t**2 * n
    return np.concatenate([p[None], (p[None] + m) / 2, curve, (n[None] + s) / 2, s[None]])


def smooth_path(points: Sequence[Point], steps: int = 8) -> np.ndarray:
    """A smooth line through points."""
    p = np.array(points, float)
    q = np.concatenate([[2 * p[0] - p[1]], p, [2 * p[-1] - p[-2]]])
    out = []
    for i in range(len(p) - 1):
        a, b, c, d = q[i : i + 4]
        for t in np.linspace(0, 1, steps, endpoint=False):
            out.append(
                0.5
                * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3)
            )
    return np.array([*out, p[-1]])


def slab(size: Point, at: Point = (0, 0, 0), *, corner: float = 0.02, steps: int = 3) -> Shape:
    """A box with rounded edges; `at` is its centre."""
    sx, sy, sz = (float(s) / 2 for s in size)
    c = min(corner, sx * 0.99, sy * 0.99, sz * 0.99)
    rings = []
    angles = np.linspace(0, math.pi / 2, steps + 1)
    levels = [(-sz + c - c * math.cos(a), c - c * math.sin(a)) for a in angles]
    levels += [(sz - c + c * math.sin(a), c - c * math.cos(a)) for a in angles]
    for z, inset in levels:
        ring = []
        for q, (cx, cy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
            for a in angles:
                turn = q * math.pi / 2 + a
                ring.append(
                    (
                        cx * (sx - c) + (c - inset) * math.cos(turn),
                        cy * (sy - c) + (c - inset) * math.sin(turn),
                        z,
                    )
                )
        rings.append(np.array(ring))
    v, f = loft(rings)
    return v + np.array(at, float), f


def pillow(
    size: Point, at: Point = (0, 0, 0), *, power: float = 4.0, rows: int = 18, around: int = 40
) -> Shape:
    """A plump cushion: between a ball and a box."""
    sx, sy, sz = (float(s) / 2 for s in size)

    def ease(x: np.ndarray) -> np.ndarray:
        return np.sign(x) * np.abs(x) ** (2 / power)

    up = np.linspace(-math.pi / 2 + 0.01, math.pi / 2 - 0.01, rows)
    turn = np.arange(around) * 2 * math.pi / around
    v = np.stack(
        [
            np.outer(ease(np.cos(up)), ease(np.cos(turn))) * sx,
            np.outer(ease(np.cos(up)), ease(np.sin(turn))) * sy,
            np.outer(ease(np.sin(up)), np.ones(around)) * sz,
        ],
        axis=-1,
    ).reshape(-1, 3)
    return v + np.array(at, float), _sheet(rows, around)


def turned(
    profile: Sequence[tuple[float, float]], at: Point = (0, 0, 0), *, around: int = 36, soft: bool = False
) -> Shape:
    """A shape turned on a lathe from (radius, height) pairs: cups, pots, lamps, wheels."""
    p = [(max(r, 0.0005), z) for r, z in profile]
    if soft:
        line = smooth_path([(r, 0, z) for r, z in p], 6)
        p = [(max(float(x[0]), 0.0005), float(x[2])) for x in line]
    turn = np.arange(around) * 2 * math.pi / around
    rings = [np.stack([r * np.cos(turn), r * np.sin(turn), np.full(around, z)], axis=-1) for r, z in p]
    v, f = loft(rings)
    return v + np.array(at, float), f


def hoop(
    radius: float, thick: float, at: Point = (0, 0, 0), *, squash: float = 1.0, around: int = 36
) -> Shape:
    """A ring lying flat."""
    turn = np.arange(around) * 2 * math.pi / around
    rings = []
    for a in np.arange(12) * 2 * math.pi / 12:
        r = radius + thick * math.cos(a)
        rings.append(
            np.stack(
                [r * np.cos(turn), r * squash * np.sin(turn), np.full(around, thick * math.sin(a))], axis=-1
            )
        )
    v, f = loft([*rings, rings[0]], caps=False)
    return v + np.array(at, float), f


def patch(
    surface: Callable[[float, float], Point],
    u: tuple[float, float],
    v: tuple[float, float],
    *,
    nu: int = 14,
    nv: int = 10,
) -> Shape:
    """A sheet laid on a surface given as f(u, v)."""
    rows = [np.array([surface(a, b) for a in np.linspace(*u, nu)], float) for b in np.linspace(*v, nv)]
    return loft(rows, closed=False)


def flat(outline: Sequence[tuple[float, float]], depth: float, *, axis: str = "y") -> Shape:
    """An outline cut out of a board `depth` thick, standing up and facing the camera."""
    n = len(outline)
    area = sum(
        outline[i][0] * outline[(i + 1) % n][1] - outline[(i + 1) % n][0] * outline[i][1] for i in range(n)
    )
    line = list(outline) if area > 0 else list(reversed(outline))
    if axis == "y":
        front = [(x, -depth / 2, z) for x, z in line]
        back = [(x, depth / 2, z) for x, z in line]
    else:
        front = [(x, y, depth / 2) for x, y in line]
        back = [(x, y, -depth / 2) for x, y in line]
    faces: list[tuple[int, ...]] = [tuple(range(n)), tuple(reversed(range(n, 2 * n)))]
    faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
    return np.array(front + back, float), faces


def join(*shapes: Shape) -> Shape:
    verts, faces, start = [], [], 0
    for v, f in shapes:
        verts.append(v)
        faces += [tuple(i + start for i in face) for face in f]
        start += len(v)
    return np.concatenate(verts), faces


def moved(shape: Shape, at: Point = (0, 0, 0), turn: Point = (0, 0, 0), size: float | Point = 1.0) -> Shape:
    """The shape scaled, turned (degrees about x, then y, then z) and moved."""
    x, y, z = (math.radians(t) for t in turn)
    rx = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    s = np.array((size,) * 3 if isinstance(size, (int, float)) else size, float)
    return (shape[0] * s) @ (rz @ ry @ rx).T + np.array(at, float), shape[1]
