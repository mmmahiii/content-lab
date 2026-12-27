"""A whole 3D reel by hand: she drops her laptop and builds her app on the half that still works.

python samples/cracked_laptop.py OUT [--stills 1,4.5] [--part 0/2] [--samples 16] [--scale 0.667]
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from dataclasses import replace
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

import bpy  # noqa: F401  (brings mathutils with it)
from mathutils import Matrix, Vector
from PIL import Image, ImageDraw

from content_lab_three_d import film, paint, places, things
from content_lab_three_d.acting import ACTS, Key, perform, smooth, spring, wave
from content_lab_three_d.people import Look, Person, Pose, grab
from content_lab_three_d.places import Lights, put
from content_lab_three_d.shapes import ball, join, smooth_path, tube
from content_lab_three_d.shots import Camera, View, glide
from content_lab_three_d.stage import Stage

SHE = Look(lashes=True)
HE = Look(
    skin="#e8b48c",
    hair="short",
    hair_colour="#b8401f",
    outfit="hoodie",
    top="#2b8f92",
    bottom="#33415f",
    shoes="#d8452f",
    eye_colour="#2f6b4a",
)
END = 26.93


# -- what the screens show ----------------------------------------------------------


def app_picture(
    path: Path,
    w: int,
    h: int,
    *,
    half: float = 0.5,
    built: float = 1.0,
    dark: bool = False,
    crack: bool = False,
    glitch: bool = False,
    done: bool = False,
) -> str:
    """Her app: everything lives in the left half."""
    img = Image.new("RGB", (w, h), "#fbf6ea")
    d = ImageDraw.Draw(img)
    e = w * half
    u = h / 100
    m = 4 * u
    blocks = [
        ((m, m, e - m, 20 * u), "#e2513f"),
        ((m, 25 * u, e - m, 29 * u), "#2b7f86"),
        ((m, 32 * u, e * 0.72, 36 * u), "#2b7f86"),
        ((m, 41 * u, e / 2 - m / 2, 66 * u), "#f0ab2e"),
        ((e / 2 + m / 2, 41 * u, e - m, 66 * u), "#7ac0b5"),
        ((m, 71 * u, e - m, 75 * u), "#c9bda6"),
        ((m, 82 * u, e - m, 95 * u), "#33507a"),
    ]
    show = round(len(blocks) * built)
    for box, colour in blocks[:show]:
        d.rounded_rectangle(box, 2.2 * u, fill=colour)
    if show:
        r = 4.5 * u
        d.ellipse((m * 2, 12 * u - r, m * 2 + 2 * r, 12 * u + r), fill="#fbf6ea")
    if show == len(blocks):
        x, y, s = e / 2, 88.5 * u, 3.4 * u
        d.line(
            [(x - s, y), (x - s * 0.2, y + s * 0.8), (x + s, y - s * 0.8)],
            fill="#fbf6ea",
            width=max(2, round(1.6 * u)),
            joint="curve",
        )
    if glitch:
        rng = random.Random(3)
        for _ in range(26):
            y = rng.randrange(h)
            d.rectangle(
                (e * 0.9, y, w, y + rng.randrange(3, max(4, round(4 * u)))),
                fill=rng.choice(["#19e0d0", "#ff3d81", "#0b0d12", "#f7e94a"]),
            )
    if dark:
        rng = random.Random(5)
        edge = [(w / 2 + (rng.uniform(-3, 3) * u if 0 < i < 12 else 0), i * h / 12) for i in range(13)]
        d.polygon([*edge, (w, h), (w, 0)], fill="#07090d")
        d.line(edge, fill="#dff6ff", width=max(2, round(0.9 * u)))
    if crack:
        rng = random.Random(9)
        cx, cy = w * 0.7, h * 0.38
        for i in range(9):
            a, x, y = i * math.tau / 9 + rng.uniform(-0.2, 0.2), cx, cy
            points = [(x, y)]
            for _ in range(5):
                x += math.cos(a) * h * 0.13
                y += math.sin(a) * h * 0.13
                a += rng.uniform(-0.45, 0.45)
                points.append((max(x, w * 0.53), y))
            d.line(points, fill="#8fb7c4", width=max(2, round(0.6 * u)))
    if done:
        x, y, r = e / 2, h / 2, 17 * u
        d.ellipse((x - r, y - r, x + r, y + r), fill="#3fae6a")
        d.line(
            [(x - r * 0.45, y), (x - r * 0.1, y + r * 0.38), (x + r * 0.5, y - r * 0.38)],
            fill="#ffffff",
            width=round(4.5 * u),
            joint="curve",
        )
    img.save(path)
    return str(path)


class Reel:
    def __init__(self, pictures: Path):
        pictures.mkdir(parents=True, exist_ok=True)
        lap = lambda n, **k: app_picture(pictures / f"{n}.png", 960, 610, **k)
        self.screens = {
            "well": paint.picture(lap("well"), shine=1.3),
            "glitch": paint.picture(lap("glitch", dark=False, crack=True, glitch=True), shine=1.3),
            "dead": paint.picture(lap("dead", dark=True, crack=True), shine=1.3),
            "done": paint.picture(lap("done", dark=True, crack=True, done=True), shine=1.3),
        }
        for i in range(8):
            self.screens[f"built {i}"] = paint.picture(
                lap(f"built{i}", built=i / 7, dark=True, crack=True), shine=1.3
            )
        self.phone = things.phone(picture=app_picture(pictures / "phone.png", 540, 1080), shine=1.4)
        self.laptop = things.laptop()
        self.stage, self.lights, self.camera = Stage(), Lights(), Camera()
        self.she, self.he = Person("she", SHE), Person("he", HE)
        self.question = join(
            tube(
                smooth_path(
                    [
                        (-0.055, 0, 0.17),
                        (-0.03, 0, 0.215),
                        (0.03, 0, 0.215),
                        (0.05, 0, 0.165),
                        (0.005, 0, 0.115),
                        (0, 0, 0.07),
                    ],
                    7,
                ),
                0.02,
                around=14,
            ),
            ball(0.025, (0, 0, 0.012)),
        )

    # -- small helpers -------------------------------------------------------------

    def put_laptop(self, at: Matrix, screen: str) -> None:
        self.laptop.parts["screen"].material = self.screens[screen]
        self.laptop.draw(self.stage, "laptop", at)

    def thing(self, name: str, make, at: Matrix) -> None:
        places.furnish(self.stage, name, make, at)

    def typing(self, laptop: Matrix, t: float, weight: float = 1.0, busy: float = 1.0) -> dict:
        """Both hands on the keys, fingers dancing."""
        out = {}
        rot = laptop.to_3x3()
        for side, s, shift in (("right", -1, 0.0), ("left", 1, 0.37)):
            # Seen from behind the keys the laptop is turned round, so sides swap.
            tap = max(0.0, wave(t, 3.7 + 0.5 * s, shift)) * busy
            x = s * 0.105 + 0.03 * wave(t, 0.9, shift) * busy
            spot = laptop @ Vector((x, 0.02 * wave(t, 1.3, shift), 0.055 + 0.03 * tap))
            out["left" if side == "right" else "right"] = grab(
                spot, rot @ Vector((0, 0, -1)), rot @ Vector((-s * 0.25, 1, -0.12)), 0.42, weight
            )
        return out

    def no_sign(self) -> None:
        """Close up, the bus stop is only a red slice at the edge of the picture."""
        self.stage.seen -= {key for key in self.stage.seen if key.startswith("bus stop/")}

    # -- the film ------------------------------------------------------------------

    def draw(self, t: float) -> None:
        self.stage.start_frame()
        self.lights.start()
        for start, scene in reversed(self.shots()):
            if t >= start:
                scene(t - start)
                break
        self.stage.end_frame()

    def shots(self):
        return [
            (0.0, self.drop), (1.5, self.half_dead), (3.05, self.horror), (4.6, self.broke), (6.2, self.builds), (9.0, self.night_shift),
            (11.53, self.three_months), (12.95, self.neck), (16.13, self.publish), (17.7, self.stranger), (19.85, self.loves), (21.55, self.one_question),
            (23.15, self.the_app), (24.75, self.tilt),
        ]  # fmt: skip

    def drop(self, t: float) -> None:
        places.living_room(self.stage, self.lights, t)
        spot = put(-0.02, 0.12, 0, 0)
        hit = 0.62
        # The laptop hops out of her hands, turns over once in the air and lands on its feet.
        if t < 0.24:
            k = t / 0.24
            at = (
                Matrix.Translation((0.02, -0.46, 0.6 + 0.08 * math.sin(k * math.pi * 0.5)))
                @ Matrix.Rotation(math.radians(-16 * k), 4, "Y")
                @ Matrix.Rotation(math.radians(12 * k), 4, "X")
            )
        elif t < hit:
            k = (t - 0.24) / (hit - 0.24)
            at = (
                Matrix.Translation(
                    (
                        0.02 + 0.03 * k,
                        -0.46 - 0.14 * k,
                        0.68 + 0.08 * math.sin(min(k * 3, 1) * math.pi) * (1 - k) - 0.64 * k * k,
                    )
                )
                @ Matrix.Rotation(math.radians(-16 + 28 * k), 4, "Y")
                @ Matrix.Rotation(math.radians(12 + 12 * k), 4, "X")
            )
        else:
            s = t - hit
            hop = abs(math.sin(s * 11)) * 0.09 * math.exp(-5.5 * s)
            rock = 14 * math.exp(-5 * s) * math.cos(s * 16)
            at = (
                Matrix.Translation((0.05, -0.6, 0.025 + hop))
                @ Matrix.Rotation(math.radians(-8), 4, "Z")
                @ Matrix.Rotation(math.radians(rock), 4, "Y")
            )
        self.put_laptop(at, "well" if t < hit else "glitch")
        juggle = lambda s, d: Pose(
            lean=9,
            nod=12,
            look_z=-0.5,
            left=(-0.24, 0.44, 0.64 + 0.05 * wave(s, 4)),
            right=(0.27, 0.44, 0.64 - 0.05 * wave(s, 4)),
            left_palm=(0.8, 0, 0.6),
            right_palm=(-0.8, 0, 0.6),
            left_grip=0.15,
            right_grip=0.15,
        )
        reach = lambda s, d: Pose(
            lift=-0.09,
            lean=30,
            nod=6,
            look_z=-0.7,
            left=(-0.24, 0.33, 0.52),
            right=(0.27, 0.33, 0.5),
            left_palm=(0.6, 0, 0.8),
            right_palm=(-0.6, 0, 0.8),
            left_grip=0.05,
            right_grip=0.05,
            left_foot=(-0.13, -0.08, 0),
            right_foot=(0.13, 0.1, 0),
        )
        aghast = lambda s, d: replace(
            ACTS["shock"](s, d),
            left=(-0.2, 0.2, 1.0),
            right=(0.2, 0.2, 1.0),
            left_palm=(0.8, -0.6, 0),
            right_palm=(-0.8, -0.6, 0),
            nod=13,
            look_z=-0.6,
            left_foot=(-0.13, -0.08, 0),
            right_foot=(0.13, 0.1, 0),
        )
        self.she.draw(
            self.stage,
            perform(
                "she",
                [
                    Key(0, juggle, "scared"),
                    Key(0.26, reach, "scared", 0.22),
                    Key(0.7, aghast, "surprised", 0.3, True),
                ],
                t,
            ),
            spot,
        )
        view = glide(
            View((0.3, -3.0, 1.0), (0.02, 0, 0.84), 42),
            View((0.2, -3.15, 0.85), (0.02, -0.1, 0.72), 42),
            smooth(t / 1.4),
        )
        self.camera.look(view, 0.022 * math.exp(-7 * (t - hit)) if t > hit else 0.0, t)

    def half_dead(self, t: float) -> None:
        places.living_room(self.stage, self.lights, t)
        screen = "glitch" if t < 0.28 or 0.36 < t < 0.44 else "dead"
        if 0.12 < t < 0.18:
            screen = "well"
        self.put_laptop(put(0.05, -0.6, 0.02, -8), screen)
        aside = lambda s, d: replace(ACTS["kneel"](s, d), left=(-0.3, 0.05, 0.42), right=(0.3, 0.05, 0.42))
        self.she.draw(self.stage, perform("she", [Key(0, aside, "scared")], t), put(0.0, -0.02))
        self.camera.look(
            glide(
                View((-0.16, -2.15, 0.62), (0.04, -0.5, 0.42), 46, blur=1.8),
                View((-0.04, -1.72, 0.5), (0.05, -0.5, 0.3), 46, blur=1.8),
                smooth(t / 1.5),
            )
        )

    def horror(self, t: float) -> None:
        places.living_room(self.stage, self.lights, t)
        self.put_laptop(put(0.02, -0.62, 0.02, 176), "dead")
        mourn = lambda s, d: replace(
            ACTS["kneel"](s, d),
            nod=20,
            lean=20,
            look_z=-0.5,
            left=(-0.2, 0.35, 0.2),
            right=(0.2, 0.35, 0.2),
            left_grip=0.2,
            right_grip=0.2,
        )
        plead = lambda s, d: replace(
            ACTS["kneel"](s, d),
            lean=4,
            nod=-10,
            tilt=8,
            look_z=0.12,
            left=(-0.13, 0.24, 0.72 + 0.004 * wave(s, 7)),
            right=(0.13, 0.24, 0.72 - 0.004 * wave(s, 7)),
            left_palm=(0.8, -0.6, 0),
            right_palm=(-0.8, -0.6, 0),
            open=0.42 + 0.06 * wave(s, 5),
        )
        self.she.draw(
            self.stage,
            perform("she", [Key(0, mourn, "sad"), Key(0.42, plead, "scared", 0.35, True)], t),
            put(0.0, -0.08),
        )
        self.camera.look(
            glide(
                View((0.34, -2.6, 0.72), (0.0, -0.1, 0.66), 50, blur=1.8),
                View((0.18, -2.2, 0.76), (0.0, -0.1, 0.76), 50, blur=1.8),
                smooth(t / 1.6),
            )
        )

    # Her desk: she sits behind it facing us, so the laptop has its back to us.

    def study(self, t: float, night: float, *, hours: float = 1.3) -> None:
        places.study(self.stage, self.lights, t, night, hours=hours)
        self.thing("desk", lambda: things.desk(), put(0.0, -0.12))
        self.thing("chair", lambda: things.chair(), put(0.0, 0.42))
        self.thing("desk lamp", lambda: things.desk_lamp(), put(-0.46, 0.02, 0.55, 0))
        self.lights.area(
            "lamp light", (-0.6, 0.0, 0.83), (-0.3, -0.05, 0.55), 5.5 * (0.3 + 0.7 * night), 0.12, "#ffc27a"
        )

    LAPTOP = put(0.06, -0.1, 0.55, 180)
    SEAT = put(0.05, 0.36)

    def screen_glow(self, colour: str = "#a8e6ff", power: float = 4.0) -> None:
        self.lights.area("screen glow", (0.1, -0.2, 0.75), (0.05, 0.3, 0.95), power, 0.3, colour)

    def broke(self, t: float) -> None:
        self.study(t, 1.0)
        self.put_laptop(put(0.42, 0.0, 0.55, -24), "dead")
        shake = lambda s, d: Pose(
            lean=6,
            nod=10,
            turn=-6,
            look_z=-0.35,
            look_x=-0.2,
            left=(-0.3 + 0.012 * wave(s, 5), 0.24, 1.0 + 0.04 * wave(s, 5)),
            left_palm=(0.9, 0.1, -0.2),
            left_grip=0.75,
            right=(-0.1, 0.36, 0.73),
            right_palm=(0, 0, 1),
            right_grip=0.12,
        )
        look = lambda s, d: replace(
            shake(0, d),
            nod=-2,
            turn=0,
            tilt=7,
            look_z=0.05,
            look_x=0.0,
            left=(-0.33, 0.2, 0.96),
            right=(-0.04, 0.37, 0.8),
        )
        self.she.draw(
            self.stage,
            perform("she", [Key(0, shake, "worried"), Key(0.95, look, "sad", 0.35)], t, seat=0.3),
            self.SEAT,
        )
        # The purse hangs upside down from her fingers, and one coin is all that comes out.
        hand = self.she.hands["left"]
        spot = hand @ Vector((0.02, 0.05, 0.035))
        swing = 9 * wave(t, 5) * (1 - smooth((t - 0.9) / 0.2))
        self.thing(
            "purse",
            lambda: things.purse(),
            Matrix.Translation(spot + Vector((0.02, -0.03, 0.03)))
            @ Matrix.Rotation(math.radians(180 + swing), 4, "Y"),
        )
        palm = self.she.hands["right"] @ Vector((0, 0.05, 0.034))
        k = min(max((t - 0.45) / 0.24, 0), 1)
        if t >= 0.45:
            fall = Vector((spot.x + 0.02, spot.y - 0.03, spot.z - 0.13)).lerp(palm, k)
            fall.z = (spot.z - 0.13) + (palm.z - spot.z + 0.13) * k * k
            bounce = 0.05 * abs(math.sin((t - 0.69) * 13)) * math.exp(-7 * (t - 0.69)) if k >= 1 else 0.0
            turn = (
                Matrix.Rotation(k * 11 if k < 1 else 0.5, 4, "X")
                if k < 1
                else Matrix.Rotation(math.radians(16), 4, "X")
            )
            self.thing(
                "coin",
                lambda: things.coin(),
                Matrix.Translation(fall + Vector((0, 0, bounce))) @ turn @ Matrix.Scale(1.7, 4),
            )
        self.lights.area("key on her", (-1.0, -1.5, 1.7), (0, 0.2, 0.9), 30, 0.8, "#ffe9d2")
        self.camera.look(
            glide(
                View((-0.16, -2.15, 1.08), (0.04, 0.2, 0.84), 45, blur=2.4),
                View((-0.06, -1.85, 1.06), (0.04, 0.2, 0.86), 45, blur=2.4),
                smooth(t / 1.6),
            )
        )

    def builds(self, t: float) -> None:
        self.study(t, 1.0)
        self.stage.put(
            "near wall",
            None if self.stage.has("near wall") else places.slab((6, 0.1, 3.2), (0, -1.5, 1.6), corner=0.01),
            paint.paint("#8fa394", "wall"),
        )
        self.thing("note board", lambda: things.frame(picture=2, w=0.6, h=0.7), put(0.72, -1.42, 1.25, 180))
        self.thing("near print", lambda: things.frame(picture=0, w=0.55, h=0.48), put(-0.62, -1.42, 1.3, 180))
        self.put_laptop(self.LAPTOP, f"built {min(7, int(t / 2.35 * 8))}")
        craned = lambda s, d: replace(ACTS["type"](s, d), side=9, tilt=20, lean=9, nod=6, turn=6)
        pose = perform("she", [Key(0, craned, "determined")], t, seat=0.3)
        self.she.draw(self.stage, replace(pose, hold=self.typing(self.LAPTOP, t)), self.SEAT)
        self.screen_glow(power=3)
        self.lights.area("from behind", (0.9, 1.1, 1.9), (0, -0.2, 0.6), 30, 0.8, "#ffd9ae")
        self.camera.look(
            glide(
                View((-0.46, 0.52, 1.34), (0.05, -0.17, 0.72), 34, blur=4.0),
                View((-0.34, 0.36, 1.24), (0.045, -0.18, 0.71), 34, blur=4.0),
                smooth(t / 2.8),
            )
        )

    def night_shift(self, t: float) -> None:
        self.study(t, 1.0, hours=2.6)
        self.put_laptop(self.LAPTOP, "built 7")
        self.thing("mug", lambda: things.mug(), put(0.44, -0.12, 0.55, -30, 1.25))
        craned = lambda s, d: replace(
            ACTS["type"](s, d),
            side=8,
            tilt=23,
            lean=12,
            nod=7,
            look_x=0.25,
            look_z=-0.35,
            turn=5,
            smile=0.2 + 0.1 * wave(s, 0.5),
        )
        sigh = lambda s, d: replace(craned(s, d), nod=1, look_z=0.0, tilt=26)
        pose = perform("she", [Key(0, craned, "determined"), Key(1.55, sigh, "tired", 0.45)], t, seat=0.3)
        self.she.draw(
            self.stage,
            replace(pose, hold=self.typing(self.LAPTOP, t, busy=1.0 if t < 1.6 else 0.35)),
            self.SEAT,
        )
        self.screen_glow(power=6.5)
        self.camera.look(
            glide(
                View((0.42, -2.5, 1.14), (0.08, 0.2, 0.86), 45, blur=2.2),
                View((0.3, -2.0, 1.12), (0.09, 0.2, 0.9), 45, blur=2.2),
                smooth(t / 2.5),
            )
        )

    def three_months(self, t: float) -> None:
        # Days and nights run past the window, mugs pile up, her head sinks sideways.
        turn = t / 1.42
        night = 0.5 + 0.5 * math.cos(turn * math.pi * 7)
        self.study(t, round(night, 2), hours=2.6 + turn * 14)
        self.put_laptop(self.LAPTOP, "built 7")
        spots = [
            (0.44, -0.12, 0),
            (0.33, -0.28, 0),
            (0.5, -0.29, 0),
            (0.44, -0.12, 0.12),
            (0.34, -0.28, 0.12),
            (0.5, -0.29, 0.12),
            (0.42, -0.22, 0.24),
        ]
        for i, (x, y, z) in enumerate(spots):
            since = t - i * 0.17 + 0.1
            if since > 0:
                drop = 0.12 * max(0.0, 1 - since / 0.12) ** 2
                self.thing(
                    f"mug {i}" if i else "mug",
                    partial(things.mug, ("#d9483b", "#e8a92c", "#2f8f94", "#f4ead2")[i % 4]),
                    put(x, y, 0.55 + z + drop, -30 + i * 47, 1.25),
                )
        craned = lambda s, d: replace(
            ACTS["type"](s * 1.8, d),
            side=8 + 5 * turn,
            tilt=23 + 20 * turn,
            lean=12,
            nod=7,
            look_x=0.25,
            look_z=-0.35,
            turn=5,
        )
        pose = perform("she", [Key(0, craned, "tired")], t, seat=0.3)
        self.she.draw(self.stage, replace(pose, hold=self.typing(self.LAPTOP, t * 1.7)), self.SEAT)
        self.screen_glow(power=5.0)
        self.camera.look(
            glide(
                View((0.1, -2.8, 1.25), (0.14, 0.2, 0.84), 42, blur=3.5),
                View((0.1, -2.5, 1.22), (0.15, 0.2, 0.86), 42, blur=3.5),
                smooth(t / 1.4),
            )
        )

    def neck(self, t: float) -> None:
        self.study(t, 0.0, hours=9.2)
        bent = 47.0
        up = smooth((t - 0.75) / 0.6)
        back = spring((t - 1.62) / 0.75) if t > 1.62 else 0.0
        tilt = bent - 40 * up * (1 - back)
        rest = lambda s, d: Pose(side=2, tilt=tilt, left=(-0.25, 0.05, 0.52), right=(0.25, 0.05, 0.52))
        push = lambda s, d: replace(
            rest(s, d),
            left_grip=0.2,
            right=(0.33 - 0.12 * up, 0.13, 0.93 + 0.22 * up),
            right_palm=(-1, 0, 0.35),
            right_grip=0.05,
            right_elbow=(1, -0.2, -0.6),
        )
        keys = [
            Key(0, rest, "neutral"),
            Key(0.45, push, "determined", 0.3),
            Key(1.62, rest, "surprised", 0.25),
            Key(2.15, rest, "tired", 0.3),
        ]
        self.she.draw(self.stage, perform("she", keys, t), put(0.0, -0.75))
        self.put_laptop(self.LAPTOP, "dead")
        self.lights.area("key on her", (-1.4, -2.6, 2.0), (0, -0.7, 1.0), 42, 0.9, "#ffe2ba")
        self.camera.look(
            glide(
                View((0.05, -3.35, 1.12), (0.1, -0.7, 1.0), 44, blur=2.0),
                View((0.05, -3.0, 1.14), (0.14, -0.7, 1.05), 44, blur=2.0),
                smooth(t / 3.1),
            )
        )

    def publish(self, t: float) -> None:
        self.study(t, 0.0, hours=9.4)
        press = 0.62
        self.put_laptop(self.LAPTOP, "built 7" if t < press else "done")
        k = smooth(t / 0.4) * (1 - smooth((t - 0.45) / 0.15))
        body = lambda s, d: replace(
            ACTS["type"](0.0, d),
            side=9,
            tilt=44,
            lean=8,
            nod=4,
            look_z=-0.3,
            look_x=0.2,
            left_grip=0.5,
            right_grip=0.85,
        )
        glad = lambda s, d: replace(body(s, d), nod=-3, look_z=0.0)
        pose = perform(
            "she", [Key(0, body, "determined"), Key(press + 0.06, glad, "happy", 0.25)], t, seat=0.3
        )
        spot = self.LAPTOP @ Vector((-0.17, 0.03, 0.05))
        hold = {
            "right": grab(spot + Vector((0.05 * k, 0.02 * k, 0.3 * k)), (0, 0, -1), (-0.1, -1, -0.35), 0.5),
            "left": self.typing(self.LAPTOP, 0.0, busy=0.0)["left"],
        }
        self.she.draw(self.stage, replace(pose, hold=hold), self.SEAT)
        self.screen_glow("#b9f7c9" if t > press else "#a8e6ff", 3.6 if t > press else 2.4)
        self.lights.area("key on her", (-1.2, -1.7, 1.8), (0, 0.2, 0.9), 20, 0.8, "#ffe2ba")
        self.camera.look(
            glide(
                View((0.3, -2.45, 1.16), (0.14, 0.2, 0.86), 44, blur=2.2),
                View((0.24, -2.15, 1.14), (0.16, 0.2, 0.88), 44, blur=2.2),
                smooth(t / 1.6),
            )
        )

    # The stranger.

    def phone_in_hand(self, at: Matrix, low: float = 0.075) -> dict:
        """The phone, and the right hand wrapped round its back."""
        self.phone.draw(self.stage, "phone", at)
        rot = at.to_3x3()
        return {
            "right": grab(
                at @ Vector((0.0, 0.03, low)), rot @ Vector((0, -1, 0)), rot @ Vector((-0.75, 0, 0.75)), 0.45
            )
        }

    def stranger(self, t: float) -> None:
        places.street(self.stage, self.lights, t)
        spot = put(0.08, 0.52)
        tap = smooth((t - 0.55) / 0.15) * (1 - smooth((t - 0.75) / 0.2))
        use = lambda s, d: Pose(lean=8, nod=16, look_z=-0.5, turn=6, look_x=0.1)
        wow = lambda s, d: replace(use(s, d), nod=8, lean=2)
        pose = perform(
            "he",
            [Key(0, use, "neutral"), Key(0.95, wow, "surprised", 0.25, True), Key(1.55, wow, "excited", 0.3)],
            t,
            seat=0.3,
        )
        at = (
            Matrix.Translation((0.17, 0.1, 0.62))
            @ Matrix.Rotation(math.radians(172), 4, "Z")
            @ Matrix.Rotation(math.radians(-24), 4, "X")
        )
        hold = self.phone_in_hand(at)
        finger = at @ Vector((0.03, -0.075 + 0.045 * tap, 0.1))
        hold["left"] = grab(
            finger, at.to_3x3() @ Vector((0.2, 1, 0)), at.to_3x3() @ Vector((-0.75, 0.35, 0.55)), 0.62
        )
        self.he.draw(self.stage, replace(pose, hold=hold), spot)
        self.camera.look(
            glide(
                View((-0.62, -2.5, 1.05), (0.02, 0.4, 0.82), 44, blur=2.4),
                View((-0.4, -2.05, 0.98), (0.05, 0.4, 0.84), 44, blur=2.4),
                smooth(t / 2.1),
            )
        )
        self.no_sign()

    def loves(self, t: float) -> None:
        places.street(self.stage, self.lights, t)
        party = lambda s, d: replace(ACTS["cheer"](s, d), right=(0.4, 0.1, 1.2), left=(-0.38, 0.05, 1.22))
        pose = perform("he", [Key(0, party, "excited")], t)
        self.he.draw(self.stage, pose, put(0.05, -0.1))
        hand = self.he.hands["right"].translation
        at = Matrix.Translation(hand + Vector((0.0, -0.035, 0.0))) @ Matrix.Rotation(
            math.radians(8 * wave(t, 1.9)), 4, "Y"
        )
        self.he.draw(self.stage, replace(pose, hold=self.phone_in_hand(at)), put(0.05, -0.1))
        self.camera.look(
            glide(
                View((0.25, -3.6, 0.8), (0.03, 0, 0.96), 41, blur=3.0),
                View((0.1, -3.3, 0.72), (0.03, 0, 0.98), 41, blur=3.0),
                smooth(t / 1.7),
            )
        )

    def one_question(self, t: float) -> None:
        places.street(self.stage, self.lights, t)
        look = lambda s, d: Pose(lean=4, nod=9, turn=11, look_z=-0.35, look_x=0.35)
        puzzled = lambda s, d: replace(look(s, d), lean=8, nod=5, tilt=-7, turn=9)
        pose = perform("he", [Key(0, look, "happy"), Key(0.32, puzzled, "confused", 0.3)], t)
        at = (
            Matrix.Translation((0.27, -0.42, 0.86))
            @ Matrix.Rotation(math.radians(146), 4, "Z")
            @ Matrix.Rotation(math.radians(-10), 4, "X")
        )
        hold = self.phone_in_hand(at)
        self.he.draw(self.stage, replace(pose, hold=hold, left=(-0.2, 0.08, 0.55)), put(0.05, -0.1))
        pop = spring((t - 0.55) / 0.5) if t > 0.55 else 0
        if pop:
            self.stage.put(
                "question",
                None if self.stage.has("question") else self.question,
                paint.paint("#f0ab2e", "plastic"),
                Matrix.Translation((-0.27, -0.12, 1.5))
                @ Matrix.Rotation(math.radians(-12 + 5 * wave(t, 0.8)), 4, "Y")
                @ Matrix.Scale(max(0.01, 1.25 * pop), 4),
            )
        self.camera.look(
            glide(
                View((-0.1, -2.75, 1.22), (0.02, -0.1, 1.16), 47, blur=2.2),
                View((-0.05, -2.45, 1.22), (0.02, -0.1, 1.18), 47, blur=2.2),
                smooth(t / 1.6),
            )
        )
        self.no_sign()

    def the_app(self, t: float) -> None:
        """His own view: the whole app squeezed into the left half."""
        places.street(self.stage, self.lights, t)
        at = Matrix.Translation((0.0, -0.42, 0.98)) @ Matrix.Rotation(math.radians(3 * wave(t, 0.4)), 4, "Y")
        # He is behind us here, so only the hand under the phone is in the picture.
        palm = grab(at @ Vector((0.035, 0.02, 0.0)), (-0.25, -0.75, 0.6), (-0.75, 0.55, 0.35), 0.35)
        self.he.draw(self.stage, replace(Pose(), hold={"left": palm}), put(0.18, -0.72, 0.02, 180))
        for key in list(self.stage.seen):
            if key.startswith("he.") and not key.endswith(("hand left", "cuff left", "arm left")):
                self.stage.seen.discard(key)
        self.no_sign()
        self.phone.draw(self.stage, "phone", at)
        self.camera.look(
            glide(
                View((0.0, -1.06, 1.1), (0.0, -0.42, 1.075), 47, blur=1.8),
                View((0.0, -0.9, 1.1), (0.0, -0.42, 1.085), 47, blur=1.8),
                smooth(t / 1.6),
            )
        )

    def tilt(self, t: float) -> None:
        places.street(self.stage, self.lights, t)
        k = smooth((t - 0.35) / 0.8)
        lean = lambda s, d: Pose(
            lean=5,
            nod=8 - 6 * smooth((t - 1.35) / 0.25),
            turn=9 * (1 - smooth((t - 1.35) / 0.25)),
            look_z=-0.35 * (1 - smooth((t - 1.35) / 0.2)),
            look_x=0.35 * (1 - smooth((t - 1.35) / 0.2)),
            tilt=-7 + 52 * k,
            side=5 * k,
        )
        pose = perform("he", [Key(0, lean, "confused"), Key(1.3, lean, "neutral", 0.3)], t)
        at = (
            Matrix.Translation((0.3, -0.42, 0.74))
            @ Matrix.Rotation(math.radians(146), 4, "Z")
            @ Matrix.Rotation(math.radians(-10), 4, "X")
        )
        self.he.draw(
            self.stage, replace(pose, hold=self.phone_in_hand(at), left=(-0.2, 0.08, 0.55)), put(0.0, -0.1)
        )
        self.camera.look(
            glide(
                View((0.0, -2.9, 1.12), (0.08, -0.1, 1.04), 47, blur=2.2),
                View((0.0, -2.6, 1.12), (0.11, -0.1, 1.07), 47, blur=2.2),
                smooth(t / 2.2),
            )
        )
        self.no_sign()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--stills", default="")
    p.add_argument("--part", default="0/1")
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--scale", type=float, default=0.667)
    p.add_argument("--fps", type=float, default=15)
    p.add_argument("--engine", default="cycles")
    a = p.parse_args()
    film.new_film(scale=a.scale, samples=a.samples, engine=a.engine)
    reel = Reel(a.out / "pictures")
    if a.stills:
        frames = [round(float(s) * a.fps) for s in a.stills.split(",")]
    else:
        mine, of = (int(x) for x in a.part.split("/"))
        frames = list(range(round(END * a.fps)))[mine::of]
    film.shoot(reel.draw, frames, a.fps, a.out / "frames")


if __name__ == "__main__":
    main()
