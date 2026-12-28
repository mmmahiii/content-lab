"""A scene the app planned, set up in 3D.

`toon/blocking.ts` in packages/reel-templates says where everybody and everything is, what they do
and where the camera looks, in pixels of the drawn frame. Here that becomes metres: people are the
modelled ones, things that have been modelled are used, and whatever else the app can draw (the
place, animals, any other thing) is made solid from its drawing.
"""

from __future__ import annotations

import colorsys
import math
from dataclasses import replace
from typing import Any

import numpy as np
from mathutils import Matrix, Vector

from . import acting, drawing, paint, places, things, weather
from .acting import ALSO, LOW, MOVING, SIDEWAYS, Key, perform, smooth
from .drawing import Laid, Mark, Solid
from .paint import mix
from .people import Look, Person, Pin, grab
from .places import Lights, put
from .rolling import DEEP, Rolling, rolling
from .shapes import ball, flat, hoop, join, moved, slab, tube, turned
from .shots import Camera, View
from .stage import Stage

IN_FRONT = -0.62  # metres: a dashboard is nearer than the knees behind it
GROUND = 1440.0  # where the drawn wall meets the drawn floor (toon/Places.tsx)
LENS = 47.0
CAMERA_HIGH = 1.0
# A place is drawn from here, this wide. Past that it comes round again, mirrored so its edges meet.
FROM, WIDE = -300, 1680

# The plan's names for things that have been modelled, and what a colour of theirs is called.
MODELS: dict[str, str] = {
    "laptop": "laptop", "phone": "phone", "coin": "coin", "mug": "mug", "coffee": "mug", "purse": "purse", "wallet": "purse",
    "book": "book", "paper": "paper", "letter": "paper", "document": "paper", "plant": "plant", "houseplant": "plant", "box": "box", "table": "table",
    "desk": "desk", "chair": "chair", "sofa": "sofa", "bookcase": "bookcase", "bookshelf": "bookcase", "bench": "bench", "bin": "bin", "tree": "tree",
}  # fmt: skip

HAIR = {
    "locs",
    "curly",
    "afro",
    "messy",
    "wavy",
    "long",
    "bob",
    "braids",
    "ponytail",
    "bun",
    "hijab",
    "quiff",
    "short",
    "side-part",
    "mohawk",
    "buzz",
    "bald",
    "none",
    "cap",
    "beanie",
}
HAIR_ALSO = {
    "dreadlocks": "locs",
    "pigtails": "braids",
    "spiky": "quiff",
    "slick": "side-part",
    "shaved": "buzz",
    "topknot": "bun",
    "pixie": "short",
    "fringe": "bob",
    "mullet": "long",
    "receding": "buzz",
}
SMALL = {"child": 0.72, "kid": 0.72, "baby": 0.5, "teen": 0.88}


def _sizes(scene: dict[str, Any]) -> float:
    """Metres to a pixel of the drawn frame."""
    grown = [
        p["unit"] for p in scene["people"] if p["look"].get("age") not in SMALL and not p["look"].get("being")
    ]
    return 1.55 / (800 * (max(grown) if grown else 0.97))


def look_of(plan: dict[str, Any], size: float) -> Look:
    hair = str(plan.get("hair") or "short")
    hair = hair if hair in HAIR else HAIR_ALSO.get(hair, "short")
    plain = Look()
    build = {"slim": 0.92, "stocky": 1.14, "broad": 1.12, "round": 1.18, "tall": 0.98}.get(
        str(plan.get("build")), 1.0
    )
    old = plan.get("age") == "old"
    return Look(
        skin=plan.get("skin") or plain.skin,
        hair=hair,
        hair_colour=plan.get("hair_color") or ("#cfcac4" if old else "#3a2217"),
        outfit=str(plan.get("outfit") or "tee"),
        top=plan.get("top_color") or plain.top,
        bottom=plan.get("bottom_color") or "#33415f",
        shoes=plan.get("shoe_color") or "#23304a",
        accent=plan.get("accent") or plain.accent,
        eye_colour=plan.get("eye_color") or plain.eye_colour,
        beard=str(plan.get("beard") or "none"),
        accessory=str(plan.get("accessory") or "none"),
        size=size,
        build=build,
        lashes=hair in ("long", "wavy", "bob", "braids", "ponytail", "bun"),
    )


def _clear_of_head(x: float, z: float, size: float) -> tuple[float, float]:
    """Where a busy hand goes, from their feet: out from behind the head, which is bigger than the drawn one."""
    if z < 0.66 * size:
        return x, z
    side = 1 if x >= 0 else -1
    return side * max(abs(x), 0.4 * size), 0.66 * size + (z - 0.66 * size) * 0.5


def _here(o: dict[str, Any], i: int, j: int, k: float) -> float:
    """How far somebody or something has arrived: 0 is not there, 1 is all there."""
    track = o.get("here")
    if not track:
        return 1.0
    return track[i] + (track[j] - track[i]) * k if track[i] else 0.0


def _at(track: list[Any], n: float) -> tuple[int, int, float]:
    i = min(max(int(n), 0), len(track) - 1)
    return i, min(i + 1, len(track) - 1), min(max(n - i, 0.0), 1.0)


def _clear(sky: str) -> str:
    """A sky's colour, richer: as bright as a sky is, the camera washes the drawing's one out."""

    h, s, v = colorsys.rgb_to_hsv(*(int(sky[i : i + 2], 16) / 255 for i in (1, 3, 5)))
    return "#" + "".join(
        f"{round(c * 255):02x}" for c in colorsys.hsv_to_rgb(h, min(s * 2.2, max(s, 0.62)), v)
    )


class Planned:
    """One scene, drawn at any moment with `draw(t)`."""

    def __init__(
        self, plan: dict[str, Any], stage: Stage, lights: Lights, camera: Camera, name: str = "scene"
    ):
        self.plan, self.stage, self.lights, self.camera, self.name = plan, stage, lights, camera, name
        self.m = _sizes(plan)
        self.fps: float = plan["fps"]
        self.feet: float = plan["feet"]
        self.away = 1920 * self.m * LENS / 36  # how far off the camera is when it sees the whole frame
        self.night = plan["background"].get("time") == "night"
        self.wall = 1.2
        # Each piece of the place, where it is, and metres to a pixel of its plane if it comes round again.
        self.set: list[tuple[str, things.Thing, Matrix, float | None]] = []
        self.mirrored: dict[str, things.Thing] = {}
        self.roams = bool(plan.get("roams"))
        self.trip = [self.x(c[0]) for c in plan["camera"]] if self.roams else [0.0]
        self.ridden = {r[0] for p in plan["people"] for r in p.get("rides") or [] if r[0] >= 0}
        self.driven = [n for n, o in enumerate(plan["things"]) if n not in self.ridden and self._drives(o)]
        self.traffic = any(
            DEEP.get(plan["things"][n]["thing"]) and drawing.wheels(plan["things"][n]["art"][0])
            for n in [*self.ridden, *self.driven]
        )
        self.drifts: dict[str, tuple[float, float]] = {}  # what goes by on its own (px a second, and round)
        drawing.crude = bool(stage.boxes)
        self._build_place()
        self.people = [self._cast(i, p) for i, p in enumerate(plan["people"])]
        self.turns = [self._turns(p) for p in plan["people"]]
        self.made: dict[str, things.Thing | None] = {}
        self.deep = [self._depth(i) for i in range(len(plan["things"]))]

    # -- the place -----------------------------------------------------------------

    @staticmethod
    def _drives(o: dict[str, Any]) -> bool:
        xs = [q[0] for q in o["steps"] if q[6] < 0]
        return bool(xs) and max(xs) - min(xs) > 700 and bool(drawing.wheels(o["art"][0]))

    def _ground_map(self, marks: list[tuple[float, float]]) -> tuple[list[float], list[float]]:
        """How far from the camera a line drawn on the ground is: drawn heights, and metres behind the people."""
        lines = sorted(y for y, wide in marks if wide > 1500 and y > GROUND + 24)
        dashes = sorted(y for y, wide in marks if wide <= 1500 and y > GROUND + 24)
        if self.traffic and lines and dashes and dashes[0] > lines[0] + 40:
            # A road with something on it: its far edge is behind that and the line down it in front.
            return [lines[0], dashes[0], dashes[0] + 400], [0.72, -0.95, -4.5]
        flat_ = self.m * 1.4
        return [GROUND, 1920], [(self.feet - GROUND) * flat_, (self.feet - 1920) * flat_]

    def _build_place(self) -> None:
        floor, planks, back = None, False, 1.2
        land: str | None = None  # what is beyond the road
        lying: list[tuple[int, Mark]] = []
        road = (self.plan["background"].get("made") or {}).get("ground") == "road"
        wet = (self.plan["background"].get("made") or {}).get("ground") == "water"
        room = 0.75 if self.traffic else 0.0
        for n, plane in enumerate(self.plan["planes"]):
            if plane["corner"]:
                continue
            d = plane["depth"]
            d = 1 - (1 - d) * 0.55 if d > 0.78 else d
            y = min((1 / max(d, 0.05) - 1) * self.away, 16.0) + (0.55 if self.plan["indoor"] else 0.35 + room)
            front = bool(plane.get("front"))
            if front:
                y = IN_FRONT
            k = (self.away + y) / self.away
            unit = self.m * k
            heaps: dict[int, list[Mark]] = {}
            on: Laid | None = None
            for mark in drawing.read(plane["art"]):
                if mark.words is None and not mark.rings:
                    continue
                if mark.rings and mark.fill and len(mark.rings) > 1 and self._see_through(mark):
                    # The inside of a car: a wall that is mostly windows.
                    self.wall, back = y, max(back, y)
                elif mark.rings and not front:
                    p = np.concatenate([r.points for r in mark.rings])
                    (x0, y0), (x1, y1) = p.min(axis=0), p.max(axis=0)
                    if y1 > 1900:
                        # What the ground is painted with, and the lines on it.
                        if mark.fill and mark.opacity > 0.7 and x1 - x0 > 1500 and y0 > 700:
                            if floor and y0 > GROUND + 24:
                                lying.append((n, mark))
                                continue
                            if road and floor and y0 >= GROUND - 60:
                                land = floor
                            floor = mark.fill
                            if y0 < GROUND - 60:
                                heaps.setdefault(mark.group, []).append(mark)
                                back = max(back, y)
                            continue
                        planks = planks or bool(mark.stroke and self.plan["indoor"])
                        if y0 > 700 and mark.opacity < 0.7:
                            continue
                    if mark.fill and mark.opacity > 0.7 and x1 - x0 > 1500 and y0 < -50 and y1 > 500:
                        if self.plan["indoor"]:
                            self.wall, back = y, max(back, y)
                            on = Laid(
                                np.array([-9e3, -9e3]),
                                np.array([9e3, 9e3]),
                                [np.array([(-9e3, -9e3), (9e3, -9e3), (9e3, 9e3), (-9e3, 9e3)], float)],
                                0.0,
                                mark.fill,
                            )
                            self.set.append(
                                (
                                    f"wall{n}",
                                    things.Thing(
                                        {
                                            "wall": things.Part(
                                                slab((60, 0.1, 34), (0, 0, 9), corner=0.001),
                                                paint.light(_clear(mark.fill), 0.25 if self.night else 1.1),
                                            )
                                            if plane["depth"] < 0.6  # the sky, through a window
                                            else things._p(
                                                slab((14, 0.1, 9), (0, 0, 4.5), corner=0.001),
                                                mark.fill,
                                                "wall",
                                                smooth=False,
                                            )
                                        }
                                    ),
                                    put(0, y + 0.05),
                                    None,
                                )
                            )
                        else:
                            self.set.append(
                                (
                                    f"sky{n}",
                                    things.Thing(
                                        {
                                            "sky": things.Part(
                                                slab((60 + self._long(), 0.1, 34), (0, 0, 9), corner=0.001),
                                                paint.light(_clear(mark.fill), 0.35 if self.night else 1.3),
                                            )
                                        }
                                    ),
                                    put(self.trip[len(self.trip) // 2], 17.5),
                                    None,
                                )
                            )
                        continue
                    if (
                        y0 > GROUND + 24
                        and mark.fill
                        and mark.fill not in drawing.SHADOWS
                        and mark.opacity > 0.5
                        and (y1 - y0) < 0.5 * (x1 - x0)
                    ):
                        if not self.plan["indoor"] and all(len(q.points) <= 6 for q in mark.rings):
                            lying.append((n, mark))
                            continue
                        # Lying on the ground: a rug, a puddle.
                        w = (x1 - x0) * self.m
                        self.set.append(
                            (
                                f"flat{n}-{mark.group}",
                                things.Thing(
                                    {
                                        "flat": things._p(
                                            moved(
                                                turned([(0, 0), (0.5, 0), (0.5, 0.012), (0, 0.014)]),
                                                size=(w, min(w * 0.5, 1.6), 1),
                                            ),
                                            mark.fill,
                                            "cloth",
                                        )
                                    }
                                ),
                                put(((x0 + x1) / 2 - 540) * self.m, 0.1, 0.002 * (mark.group + 1)),
                                self.m,
                            )
                        )
                        continue
                    if y0 > GROUND + 10 and not mark.fill:
                        continue
                # What is on a wall is one picture; what stands in front of it is things.
                heaps.setdefault(0 if on else mark.group, []).append(mark)
            other: dict[int, list[Mark]] = {}
            for mark in drawing.read(plane["again"]) if plane.get("again") else []:
                other.setdefault(mark.group, []).append(mark)
            for group, marks in heaps.items():
                made = drawing.solid(marks, unit, thick=0.45, most=170 if on is None else 60, on=on)
                if made is None:
                    continue
                bottom = -made.low[1] / unit
                x = -540 * unit
                if made.high[1] - made.low[1] > 0 and GROUND - 60 < bottom < GROUND + 190 and on is None:
                    z = -float(made.low[1])
                else:
                    z = CAMERA_HIGH + ((GROUND + 26) * self.m - CAMERA_HIGH) * k
                if front:
                    z += 0.34  # up to their chests, whatever the camera looks down on
                self.set.append(
                    (
                        f"set{n}-{group}",
                        made.thing(),
                        put(x, y - (0.0 if on else (0.045 if front else 0.002) * group), z),
                        unit,
                    )
                )
                if plane.get("drift"):
                    self.drifts[f"set{n}-{group}"] = (plane["drift"]["by"], plane["drift"]["round"])
                if on is None and any(m.words for m in other.get(group, [])):
                    # Its mirror image has its own words, so a shop's name still reads.
                    turned_ = drawing.solid(other[group], unit, thick=0.45, most=170)
                    if turned_:
                        self.mirrored[f"set{n}-{group}"] = turned_.thing()
        ground = "ground" if not self.plan["indoor"] else "planks" if planks else "cloth"
        if not self.plan["indoor"] and floor and self._green(floor):
            ground = "grass"
        deep = (back if self.plan["indoor"] else 17.0) + 4.5
        colour = floor or ("#c08a5c" if self.plan["indoor"] else "#cdbfa5")
        if wet:
            ground = "water"
        self._lie_down(lying)
        if land and land != colour:
            # The road is a strip, with the country on the far side of it.
            far = 1.35 if self.traffic else 0.6
            self._strip("road", colour, far, 0.003)
            colour, ground = land, "grass" if self._green(land) else "ground"
        self.set.append(
            (
                "floor",
                things.Thing(
                    {
                        "floor": things._p(
                            slab((40 + self._long(), deep, 0.1), (0, deep / 2 - 4.5, -0.05), corner=0.001),
                            colour,
                            ground,
                        )
                    }
                ),
                put(self.trip[len(self.trip) // 2], 0),
                None,
            )
        )

    @staticmethod
    def _see_through(mark: Mark) -> bool:
        spans = [np.ptp(r.points, axis=0) for r in mark.rings]
        return spans[0][0] > 1500 and spans[0][1] > 1500 and any(w > 200 and h > 200 for w, h in spans[1:])

    def _long(self) -> float:
        """How much further than usual the ground goes, for a scene that goes along it."""
        return max(self.trip) - min(self.trip)

    def _strip(self, name: str, colour: str, far: float, high: float) -> None:
        shape = slab((40 + self._long(), far + 4.5, 0.02), (0, (far - 4.5) / 2, high - 0.01), corner=0.001)
        middle = put(self.trip[len(self.trip) // 2], 0)
        self.set.append((name, things.Thing({"strip": things._p(shape, colour, "ground")}), middle, None))

    def _lie_down(self, lying: list[tuple[int, Mark]]) -> None:
        """The road, its kerb and the lines on it, laid on the ground."""
        if not lying:
            return
        spans = [np.concatenate([r.points for r in m.rings]) for _, m in lying]
        drawn, away = self._ground_map([(float(p[:, 1].min()), float(np.ptp(p[:, 0]))) for p in spans])
        for i, ((n, mark), p) in enumerate(zip(lying, spans, strict=True)):
            colour, high = mark.fill or "#ffffff", 0.004 + 0.002 * i
            far, near = (float(np.interp(q, drawn, away)) for q in (p[:, 1].min(), p[:, 1].max()))
            if p[:, 1].max() > 1900 and np.ptp(p[:, 0]) > 1500:
                self._strip(f"ground{n}-{i}", colour, far, high)
                continue
            far = max(far, near + 0.05)
            if np.ptp(p[:, 0]) > 1500:
                shape = slab(
                    (40 + self._long(), far - near, 0.02), (0, (far + near) / 2, high - 0.008), corner=0.001
                )
                thing = things.Thing({"line": things._p(shape, colour, "ground")})
                self.set.append((f"line{n}-{i}", thing, put(self.trip[len(self.trip) // 2], 0), None))
                continue
            x0, x1 = float(p[:, 0].min()), float(p[:, 0].max())
            box = [(x0 * self.m, near), (x1 * self.m, near), (x1 * self.m, far), (x0 * self.m, far)]
            thing = things.Thing(
                {"mark": things._p(flat(box, 0.004, axis="z"), colour, "ground", smooth=False)}
            )
            self.set.append((f"mark{n}-{i}", thing, put(-540 * self.m, 0, high), self.m))

    def _place(self, t: float) -> None:
        """The place, and as much of it again as the camera has come to."""
        here = 0.0
        if self.roams:
            i, j, k = _at(self.trip, t * self.fps)
            here = self.trip[i] + (self.trip[j] - self.trip[i]) * k
        for name, made, at, unit in self.set:
            if name in self.drifts and unit:
                by, round_ = self.drifts[name]
                at = Matrix.Translation((-((by * t) % round_) * unit, 0, 0)) @ at
            if not self.roams or unit is None:
                made.draw(self.stage, f"{self.name} {name}", at)
                continue
            x0, y, _ = at.translation
            # From where to where the piece is, in pixels of its plane.
            v = np.concatenate([p.shape[0][:, 0] for p in made.parts.values()])
            low, high = ((float(q) + x0) / unit + 540 for q in (v.min(), v.max()))
            see = 0.24 * (self.away / 0.7 + max(y, 0.0)) + 0.25 * max(y, 0.0) + 1.2
            left, right = ((here + s * see) / unit + 540 for s in (-1, 1))
            for n in range(math.floor((left - FROM) / WIDE) - 1, math.floor((right - FROM) / WIDE) + 2):
                a, b = (
                    (WIDE * n + low, WIDE * n + high)
                    if n % 2 == 0
                    else (1080 + WIDE * n - high, 1080 + WIDE * n - low)
                )
                if b < left or a > right:
                    continue
                if n % 2 == 0:
                    where = Matrix.Translation((WIDE * n * unit, 0, 0)) @ at
                else:
                    # A hair further off, or where it meets itself both would be in the same spot.
                    where = (
                        Matrix.Translation((WIDE * n * unit, 0.013, 0)) @ Matrix.Diagonal((-1, 1, 1, 1)) @ at
                    )
                piece = self.mirrored.get(name, made) if n % 2 else made
                piece.draw(self.stage, f"{self.name} {name} {n % 4}", where)

    @staticmethod
    def _green(colour: str) -> bool:
        r, g, b = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
        return g > r and g > b

    def _light(self) -> None:
        lamps = self.plan["lamps"]
        dark = 1.0 if self.night else 0.0
        dim = 1.0 if lamps is None else 0.35 + 0.65 * lamps
        if self.plan["indoor"]:
            self.lights.ambient(mix("#d9e8ff", "#5a6fb8", dark), (0.46 - 0.2 * dark) * dim, dark)
            self.lights.area(
                "window light",
                (-2.6, -2.4, 2.9),
                (0.1, 0.2, 0.7),
                (135 - 60 * dark) * dim,
                1.2,
                mix("#ffe3b8", "#ffc890", dark),
            )
            self.lights.area(
                "fill",
                (2.8, -3.0, 1.9),
                (0, 0, 0.8),
                (40 - 10 * dark) * dim,
                2.2,
                mix("#c9defa", "#8aa4ff", dark),
            )
            self.lights.area("rim", (1.4, self.wall - 0.15, 2.8), (0, 0, 1.0), 34 * dim, 0.9, "#ffe6bf")
            self.lights.area(
                "set light", (0.4, -1.2, 3.6), (0.0, self.wall, 1.1), (45 - 22 * dark) * dim, 2.4, "#fff0dc"
            )
        elif self.night:
            self.lights.ambient("#6479c8", 0.75, 1.0)
            self.lights.sun("sun", (3, -3, 5), (0, 0, 0), 2.0, 0.12, "#b4c6ff")
            self.lights.area("fill", (-2.6, -2.6, 2.2), (0, 0, 0.9), 95, 1.6, "#ffc890")
        else:
            low = self.plan["background"].get("time") in ("dusk", "dawn")
            self.lights.ambient("#ffd9c0" if low else "#bfe0ff", 0.62)
            self.lights.sun(
                "sun", (-3, -4, 3 if low else 5), (0, 0, 0), 4.0, 0.09, "#ffb27a" if low else "#ffe7c0"
            )
            self.lights.area("fill", (2.8, -2.6, 1.8), (0, 0, 0.9), 34, 2.2, "#dbeaff")

    # -- where things are ------------------------------------------------------------

    def x(self, px: float) -> float:
        return (px - 540) * self.m

    def z(self, px: float) -> float:
        return (self.feet - px) * self.m

    def _under(self, i: int) -> int | None:
        """The thing this one stands on, as the drawing decides it."""
        t = self.plan["things"][i]
        x, y = t["steps"][0][:2]
        for j, o in enumerate(self.plan["things"]):
            if (
                j != i
                and o["w"] > t["w"] * 0.9
                and abs(o["steps"][0][0] - x) < o["w"] / 2 + 20
                and o["steps"][0][1] - o["h"] - 30 < y < o["steps"][0][1] - 30
            ):
                return j
        return None

    def _depth(self, i: int) -> float:
        """How far behind (or in front of) the people a thing stands: a drawing doesn't say."""
        t = self.plan["things"][i]
        if i in self.ridden:
            return 0.0
        if i in self.driven and t["thing"] in DEEP:
            # In a lane of its own, past whoever is driving or standing there.
            return 1.15 * self.driven.index(i) + (1.15 if self.ridden else 0.95 if self.plan["people"] else 0)
        if t["sits"] == "wall":
            return self.wall - 0.06
        host = self._under(i)
        if host is not None:
            return self._depth(host) - 0.08
        x, y = t["steps"][0][:2]
        near = min(
            (abs(p["steps"][0][0] - x) for p in self.plan["people"] if not p["look"].get("being")),
            default=9e3,
        )
        w, h = t["w"] * self.m, t["h"] * self.m
        nearer = (y - self.feet) * self.m * 1.4 if y > self.feet else 0.0
        if y < self.feet - 90:
            return -0.05
        if near < t["w"] / 2 + 150:
            return (0.46 if h > 0.5 else -0.36) - nearer
        return (0.18 if w > 0.5 or h > 0.8 else -0.12) - nearer

    # -- people ----------------------------------------------------------------------

    def _cast(self, i: int, p: dict[str, Any]) -> tuple[Person, list[Key]] | None:
        if p["look"].get("being"):
            return None  # drawn as the thing it is
        size = p["unit"] * 800 * self.m / 1.55
        keys = []
        feeling = "neutral"
        for a in p["acts"]:
            feeling = a.get("expression") or feeling
            name = a["action"]
            change = {"look_x": 0.0, "look_z": 0.05} if a.get("camera") else None
            act = acting.act_named(name)
            if name in MOVING or ALSO.get(name) in MOVING:
                act = acting.idle  # their feet go when the plan says that they are going
            keys.append(
                Key(
                    a["at"] + p["delay"],
                    act,
                    feeling,
                    0.25 if name in ("shock", "cheer", "jump") else 0.32,
                    name in ("shock", "cheer", "jump", "hide"),
                    change,
                )
            )
        if not keys:
            keys = [Key(0, acting.idle, "neutral")]
        return Person(f"{self.name} person {i}", look_of(p["look"], size)), keys

    def _aim(self, p: dict[str, Any], i: int) -> float:
        """Which way they face at step i, degrees: 0 is the camera, more is to the viewer's right."""
        x, _, way, going, _ = p["steps"][i]
        act = [a for a in p["acts"] if a["at"] + p["delay"] <= i / self.fps + 1e-6]
        if going:
            return 64.0 * way
        does = acting.called(act[-1]["action"]) if act else "idle"
        if does in SIDEWAYS:
            spot = p["hands"][i] or p["eyes"][i]
            if act[-1].get("camera") or (spot and act[-1].get("target") and abs(spot[0] - x) < 40):
                return 0.0
            return (38.0 if does == "shout" else 58.0) * way  # a shouting mouth is seen
        if act and act[-1].get("camera"):
            return 0.0
        spot = p["hands"][i] or p["eyes"][i]
        if spot:
            return float(np.clip((spot[0] - x) * self.m * 62, -40, 40))
        return 14.0 * way

    def _turns(self, p: dict[str, Any]) -> np.ndarray:
        raw = np.array([self._aim(p, i) for i in range(len(p["steps"]))])
        wide = max(1, round(self.fps * 0.14))
        return np.convolve(
            np.pad(raw, wide, mode="edge"), np.ones(2 * wide + 1) / (2 * wide + 1), mode="valid"
        )

    def _held(self, who: int, i: int) -> list[int]:
        return [
            n
            for n, o in enumerate(self.plan["things"])
            if o["steps"][i][6] == who and o["steps"][i][5] > 0.05
        ]

    def _person(self, who: int, t: float) -> None:
        if self.people[who] is None:
            return
        person, keys = self.people[who]  # type: ignore[misc]
        p = self.plan["people"][who]
        if t < p["delay"] - 1e-6:
            return
        n = t * self.fps
        i, j, k = _at(p["steps"], n)
        if _here(p, i, j, k) <= 0:
            return
        a, b = p["steps"][i], p["steps"][j]
        x, up = self.x(a[0] + (b[0] - a[0]) * k), (a[1] + (b[1] - a[1]) * k) * self.m
        yaw = float(self.turns[who][i] + (self.turns[who][j] - self.turns[who][i]) * k)
        size = person.look.size
        sits = a[4] == "sit"
        pose = perform(
            person.name,
            keys,
            t,
            seat=max(0.2, p["seat"] * self.m / size) if sits else None,
            end=self.plan["seconds"],
        )
        now = [acting.called(q["action"]) for q in p["acts"] if q["at"] + p["delay"] <= t + 1e-6][-1:]
        if a[3] and not (now and now[0] in LOW):
            named = [
                q["action"] for q in p["acts"] if q["at"] + p["delay"] <= t + 1e-6 and q["action"] in MOVING
            ]
            speed = abs(b[0] - a[0]) * self.m * self.fps
            gait = acting.ACTS[named[-1] if named else "run" if speed > 1.9 else "walk"](t, 1.0)
            pose = replace(
                gait,
                **{f: getattr(pose, f) for f in ("brow", "worry", "lid", "low_lid", "smile", "open", "wide")},
            )
        # Lips follow the voice when it is theirs.
        if p.get("voice"):
            doing = [q["action"] for q in p["acts"] if q["at"] + p["delay"] <= t + 1e-6]
            if doing and doing[-1] in ("talk", "shout", "whisper"):
                pose = replace(pose, open=float(p["voice"][min(int(t * 30), len(p["voice"]) - 1)]) * 0.8)
        ride = (p.get("rides") or [[-1, 0]] * len(p["steps"]))[i]
        if ride[0] >= 0 and self.plan["things"][ride[0]].get("mount"):
            self._rider(person, p, pose, t, i, j, k, ride[0])
            return
        spot = put(x, 0.0, max(0.0, up) if not sits else 0.0, yaw)
        if a[4] == "lie":
            spot = (
                put(x, 0.0, max(0.0, up) + 0.16, 0)
                @ Matrix.Rotation(math.radians(-88 * a[2]), 4, "Y")
                @ Matrix.Translation((0, 0, -0.8 * size))
            )
            pose = replace(pose, left_foot=(-0.1, 0, 0), right_foot=(0.1, 0, 0))
        elif pose.down and (up < 0.25 * size or now == ["swim"]):
            over = math.radians(pose.down)
            # Their feet go from under them, so they lie where they stood and stay in shot.
            back = 0.0
            if now != ["swim"]:
                into = self._into_shot(i, x, 0.85 * size) - x
                back = 0.7 * size * math.sin(over) * a[2] - into * abs(math.sin(over))
            spot = (
                Matrix.Translation((x - back, 0.0, max(0.0, up) + 0.17 * size * abs(math.sin(over))))
                @ Matrix.Rotation(over * a[2], 4, "Y")
                @ put(0.0, 0.0, 0.0, yaw)
            )
        head = 1.2 * size
        eyes = p["eyes"][i]
        if eyes:
            strong = eyes[2]
            dx, dz = self.x(eyes[0]) - x, self.z(eyes[1]) - head
            pose = replace(
                pose,
                look_x=pose.look_x * (1 - strong) + float(np.clip(dx * 1.1 - yaw / 60, -0.8, 0.8)) * strong,
                look_z=pose.look_z * (1 - strong) + float(np.clip(dz * 0.9, -0.6, 0.6)) * strong,
                nod=pose.nod + float(np.clip(-dz * 12, -8, 14)) * strong,
            )
        hold: dict[str, Pin] = {}
        near = "left" if yaw > 45 else "right" if yaw < -45 else None
        reach = p["hands"][i]
        held = self._held(who, i)
        doing = [a["action"] for a in p["acts"] if a["at"] + p["delay"] <= t + 1e-6]
        busy = bool(doing) and ALSO.get(doing[-1], doing[-1]) in ("work", "hammer")
        for n_, item in enumerate(held[:2]):
            o = self.plan["things"][item]
            hx, hz, wide, tall = self._hand_spot(o, i)
            side = near or ("right" if hx >= x else "left")
            if side in hold:
                side = "left" if side == "right" else "right"
            y = -0.3 * size
            sh = Vector(
                (x + (0.14 if side == "right" else -0.14) * size, 0, 0.88 * size + spot.translation.z)
            )
            if busy:
                if doing[-1] in ("chop", "cut", "saw"):
                    hz += 0.05 * size * math.sin(t * 15)
                hx_, hz_ = _clear_of_head(hx - x, hz - spot.translation.z, size)
                aim = Vector((x + hx_, y - 0.04 * size, hz_ + spot.translation.z)) - sh
            else:
                aim = Vector((hx, y, hz)) - sh
            aim = aim.normalized() * min(aim.length, 0.44 * size)
            at = sh + aim
            self.hold_at[item] = at - Vector((hx, 0, hz))
            s = 1 if side == "right" else -1
            if wide > 0.42 and not n_:
                for q, sq in (("right", 1), ("left", -1)):
                    hold[q] = grab(
                        at + Vector((sq * min(wide / 2, 0.3), 0.02, 0)), (-sq, -0.2, 0.1), (0, -0.6, 0.5), 0.3
                    )
            else:
                hold[side] = grab(
                    at + Vector((0, 0.028 + min(wide, tall) * 0.12, 0)), (0, -1, 0), (-0.75 * s, 0, 0.75), 0.5
                )
        if reach and not (held and len(hold) > 1):
            side = near or ("right" if self.x(reach[0]) >= x else "left")
            if side in hold:
                side = "left" if side == "right" else "right"
            if not held or abs(self.x(reach[0]) - x) > 0.3:
                to = Vector((self.x(reach[0]), -0.14 * size, self.z(reach[1])))
                way = (to - Vector((x, 0, 0.88 * size))).normalized()
                hold[side] = grab(to, (0, 0.25, -1) if way.z < 0.4 else (0, 1, 0), tuple(way), 0.35, reach[2])
        person.draw(self.stage, replace(pose, hold=hold), spot)

    def _rider(
        self, person: Person, p: dict[str, Any], pose: Any, t: float, i: int, j: int, k: float, on: int
    ) -> None:
        """In the car or on the bike: on its seat, hands on what steers it and feet where they go."""
        o = self.plan["things"][on]
        mount, a, b = o["mount"], o["steps"][i], o["steps"][j]
        size, unit = person.look.size, o["unit"] * self.m
        way = o["flip"][i]
        one, two = p["steps"][i], p["steps"][j]
        x = self.x(one[0] + (two[0] - one[0]) * k)
        base = Vector(
            (self.x(a[0] + (b[0] - a[0]) * k), self.deep[on], self._stands(on, a[1] + (b[1] - a[1]) * k))
        )
        base.z += self._bob(on, t)
        inside, stands = mount.get("inside"), mount.get("stands")

        def there(q: list[float], aside: float = 0.0) -> Vector:
            # `aside` is towards their own right hand, which is away from us when they go right.
            return base + Vector((q[0] * unit * way, aside * way, -q[1] * unit))

        seat = there(mount["seat"])
        yaw = (56 if inside else 42 if stands else 72) * way
        high = seat.z + (0.0 if stands else (0.06 - 0.53) * size)
        spot = put(x, base.y, high, yaw)
        root = (spot @ Matrix.Scale(size, 4)).inverted()

        def foot(at: Vector) -> tuple[float, float, float]:
            q = root @ at
            return (q.x, -q.y, q.z)

        gone = self._gone(on, t)
        if stands and not inside:
            pose = replace(
                pose, lift=-0.05, left_foot=(-0.08, 0.15, 0.0), right_foot=(0.08, -0.13, 0.0), lean=6.0
            )
        elif mount.get("feet"):
            r = mount.get("pedals", 0) * unit
            turn = -gone / (0.17 * size) * 0.55
            feet = [
                there(mount["feet"], s * 0.085 * size)
                + Vector((math.cos(turn + q) * r * way, 0, math.sin(turn + q) * r))
                for s, q in ((1, 0.0), (-1, math.pi))
            ]
            pose = replace(pose, left_foot=foot(feet[0]), right_foot=foot(feet[1]))
        elif not stands:
            z = 0.28
            pose = replace(pose, left_foot=(-0.1, 0.3, z), right_foot=(0.1, 0.3, z))
        doing = [q["action"] for q in p["acts"] if q["at"] + p["delay"] <= t + 1e-6]
        busy = bool(doing) and doing[-1] not in ("ride", "idle", "talk", "look-around", "look-back", "laugh")
        pose = replace(
            pose,
            lean=pose.lean * 0.5 + 0.45 * mount.get("lean", 0),
            turn=pose.turn - (yaw * 0.42 if abs(yaw) > 30 else 0),
        )
        hold: dict[str, Pin] = {}
        if mount.get("hands") and not mount.get("side"):
            grip = there(mount["hands"])
            ahead = Vector((way, 0, 0.2))
            # The hand on our side of the wheel, and the other one.
            for side, s in (("right" if way < 0 else "left", 1), ("left" if way < 0 else "right", -1)):
                if busy and s > 0:
                    continue
                hold[side] = grab(
                    grip + Vector((-0.02 * way, -s * 0.12 * size, 0.01)), (0.3 * way, 0, -1), ahead, 0.75
                )
            if inside:
                self._wheel(person.name, grip, way, size)
        eyes = p["eyes"][i]
        if eyes:
            pose = replace(
                pose, look_x=pose.look_x + float(np.clip((self.x(eyes[0]) - x) * 0.6, -0.5, 0.5)) * eyes[2]
            )
        person.draw(self.stage, replace(pose, hold=hold), spot)
        if inside:
            # Down inside it, out of sight.
            self.stage.seen -= {
                f"{person.name}.{q} {s}" for q in ("leg", "short", "shoe", "sole") for s in ("left", "right")
            }

    def _wheel(self, name: str, at: Vector, way: float, size: float) -> None:
        key = f"{name} steering"
        where = Matrix.Translation(at) @ Matrix.Rotation(math.radians(-58 * way), 4, "Y")
        ring = (
            None
            if self.stage.has(key)
            else join(
                hoop(0.125 * size, 0.013 * size),
                tube([(-0.12 * size, 0, 0), (0.12 * size, 0, 0)], 0.012 * size, around=8),
                tube([(0, 0, 0), (0, 0, -0.16 * size)], 0.016 * size, around=8),
            )
        )
        self.stage.put(key, ring, paint.paint("#26252d", "plastic"), where)

    def _gone(self, n: int, t: float) -> float:
        """Metres a thing has gone since the scene began, forwards or back."""
        steps = self.plan["things"][n]["steps"]
        i, j, k = _at(steps, t * self.fps)
        return (steps[i][0] + (steps[j][0] - steps[i][0]) * k - steps[0][0]) * self.m

    def _stands(self, n: int, y: float) -> float:
        """How high the bottom of something on the move is: on the road, unless it is in the air."""
        up = self.z(y)
        return 0.0 if up < 0.14 else up

    def _bob(self, n: int, t: float) -> float:
        """A boat sits in the water and rides the waves; a car shivers a little."""
        if self.plan["things"][n]["thing"] == "boat":
            return -0.05 + 0.03 * math.sin(t * 2.1)
        return 0.004 * math.sin(t * 23) if n in self.ridden and self.traffic else 0.0

    def _hand_spot(self, o: dict[str, Any], i: int) -> tuple[float, float, float, float]:
        """Where a held thing is held, and how wide and tall it is."""
        x, y, grow, turn = o["steps"][i][:4]
        u = o["unit"] * grow
        a = math.radians(turn)
        gx, gy = o["grip"][0] * u, o["grip"][1] * u
        # The drawing turns about its middle.
        mid = -o["h"] * grow / 2
        dx, dy = (
            gx * math.cos(a) - (gy - mid) * math.sin(a),
            gx * math.sin(a) + (gy - mid) * math.cos(a) + mid,
        )
        return self.x(x + dx), self.z(y + dy), o["w"] * grow * self.m, o["h"] * grow * self.m

    # -- things and animals ------------------------------------------------------------

    def _make(self, o: dict[str, Any], on: int) -> things.Thing | None:
        key = f"{o['id']} {on}"
        if key in self.made:
            return self.made[key]
        name = MODELS.get(o["thing"])
        made = None
        if name and not o.get("markup") and not o.get("says") and o["being"] is None:
            colour = [c for c in (o.get("colors") or [])[:1] if drawing.colour_of(c)]
            made = things.MAKERS[name](*colour)
            w, h = o["w"] * self.m, o["h"] * self.m
            tall = h / made.size[2]
            wide = float(np.clip(w / made.size[0], tall * 0.8, tall * 1.3))
            grow = Matrix.Diagonal((wide, (wide + tall) / 2, tall, 1))
            for part in made.parts.values():
                part.at = grow @ part.at
        else:
            made = rolling(o["thing"], o["art"][on], o["unit"] * self.m) if o["being"] is None else None
            if made is None:
                solid: Solid | None = drawing.solid(o["art"][on], o["unit"] * self.m)
                made = solid.thing() if solid else None
        self.made[key] = made
        return made

    def _thing(self, n: int, t: float) -> None:
        o = self.plan["things"][n]
        i, j, k = _at(o["steps"], t * self.fps)
        a, b = o["steps"][i], o["steps"][j]
        here = _here(o, i, j, k)
        if a[5] < 0.05 or here <= 0:
            return
        same = a[6] == b[6]
        x, y, grow, turn = (a[q] + (b[q] - a[q]) * k if same else a[q] for q in range(4))
        grow *= here
        way = o["flip"][i] if o.get("flip") else 1
        drawn = (1 if a[4] > 0.5 else 0) + (2 if way < 0 else 0)
        made = self._make(o, drawn)
        if made is None:
            return
        at = Vector((self.x(x), self.deep[n], self.z(y)))
        lean = 0.0
        if a[6] >= 0:
            if n in self.hold_at:
                off = self.hold_at[n]
                at = Vector((at.x + off.x, off.y, at.z + off.z))
            else:
                at.y = -0.3
        elif o["sits"] != "wall":
            # Whatever is let go comes back to where it stands over a moment.
            left = next((q for q in range(i, max(-1, i - 6), -1) if o["steps"][q][6] >= 0), None)
            if left is not None:
                at.y = -0.3 + (at.y + 0.3) * smooth((i - left + k) / 5)
            at.z = max(at.z, 0.0)
        if n in self.ridden or n in self.driven:
            at.z = self._stands(n, y) + self._bob(n, t)
        if a[7] or a[8]:
            lean = 82.0
        mid = o["h"] * grow * self.m / 2
        where = (
            Matrix.Translation(at)
            @ Matrix.Translation((0, 0, mid))
            @ Matrix.Rotation(math.radians(turn), 4, "Y")
            @ Matrix.Translation((0, 0, -mid))
            @ Matrix.Rotation(math.radians(-lean), 4, "X")
            @ Matrix.Scale(max(grow, 0.02), 4)
        )
        key, there = f"{self.name} {o['id']} {drawn}", where @ Matrix.Diagonal((way, 1, 1, 1))
        if isinstance(made, Rolling):
            made.roll(self.stage, key, there, self._gone(n, t) * way)
        else:
            made.draw(self.stage, key, there)
        if o["being"] is not None and o.get("face"):
            self._face(n, o, where, t)

    def _face(self, n: int, o: dict[str, Any], where: Matrix, t: float) -> None:
        """Eyes and a mouth for a thing that is somebody."""
        p = self.plan["people"][o["being"]]
        feeling = next(
            (
                a["expression"]
                for a in reversed(p["acts"])
                if a.get("expression") and a["at"] + p["delay"] <= t + 1e-6
            ),
            "neutral",
        )
        f = acting.FACES.get(feeling, acting.FACES["neutral"])
        u = p["unit"] * self.m
        size, x, z = o["face"]["size"] * u, o["face"]["x"] * u, -o["face"]["y"] * u
        front = -min(o["w"], o["h"]) * self.m * 0.26
        key = f"{self.name} face {n}"
        shut = max(0.08, 1 - acting.blink(o["id"], t) - 0.8 * max(0.0, f.get("lid", 0.1) - 0.15))
        r = size * 0.17
        self.stage.put(
            f"{key} white",
            join(
                *[
                    ball((r, r * 0.6, r * 1.15 * shut), (x + s * size * 0.24, front, z + size * 0.08))
                    for s in (-1, 1)
                ]
            ),
            paint.paint("#ffffff", "gloss"),
            where,
        )
        self.stage.put(
            f"{key} dark",
            join(
                *[
                    ball(
                        (r * 0.55, r * 0.4, r * 0.62 * shut),
                        (x + s * size * 0.24, front - r * 0.42, z + size * 0.08),
                    )
                    for s in (-1, 1)
                ]
            ),
            paint.paint("#1a1420", "gloss"),
            where,
        )
        smile, wide = f.get("smile", 0.2), size * (0.12 + 0.12 * f.get("wide", 0.4))
        line = [
            (x + q * wide, front - r * 0.2, z - size * 0.26 + smile * size * 0.08 * (q * q - 0.5) * 2)
            for q in np.linspace(-1, 1, 11)
        ]
        self.stage.put(
            f"{key} mouth", tube(line, size * 0.026, around=8), paint.paint("#3a1620", "plain"), where
        )

    def _pet_deep(self, o: dict[str, Any]) -> float:
        """In front of whatever on the floor it ever gets to, or its head goes inside: it sniffs a loaf."""
        deep = -0.2
        paths = [(q[0], q[1]) for q in o["steps"]]
        for i, other in enumerate(self.plan["things"]):
            x, y = other["steps"][0][:2]
            if other["sits"] == "wall" or other["steps"][0][6] >= 0:
                continue
            if any(abs(px - x) < (o["w"] + other["w"]) / 2 and py > y - 40 for px, py in paths):
                deep = min(deep, self.deep[i] - 0.2)
        return max(deep, -0.6)

    def _pet(self, n: int, t: float) -> None:
        o = self.plan["pets"][n]
        i, j, k = _at(o["steps"], t * self.fps)
        a, b = o["steps"][i], o["steps"][j]
        here = _here(o, i, j, k)
        if here <= 0:
            return
        art = o["drawn"][i]
        key = f"{o['id']} {art}"
        if key not in self.made:
            solid = drawing.solid(o["art"][art], o["unit"] * self.m, thick=0.62, kind="cloth")
            self.made[key] = solid.thing() if solid else None
        made = self.made[key]
        if made is None:
            return
        x, y = a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
        where = put(self.x(x), self._pet_deep(o), max(self.z(y), 0.0), -9 * a[2]) @ Matrix.Diagonal(
            (a[2] * here, here, here, 1)
        )
        made.draw(self.stage, f"{self.name} {key}", where)

    def _into_shot(self, i: int, x: float, half: float) -> float:
        """Where the middle of something lying down goes for all of it to be in the picture."""
        c = self.plan["camera"][i]
        zoom = float(np.clip(c[4], 0.7, 2.9))
        mid, seen = self.x(c[0] + (540 - c[2]) / zoom), 540 * self.m / zoom
        if abs(x - mid) > seen:
            return x  # out of the picture on purpose
        room = max(seen - half, 0.0)
        return float(np.clip(x, mid - room, mid + room))

    # -- a frame -----------------------------------------------------------------------

    def _look(self, t: float) -> None:
        track = self.plan["camera"]
        i, j, k = _at(track, t * self.fps)
        a, b = track[i], track[j]
        c = a if a[6] != b[6] else [p + (q - p) * k for p, q in zip(a, b, strict=True)]
        zoom = float(np.clip(c[4], 0.7, 2.9))
        x = self.x(c[0] + (540 - c[2]) / zoom)
        z = max(self.z(c[1] + (960 - c[3]) / zoom), 0.45 * 1920 * self.m / zoom * 0.55)
        x, z, zoom = self._keep_heads(x, z, zoom)
        far = self.away / zoom
        shot = int(a[6])
        round_ = math.radians((-8, 9, -5, 11)[shot % 4] + 1.6 * math.sin(t * 0.7 + shot))
        high = math.radians(5)
        at = (
            x + math.sin(round_) * far * math.cos(high),
            -far * math.cos(round_) * math.cos(high),
            z + far * math.sin(high),
        )
        self.camera.look(View(at, (x, 0.0, z), LENS, roll=c[5], blur=3.2 if zoom > 1.3 else 5.0))

    def _keep_heads(self, x: float, z: float, zoom: float) -> tuple[float, float, float]:
        """Whoever the shot is about has their whole head in it: these heads are bigger than the drawn ones."""
        high = 1920 * self.m / zoom
        best = None
        for cast in self.people:
            if cast is None or not self.stage.shows(f"{cast[0].name}.head"):
                continue
            head, r = cast[0].head_at.translation, 0.37 * cast[0].look.size
            if (
                abs(head.x - x) < high * 0.28 + r * 0.3
                and abs(head.z - z) < high * 0.5 + r * 0.3
                and (best is None or abs(head.x - x) < abs(best[0].x - x))
            ):
                best = (head, r)
        if best is None:
            return x, z, zoom
        head, r = best
        # Room for the head across, and its shoulders under it.
        zoom = min(zoom, 1920 * self.m * 9 / 16 / (r * 2 * 1.45))
        high = 1920 * self.m / zoom
        side, top = high * 9 / 32 - r * 1.06, high / 2 - r * 1.25
        low = high * 0.16  # the words go over the bottom of the picture
        return (
            float(np.clip(x, head.x - side, head.x + side)),
            float(np.clip(z, head.z - top, head.z + max(high / 2 - r - low, 0.0))),
            zoom,
        )

    def draw(self, t: float) -> None:
        self.stage.start_frame()
        self.lights.start()
        self.hold_at: dict[int, Vector] = {}
        self._place(t)
        for who in range(len(self.people)):
            self._person(who, t)
        for n in range(len(self.plan["things"])):
            self._thing(n, t)
        for n in range(len(self.plan["pets"])):
            self._pet(n, t)
        self._light()
        self._look(t)
        for air in self.plan.get("weather") or []:
            kind, much = (air, 0.6) if isinstance(air, str) else (air["kind"], air.get("intensity") or 0.6)
            if not self.plan["indoor"]:
                weather.fall(self.stage, self.name, kind, much, self.camera.thing.location.x, t, self.night)
        self.stage.end_frame()


__all__ = ["Planned", "places"]
