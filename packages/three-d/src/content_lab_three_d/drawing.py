"""Turning a flat drawing into something solid, so whatever the app can draw can stand in a 3D scene.

Every filled shape becomes a rounded block of its own colour. Shapes drawn over others stand out
from them, the way they were layered in the drawing, and lines become rods. The drawing's own
painted shadows, highlights and outlines are left out: here the lamps make those.
"""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import bpy
import numpy as np
from mathutils.geometry import tessellate_polygon

from . import paint
from .paint import mix
from .shapes import Shape, join, tube
from .things import Part, Thing

FONT = Path(__file__).parents[3] / "factory" / "src" / "content_lab_factory" / "fonts" / "Inter.ttf"
SHADOWS = {"#0b0620", "#1c1440", "#120a30"}  # what the pen darkens with (toon/kit.tsx)
SHINES = {"#fffaf0", "#fff", "#ffffff"}
NAMES = {"white": "#ffffff", "black": "#000000"}
Matrix = np.ndarray  # 3x3, for points in the plane
_number = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_token = re.compile(r"([MmLlHhVvCcSsQqTtAaZz])|([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")


@dataclass
class Ring:
    points: np.ndarray
    closed: bool


@dataclass
class Mark:
    """One shape or line of the drawing, in the drawing's own units (y goes down)."""

    rings: list[Ring]
    fill: str | None
    stroke: str | None
    width: float
    opacity: float
    group: int
    words: tuple[str, float, str] | None = None  # the text, its size and how it is lined up
    turned: Matrix | None = None
    ink: bool = False
    # Pieces of a pattern on a body (a dog's back): laid over that body's rounded surface.
    over: list[np.ndarray] | None = None


# -- reading ----------------------------------------------------------------------


def _curve(points: list[np.ndarray], reach: float = 7.0) -> np.ndarray:
    size = sum(float(np.linalg.norm(b - a)) for a, b in itertools.pairwise(points))
    n = int(np.clip(size / reach, 3, 18))
    t = np.linspace(0, 1, n + 1)[1:, None]
    if len(points) == 3:
        a, b, c = points
        return (1 - t) ** 2 * a + 2 * (1 - t) * t * b + t**2 * c
    a, b, c, d = points
    return (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t**2 * c + t**3 * d


def _arc(
    a: np.ndarray, rx: float, ry: float, lean: float, large: bool, sweep: bool, b: np.ndarray
) -> np.ndarray:
    """An SVG arc as points (the W3C's own steps from end points to a centre)."""
    if rx == 0 or ry == 0 or np.allclose(a, b):
        return b[None]
    c, s = math.cos(math.radians(lean)), math.sin(math.radians(lean))
    turn = np.array([[c, s], [-s, c]])
    p = turn @ ((a - b) / 2)
    rx, ry = abs(rx), abs(ry)
    grow = (p[0] / rx) ** 2 + (p[1] / ry) ** 2
    if grow > 1:
        rx, ry = rx * math.sqrt(grow), ry * math.sqrt(grow)
    under = (rx * p[1]) ** 2 + (ry * p[0]) ** 2
    k = math.sqrt(max(0.0, ((rx * ry) ** 2 - under) / under)) * (-1 if large == sweep else 1)
    m = k * np.array([rx * p[1] / ry, -ry * p[0] / rx])
    centre = turn.T @ m + (a + b) / 2
    one = math.atan2((p[1] - m[1]) / ry, (p[0] - m[0]) / rx)
    two = math.atan2((-p[1] - m[1]) / ry, (-p[0] - m[0]) / rx)
    span = two - one
    if sweep and span < 0:
        span += 2 * math.pi
    if not sweep and span > 0:
        span -= 2 * math.pi
    n = max(3, math.ceil(abs(span) / 0.3))
    at = one + np.linspace(0, 1, n + 1)[1:] * span
    return np.stack([rx * np.cos(at), ry * np.sin(at)], axis=-1) @ turn + centre


def path_rings(d: str) -> list[Ring]:
    """A path's outlines, with its curves as short straight steps."""
    tokens = [(m.group(1), m.group(2)) for m in _token.finditer(d)]
    rings: list[Ring] = []
    now: list[np.ndarray] = []
    at = start = np.zeros(2)
    bend: tuple[str, np.ndarray] | None = None
    command, i = "", 0

    def more(n: int) -> list[float]:
        nonlocal i
        out = [float(tokens[i + k][1]) for k in range(n)]
        i += n
        return out

    def finish(closed: bool) -> None:
        nonlocal now
        if len(now) > 1:
            rings.append(Ring(np.array(now), closed))
        now = []

    while i < len(tokens):
        if tokens[i][0]:
            command = tokens[i][0]
            i += 1
            if command in "Zz":
                finish(True)
                at = start
                now = [at]
                bend = None
                continue
        elif not command or command in "Zz":
            break
        low, here = command.lower(), np.zeros(2) if command.isupper() else at
        try:
            if low == "m":
                finish(False)
                at = start = np.array(more(2)) + here
                now = [at]
                command = "L" if command == "M" else "l"
            elif low == "l":
                at = np.array(more(2)) + here
                now.append(at)
            elif low == "h":
                at = np.array([more(1)[0] + here[0], at[1]])
                now.append(at)
            elif low == "v":
                at = np.array([at[0], more(1)[0] + here[1]])
                now.append(at)
            elif low in "cs":
                first = (
                    np.array(more(2)) + here
                    if low == "c"
                    else (2 * at - bend[1] if bend and bend[0] == "c" else at)
                )
                second, end = np.array(more(2)) + here, np.array(more(2)) + here
                now.extend(_curve([at, first, second, end]))
                at, bend = end, ("c", second)
                continue
            elif low in "qt":
                first = (
                    np.array(more(2)) + here
                    if low == "q"
                    else (2 * at - bend[1] if bend and bend[0] == "q" else at)
                )
                end = np.array(more(2)) + here
                now.extend(_curve([at, first, end]))
                at, bend = end, ("q", first)
                continue
            elif low == "a":
                # The two flags may be written with nothing between them and what follows.
                rx, ry, lean = more(3)
                flags: list[int] = []
                while len(flags) < 2:
                    word = tokens[i][1]
                    flags.append(int(word[0]))
                    if len(word) > 1:
                        tokens[i] = ("", word[1:])
                    else:
                        i += 1
                end = np.array(more(2)) + here
                now.extend(_arc(at, rx, ry, lean, bool(flags[0]), bool(flags[1]), end))
                at = end
        except (IndexError, TypeError, ValueError):
            break  # a drawing that breaks off keeps what it had
        bend = None
    finish(False)
    return rings


def _transform(text: str) -> Matrix:
    out = np.eye(3)
    for name, inside in re.findall(r"(\w+)\s*\(([^)]*)\)", text):
        v = [float(n) for n in _number.findall(inside)]
        m = np.eye(3)
        if name == "translate":
            m[0, 2], m[1, 2] = v[0], v[1] if len(v) > 1 else 0
        elif name == "scale":
            m[0, 0], m[1, 1] = v[0], v[1] if len(v) > 1 else v[0]
        elif name == "rotate":
            a = math.radians(v[0])
            m[:2, :2] = [[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]]
            if len(v) > 2:
                there, back = np.eye(3), np.eye(3)
                there[:2, 2], back[:2, 2] = v[1:3], [-v[1], -v[2]]
                m = there @ m @ back
        elif name == "matrix" and len(v) == 6:
            m[:2] = [[v[0], v[2], v[4]], [v[1], v[3], v[5]]]
        elif name == "skewX":
            m[0, 1] = math.tan(math.radians(v[0]))
        elif name == "skewY":
            m[1, 0] = math.tan(math.radians(v[0]))
        out = out @ m
    return out


def _window(node: Any) -> Matrix:
    """A drawing inside the drawing, fitted into its box and centred there, as a browser does."""
    x, y, w, h = (
        float((_number.findall(node.get(k) or "0") or [0])[0]) for k in ("x", "y", "width", "height")
    )
    bx, by, bw, bh = [float(n) for n in _number.findall(node.get("viewBox"))][:4]
    grow = min(w / bw, h / bh) if w > 0 and h > 0 and bw > 0 and bh > 0 else 1.0
    m = np.eye(3) * grow
    m[:, 2] = x + (w - bw * grow) / 2 - bx * grow, y + (h - bh * grow) / 2 - by * grow, 1
    return m if w > 0 else np.eye(3)


def _move(points: np.ndarray, m: Matrix) -> np.ndarray:
    return points @ m[:2, :2].T + m[:2, 2]


def colour_of(text: str | None) -> str | None:
    if not text or text in ("none", "transparent"):
        return None
    text = NAMES.get(text, text)
    if text.startswith("rgb"):
        v = [float(n) for n in _number.findall(text)]
        return "#" + "".join(f"{round(min(max(c, 0), 255)):02x}" for c in v[:3])
    if re.fullmatch(r"#[0-9a-fA-F]{3}", text):
        return "#" + "".join(c * 2 for c in text[1:])
    return text[:7] if re.fullmatch(r"#[0-9a-fA-F]{6,8}", text) else None


def _shape_rings(node: Any, tag: str) -> list[Ring]:
    def n(name: str, usual: float = 0.0) -> float:
        found = _number.search(node.get(name) or "")
        return float(found.group()) if found else usual

    if tag == "path":
        return path_rings(node.get("d") or "")
    if tag == "rect":
        x, y, w, h = n("x"), n("y"), n("width"), n("height")
        r = min(n("rx", n("ry")), w / 2, h / 2)
        if r < 0.5:
            return (
                [Ring(np.array([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], float), True)]
                if w and h
                else []
            )
        turn = np.linspace(0, math.pi / 2, 6)
        corners = [
            ((x + w - r, y + r), -math.pi / 2),
            ((x + w - r, y + h - r), 0),
            ((x + r, y + h - r), math.pi / 2),
            ((x + r, y + r), math.pi),
        ]
        return [
            Ring(
                np.concatenate(
                    [
                        np.stack([cx + r * np.cos(turn + a), cy + r * np.sin(turn + a)], axis=-1)
                        for (cx, cy), a in corners
                    ]
                ),
                True,
            )
        ]
    if tag in ("circle", "ellipse"):
        rx, ry = (n("r"), n("r")) if tag == "circle" else (n("rx"), n("ry"))
        a = np.arange(28) * 2 * math.pi / 28
        return (
            [Ring(np.stack([n("cx") + rx * np.cos(a), n("cy") + ry * np.sin(a)], axis=-1), True)]
            if rx and ry
            else []
        )
    if tag == "line":
        return [Ring(np.array([(n("x1"), n("y1")), (n("x2"), n("y2"))]), False)]
    if tag in ("polygon", "polyline"):
        v = [float(q) for q in _number.findall(node.get("points") or "")]
        return [Ring(np.array(v[: len(v) // 2 * 2]).reshape(-1, 2), tag == "polygon")] if len(v) > 3 else []
    return []


def wheels(markup: str) -> list[tuple[float, float, float, str]]:
    """The wheels of a drawing: where the middle of each is, how big it is, and its hub's colour or `thin`."""
    text = re.sub(r"\s(?:xlink:|xml:)(\w+)=", r" \1=", markup)
    try:
        root = ElementTree.fromstring(f"<svg>{text}</svg>")
    except ElementTree.ParseError:
        return []
    out = []

    def visit(node: Any, m: Matrix) -> None:
        said = (node.get("data-wheel") or "").split()
        if len(said) == 4:
            x, y, r = (float(q) for q in said[:3])
            size = math.sqrt(abs(np.linalg.det(m[:2, :2])))
            at = _move(np.array([[x, y]]), m)[0]
            out.append((float(at[0]), float(at[1]), r * size, colour_of(said[3]) or said[3]))
            return
        if node.get("transform"):
            m = m @ _transform(node.get("transform"))
        for child in node:
            visit(child, m)

    visit(root, np.eye(3))
    return out


def _holed(rings: list[Ring]) -> list[Ring]:
    """Outlines filled "evenodd", each running the way that makes the ones inside others holes."""
    out = []
    for r in rings:
        depth = sum(
            len(o.points) > 2
            and abs(_area(o.points)) > abs(_area(r.points))
            and bool(_inside(r.points[:1], [o.points])[0])
            for o in rings
            if o is not r
        )
        out.append(Ring(r.points[::-1], r.closed) if (_area(r.points) > 0) == bool(depth % 2) else r)
    return out


def read(markup: str, *, wheels: bool = True) -> list[Mark]:
    """The shapes of an SVG drawing in the order they were drawn."""
    text = re.sub(r"\s(?:xlink:|xml:)(\w+)=", r" \1=", markup)
    try:
        root = ElementTree.fromstring(f"<svg>{text}</svg>")
    except ElementTree.ParseError:
        return []
    clips: dict[str, list[np.ndarray]] = {}
    washes: dict[str, tuple[str, float]] = {}
    for node in root.iter():
        name = node.get("id")
        if node.tag == "clipPath" and name:
            clips[name] = [
                _move(r.points, _transform(c.get("transform") or ""))
                for c in node
                for r in _shape_rings(c, c.tag)
            ]
        elif node.tag in ("linearGradient", "radialGradient") and name:
            stops = [
                (colour_of(s.get("stop-color")) or "#888888", float(s.get("stop-opacity") or 1))
                for s in node
                if s.tag == "stop"
            ]
            if stops:
                washes[name] = (mix(stops[0][0], stops[-1][0], 0.5), min(o for _, o in stops))
    marks: list[Mark] = []

    def visit(node: Any, m: Matrix, style: dict[str, Any], cuts: list[list[np.ndarray]], group: int) -> None:
        tag = node.tag
        if (
            tag in ("clipPath", "defs", "linearGradient", "radialGradient", "filter", "mask", "style")
            or node.get("data-shade") is not None
            or (not wheels and node.get("data-wheel") is not None)
        ):
            return
        own = dict(style)
        said = dict(p.split(":", 1) for p in (node.get("style") or "").split(";") if ":" in p)
        said = {k.strip(): v.strip() for k, v in said.items()}
        for key in ("fill", "stroke", "stroke-width", "text-anchor", "font-size"):
            value = said.get(key, node.get(key))
            if value is not None:
                own[key] = value
        for key in ("opacity",):
            value = said.get(key, node.get(key))
            if value is not None:
                own[key] = style[key] * float(_number.search(value).group())  # type: ignore[union-attr]
        for key in ("fill-opacity", "stroke-opacity"):
            if node.get(key):
                own[key] = float(node.get(key))
        if node.get("data-ink") is not None:
            own["ink"] = True
        if node.get("transform"):
            m = m @ _transform(node.get("transform"))
        if tag == "svg" and node.get("viewBox"):
            m = m @ _window(node)
        clip = re.search(r"url\(#([^)]+)\)", node.get("clip-path") or "")
        if clip and clip.group(1) in clips:
            cuts = [*cuts, [_move(r, m) for r in clips[clip.group(1)]]]
        if tag in ("svg", "g", "a"):
            for child in node:
                visit(child, m, own, cuts, group)
            return
        if own["opacity"] < 0.04:
            return
        fill, veil = own["fill"], own["opacity"] * own.get("fill-opacity", 1)
        wash = re.search(r"url\(#([^)]+)\)", fill or "")
        if wash:
            fill, seen = washes.get(wash.group(1), ("none", 0))
            if seen < 0.7:
                fill = "none"  # light painted on: a lamp's glow, a corner going dark
        fill = colour_of(fill)
        size = math.sqrt(abs(np.linalg.det(m[:2, :2])))
        if tag == "text":
            for part in [node, *node]:
                if part.text and part.text.strip():
                    x, y = (
                        float(_number.search(part.get(k) or node.get(k) or "0").group()) for k in ("x", "y")
                    )  # type: ignore[union-attr]
                    here = np.eye(3)
                    here[:2, 2] = x, y
                    high = float(_number.search(str(own.get("font-size", 16))).group())  # type: ignore[union-attr]
                    marks.append(
                        Mark(
                            [],
                            fill,
                            None,
                            0,
                            veil,
                            group,
                            (part.text.strip(), high, own.get("text-anchor", "start")),
                            m @ here,
                        )
                    )
            return
        stroke = colour_of(own["stroke"])
        width = float(_number.search(str(own["stroke-width"])).group()) * size  # type: ignore[union-attr]
        rings = [Ring(_move(r.points, m), r.closed) for r in _shape_rings(node, tag)]
        if said.get("fill-rule", node.get("fill-rule")) == "evenodd":
            rings = _holed(rings)
        over = None
        for cut in cuts:
            if fill and not all(_convex(k) for k in cut) or fill and len(cut) > 1:
                over = cut
            rings = [q for r in rings for q in _cut(r, cut, bool(fill))]
        if fill and sum(abs(_area(r.points)) for r in rings if len(r.points) > 2) < 1:
            fill = None  # a line: SVG fills it with nothing
        if rings and (fill or (stroke and width)):
            marks.append(
                Mark(
                    rings,
                    fill,
                    stroke if width else None,
                    width,
                    veil if fill else own["opacity"] * own.get("stroke-opacity", 1),
                    group,
                    ink=bool(own.get("ink")),
                    over=over,
                )
            )

    plain = {"fill": "#000000", "stroke": "none", "stroke-width": "1", "opacity": 1.0}
    for i, child in enumerate(root):
        visit(child, np.eye(3), plain, [], i)
    return marks


# -- cutting ----------------------------------------------------------------------


def _area(p: np.ndarray) -> float:
    x, y = p[:, 0], p[:, 1]
    return float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2


def _convex(p: np.ndarray) -> bool:
    e = np.roll(p, -1, axis=0) - p
    e = e[np.linalg.norm(e, axis=1) > 1e-6]
    c = e[:, 0] * np.roll(e[:, 1], -1) - e[:, 1] * np.roll(e[:, 0], -1)
    return bool((c > -1e-3).all() or (c < 1e-3).all())


def _cut_by(p: np.ndarray, knife: np.ndarray) -> np.ndarray | None:
    """What is left of a shape inside a convex one."""
    if _area(knife) < 0:
        knife = knife[::-1]
    for a, b in zip(knife, np.roll(knife, -1, axis=0), strict=True):
        if len(p) < 3:
            return None
        side = (b[0] - a[0]) * (p[:, 1] - a[1]) - (b[1] - a[1]) * (p[:, 0] - a[0])
        if (side >= 0).all():
            continue
        out = []
        for i in range(len(p)):
            j = (i + 1) % len(p)
            if side[i] >= 0:
                out.append(p[i])
            if (side[i] >= 0) != (side[j] >= 0):
                out.append(p[i] + (p[j] - p[i]) * side[i] / (side[i] - side[j]))
        p = np.array(out).reshape(-1, 2)
    return p if len(p) > 2 and abs(_area(p)) > 1 else None


def _inside(points: np.ndarray, rings: list[np.ndarray]) -> np.ndarray:
    hit = np.zeros(len(points), bool)
    x, y = points[:, 0:1], points[:, 1:2]
    for r in rings:
        a, b = r, np.roll(r, -1, axis=0)
        across = (a[:, 1] > y) != (b[:, 1] > y)
        with np.errstate(divide="ignore", invalid="ignore"):
            at = (b[:, 0] - a[:, 0]) * (y - a[:, 1]) / (b[:, 1] - a[:, 1]) + a[:, 0]
        hit ^= (across & (x < at)).sum(axis=1) % 2 == 1
    return hit


def _cut(ring: Ring, cut: list[np.ndarray], filled: bool) -> list[Ring]:
    if filled:
        out = []
        for hole in cut:
            pieces = (
                [hole]
                if _convex(hole)
                else [hole[list(t)] for t in tessellate_polygon([[(*p, 0.0) for p in hole]])]
            )
            out += [Ring(left, True) for k in pieces if (left := _cut_by(ring.points, k)) is not None]
        return out
    p = np.concatenate([ring.points, ring.points[:1]]) if ring.closed else ring.points
    steps = [np.linspace(a, b, max(2, int(np.linalg.norm(b - a) / 8)))[:-1] for a, b in itertools.pairwise(p)]
    p = np.concatenate([*steps, p[-1:]])
    keep = _inside(p, cut)
    runs, now = [], []
    for point, ok in zip(p, keep, strict=True):
        if ok:
            now.append(point)
        elif now:
            runs.append(now)
            now = []
    return [Ring(np.array(r), False) for r in [*runs, now] if len(r) > 1]


# -- building ---------------------------------------------------------------------


def _mesh_of(data: Any) -> Shape | None:
    thing = bpy.data.objects.new("cut", data)
    mesh = thing.to_mesh()
    out = None
    if mesh and len(mesh.polygons):
        v = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", v)
        out = (v.reshape(-1, 3), [tuple(p.vertices) for p in mesh.polygons])
    thing.to_mesh_clear()
    bpy.data.objects.remove(thing)
    return out


def _tidy(p: np.ndarray, near: float) -> np.ndarray:
    """Without points on top of each other, which would tear a rounded edge."""
    keep = [p[0]]
    for q in p[1:]:
        if np.linalg.norm(q - keep[-1]) > near:
            keep.append(q)
    while len(keep) > 3 and np.linalg.norm(keep[0] - keep[-1]) <= near:
        keep.pop()
    return np.array(keep)


def _soften(p: np.ndarray, cut: float) -> np.ndarray:
    """Sharp corners taken off, and spikes that double back removed, so an edge can be rounded."""
    for _ in range(4):
        a, b = p - np.roll(p, 1, axis=0), np.roll(p, -1, axis=0) - p
        la, lb = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
        turn = np.einsum("ij,ij->i", a, b) / np.maximum(la * lb, 1e-9)
        spikes = turn < -0.985
        if not spikes.any() or len(p) - spikes.sum() < 3:
            break
        p = _tidy(p[~spikes], 0.4)
        if len(p) < 3:
            return p
    for _ in range(2):
        a, b = np.roll(p, 1, axis=0) - p, np.roll(p, -1, axis=0) - p
        la, lb = np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1)
        turn = -np.einsum("ij,ij->i", a, b) / np.maximum(la * lb, 1e-9)
        out = []
        for i in range(len(p)):
            if turn[i] > 0.88:
                out.append(p[i])
                continue
            for way, size in ((a[i], la[i]), (b[i], lb[i])):
                out.append(p[i] + way / max(size, 1e-9) * min(cut, size * 0.3))
        p, cut = np.array(out), cut * 0.45
    return p


def _families(rings: list[np.ndarray]) -> list[list[np.ndarray]]:
    """Each outline with its own holes. An outline over another that runs the same way adds to it."""
    rings = sorted((r for r in rings if len(r) > 2 and abs(_area(r)) > 0.5), key=lambda r: -abs(_area(r)))
    out: list[list[np.ndarray]] = []
    for r in rings:
        inside = r.mean(axis=0, keepdims=True) * 0.02 + r[:1] * 0.98
        home = next((f for f in out if _inside(inside, f[:1])[0]), None)
        if home is not None and (_area(r) > 0) != (_area(home[0]) > 0):
            home.append(r)
        else:
            out.append([r])
    return out


def _inset(p: np.ndarray, by: float) -> np.ndarray:
    """A ring drawn in by this much (its inside is on the left)."""
    a, b = p - np.roll(p, 1, axis=0), np.roll(p, -1, axis=0) - p
    a, b = (e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-9) for e in (a, b))
    n = np.stack([-(a + b)[:, 1], (a + b)[:, 0]], axis=1)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    straight = np.maximum(np.einsum("ij,ij->i", n, np.stack([-a[:, 1], a[:, 0]], axis=1)), 0.6)
    return p + n * (by / straight)[:, None]


def _folds(p: np.ndarray, by: float) -> bool:
    q = _inset(p, by)
    before, after = np.roll(p, -1, axis=0) - p, np.roll(q, -1, axis=0) - q
    return bool((np.einsum("ij,ij->i", before, after) < 0).any())


def slab_of(rings: list[np.ndarray], front: float, back: float, round_: float) -> Shape | None:
    """A block with this outline between two depths (front is towards the camera), edges rounded."""
    round_ = min(round_, max(front - back, 0.4) * 0.49)
    made: list[Shape] = []
    face_at = front
    for i, family in enumerate(_families(rings)):
        # Outlines that cross stand out a hair differently: at exactly the same height, the place
        # where a window's bars cross comes out black.
        front = face_at + (i % 4) * min(0.5, (face_at - back) * 0.05)
        whole = []
        for n, ring in enumerate(family):
            p = _tidy(ring, 0.4)
            if len(p) > 2:
                p = _tidy(_soften(p, round_ * 1.8), 0.25)
            if len(p) > 2:
                whole.append(p[::-1] if (_area(p) > 0) == bool(n) else p)
        if not whole:
            continue
        # Rounded only as far as its tightest corner allows, or the edge would fold over itself.
        soft = round_
        while soft > 0.3 and any(_folds(p, soft) for p in whole):
            soft *= 0.72
        turn = np.linspace(0, math.pi / 2, (2 if soft < 4 else 5) + 1)
        # From the edge of the front face round its corner, and round the back's corner.
        layers = [(soft * (1 - math.sin(a)), front - soft * (1 - math.cos(a))) for a in turn]
        layers += [(d, back + (front - z)) for d, z in reversed(layers)]
        verts, faces, start = [], [], 0
        for p in whole:
            size = len(p)
            sheet = [
                np.column_stack([q[:, 0], np.full(size, -z), -q[:, 1]])
                for q, z in ((_inset(p, d), z) for d, z in layers)
            ]
            verts += sheet
            for r in range(len(sheet) - 1):
                one, two = start + r * size, start + (r + 1) * size
                faces += [(one + k, one + (k + 1) % size, two + (k + 1) % size, two + k) for k in range(size)]
            start += size * len(sheet)
        # The front face has corners of its own, so it stays flat right up to the rounding.
        face = [_inset(p, soft) for p in whole]
        flat = np.concatenate(face)
        verts.append(np.column_stack([flat[:, 0], np.full(len(flat), -front), -flat[:, 1]]))
        for a, b, c in tessellate_polygon([[(float(x), float(y), 0.0) for x, y in f] for f in face]):
            (ax, ay), (bx, by), (cx, cy) = flat[a], flat[b], flat[c]
            back_to_front = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) > 0
            faces.append(
                (start + a, start + c, start + b) if back_to_front else (start + a, start + b, start + c)
            )
        made.append((np.concatenate(verts), faces))
    return join(*made) if made else None


# Set for a film whose shapes are about to lose most of their corners (stage.py): no use bending
# colour round an edge that will not be there.
crude = False


def _draped(pieces: list[np.ndarray], body: list[np.ndarray], front: float, round_: float) -> Shape | None:
    """Thin colour lying on a rounded block: cut small, and bent down where the block's edge is."""
    found = []
    for p in pieces:
        for t in tessellate_polygon([[(*q, 0.0) for q in p]]):
            found.append(p[list(t)])
    if not found:
        return None
    tri = np.array(found)
    for _ in range(0 if crude else 12):
        edges = np.linalg.norm(np.roll(tri, -1, axis=1) - tri, axis=2)
        long = edges.argmax(axis=1)
        cut = edges.max(axis=1) > max(5.0, round_ * 0.4)
        if not cut.any() or len(tri) > 6000:
            break
        n = np.arange(len(tri))[cut]
        a, b, c = tri[n, long[cut]], tri[n, (long[cut] + 1) % 3], tri[n, (long[cut] + 2) % 3]
        m = (a + b) / 2
        tri = np.concatenate([tri[~cut], np.stack([a, m, c], axis=1), np.stack([m, b, c], axis=1)])
    v = tri.reshape(-1, 2)
    deep = np.zeros(len(v))
    for ring in body:
        a, b = ring, np.roll(ring, -1, axis=0)
        way = b - a
        k = np.clip(((v[:, None] - a) * way).sum(axis=2) / np.maximum((way**2).sum(axis=1), 1e-9), 0, 1)
        near = np.linalg.norm(v[:, None] - (a + way * k[..., None]), axis=2).min(axis=1)
        deep = np.maximum(deep, np.where(_inside(v, [ring]), near, 0))
    drop = round_ - np.sqrt(np.maximum(round_**2 - (round_ - np.minimum(deep, round_)) ** 2, 0))
    one, two = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    flip = one[:, 0] * two[:, 1] - one[:, 1] * two[:, 0] > 0
    faces = [
        (3 * i, 3 * i + 2, 3 * i + 1) if f else (3 * i, 3 * i + 1, 3 * i + 2) for i, f in enumerate(flip)
    ]
    return np.stack([v[:, 0], -(front + 0.7 - drop), -v[:, 1]], axis=-1), faces


_letters: Any = None


def _words(mark: Mark, front: float) -> Shape | None:
    global _letters
    text, size, lined = mark.words or ("", 0, "")
    data = bpy.data.curves.new("words", "FONT")
    if FONT.is_file():
        try:
            _letters = _letters if _letters and _letters.name else bpy.data.fonts.load(str(FONT))
        except ReferenceError:
            _letters = bpy.data.fonts.load(str(FONT))
        data.font = _letters
    data.body, data.size = text, size * 1.05
    data.align_x = {"middle": "CENTER", "end": "RIGHT"}.get(lined, "LEFT")
    data.extrude, data.offset = 1.2, size * 0.018
    out = _mesh_of(data)
    bpy.data.curves.remove(data)
    if out is None or mark.turned is None:
        return None
    v = out[0]
    p = _move(np.stack([v[:, 0], -v[:, 1]], axis=-1), mark.turned)
    return np.stack([p[:, 0], -(front + v[:, 2]), -p[:, 1]], axis=-1), out[1]


@dataclass
class Laid:
    """A block already there, for what is drawn over it to stand out from."""

    low: np.ndarray
    high: np.ndarray
    rings: list[np.ndarray]
    front: float
    colour: str
    round_: float = 0.0


@dataclass
class Solid:
    """A drawing made solid: metres, base middle where the drawing's 0,0 is."""

    parts: dict[str, Part] = field(default_factory=dict)
    low: np.ndarray = field(default_factory=lambda: np.zeros(2))
    high: np.ndarray = field(default_factory=lambda: np.zeros(2))

    def thing(self) -> Thing:
        w, h = self.high - self.low
        return Thing(self.parts, (float(w), 0.2, float(h)))


def _points(mark: Mark) -> np.ndarray:
    p = np.concatenate([r.points for r in mark.rings])
    return p[:: max(1, len(p) // 40)]


def _blocks(
    marks: list[Mark], *, thick: float, most: float, on: Laid | None, deep: float | None = None
) -> Iterator[tuple[str, str, Shape]]:
    laid: list[Laid] = [on] if on else []

    def under(p: np.ndarray) -> tuple[float | None, str | None, float]:
        """The front of what is already there, its colour, and how much of the shape is over it."""
        front, colour, whole = None, None, 0.0
        for q in laid:
            near = ((p >= q.low - 0.5) & (p <= q.high + 0.5)).all(axis=1)
            if not near.any():
                continue
            share = float(_inside(p, q.rings).mean())
            if share > 0.04:
                front = max(front, q.front) if front is not None else q.front
                if share > 0.4:
                    colour = q.colour
                whole = max(whole, share)
        return front, colour, whole

    for mark in marks:
        if mark.words:
            here = _move(np.zeros((1, 2)), mark.turned)  # type: ignore[arg-type]
            front, _, _ = under(here - (0, (mark.words[1]) * 0.3))
            made = _words(mark, (front or 0.0) + 0.8)
            if made and mark.fill:
                yield mark.fill, "plain", made
            continue
        p = _points(mark)
        inner = (p.min(axis=0) + p.max(axis=0)) / 2
        front, colour, share = under(np.concatenate([p * 0.94 + inner * 0.06, inner[None]]))
        low, high = p.min(axis=0), p.max(axis=0)
        small = float(min(high - low))
        areas = [_area(r.points) for r in mark.rings if len(r.points) > 2]
        if mark.fill and areas and min(areas) < 0 < max(areas):
            # A ring is as thick as its rim, not as it is wide: a steering wheel was a drum.
            edge = sum(
                float(np.linalg.norm(np.roll(r.points, -1, axis=0) - r.points, axis=1).sum())
                for r in mark.rings
            )
            small = min(small, 3.2 * abs(sum(areas)) / max(edge, 1.0))
        if mark.fill:
            if mark.fill in SHADOWS and mark.opacity < 0.6 or mark.fill in SHINES and mark.opacity < 0.45:
                continue
            if mark.opacity < 0.3:
                continue
            fill = mix(colour, mark.fill, mark.opacity) if colour and mark.opacity < 0.95 else mark.fill
            own = deep or float(np.clip(small * thick, 4, most))
            if mark.over and front is not None:
                soft = max((q.round_ for q in laid if q.front > front - 1), default=0.0)
                laid_on = _draped([r.points for r in mark.rings], mark.over, front, soft)
                if laid_on:
                    yield fill, "plain", laid_on
                continue
            if front is None:
                a, b = own / 2, -own / 2
            elif share > 0.93:
                a, b = front + float(np.clip(small * 0.07, 0.8, 7)), front - max(1.5, small * 0.25)
            else:
                a, b = max(own / 2, front + (3 if deep else own * 0.18)), -own / 2
            rings = [r.points for r in mark.rings if len(r.points) > 2]
            if not rings:
                continue
            soft = min(small * 0.2, (a - b) * 0.46, 26 if a - b > 12 else 3)
            made = slab_of(rings, a, b, soft)
            if made:
                yield fill, "gloss" if mark.ink else "plain", made
                laid.append(Laid(low, high, rings, a, fill, soft))
                front = a
        if mark.stroke and mark.width > 0.6:
            if mark.stroke in SHADOWS | SHINES and mark.opacity < 0.06:
                continue
            line = mix(colour, mark.stroke, mark.opacity) if colour and mark.opacity < 0.95 else mark.stroke
            r = mark.width / 2
            deep = (front or 0.0) + (0.0 if front is None else -r * 0.35)
            for ring in mark.rings:
                q = _tidy(ring.points, max(0.4, r * 0.25))
                if ring.closed:
                    q = np.concatenate([q, q[:1]])
                if len(q) < 2:
                    continue
                yield (
                    line,
                    "plain",
                    tube(
                        np.stack([q[:, 0], np.full(len(q), -deep), -q[:, 1]], axis=-1),
                        r,
                        around=8 if r < 6 else 12,
                        round_ends=not ring.closed,
                    ),
                )


def solid(
    marks: list[Mark] | str,
    unit: float,
    *,
    thick: float = 0.5,
    most: float = 110,
    kind: str = "plain",
    on: Laid | None = None,
    deep: float | None = None,
) -> Solid | None:
    """Make a drawing solid. `unit` is metres per unit of the drawing, `deep` how deep all of it is."""
    marks = read(marks) if isinstance(marks, str) else marks
    heaps: dict[tuple[str, str], list[Shape]] = {}
    for colour, how, shape in _blocks(marks, thick=thick, most=most, on=on, deep=deep):
        heaps.setdefault((colour, how), []).append(shape)
    if not heaps:
        return None
    out = Solid()
    every = []
    for (colour, how), shapes in heaps.items():
        v, f = join(*shapes)
        every.append(v)
        out.parts[f"{colour} {how}"] = Part(
            (v * unit, f), paint.paint(colour, kind if how == "plain" else how)
        )
    v = np.concatenate(every) * unit
    out.low, out.high = v[:, [0, 2]].min(axis=0), v[:, [0, 2]].max(axis=0)
    return out
