"""What people do and feel: poses over time, blended so one movement grows out of the last.

An act is a function of the seconds since it started. The names are the ones the reel's plan uses.
"""

from __future__ import annotations

import math
import zlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any

from .people import Pose, between

Act = Callable[[float, float], Pose]  # seconds since the start, seconds it has -> pose

FACES: dict[str, dict[str, float]] = {
    "neutral": {"smile": 0.15, "lid": 0.14, "wide": 0.45},
    "happy": {"smile": 0.95, "open": 0.4, "wide": 0.75, "low_lid": 0.35, "brow": 0.3, "lid": 0.12},
    "sad": {"smile": -0.75, "worry": 0.9, "lid": 0.3, "wide": 0.4, "look_z": -0.25},
    "surprised": {"brow": 1.0, "lid": 0.0, "open": 0.6, "wide": 0.18, "smile": 0.0, "worry": 0.2},
    "angry": {"worry": -1.0, "brow": -0.45, "lid": 0.24, "low_lid": 0.25, "smile": -0.7, "wide": 0.45},
    "smug": {"smile": 0.7, "lid": 0.42, "brow": 0.35, "wide": 0.5, "low_lid": 0.2},
    "tired": {"lid": 0.56, "smile": -0.25, "worry": 0.45, "brow": -0.1, "wide": 0.4},
    "love": {"smile": 1.0, "open": 0.3, "wide": 0.8, "low_lid": 0.55, "lid": 0.2, "brow": 0.4, "worry": 0.3},
    "scared": {"lid": 0.0, "brow": 0.8, "worry": 1.0, "open": 0.4, "wide": 0.6, "smile": -0.7},
    "proud": {"smile": 0.85, "lid": 0.28, "brow": 0.5, "wide": 0.65, "low_lid": 0.2},
    "confused": {"worry": 0.45, "brow": 0.45, "smile": -0.35, "wide": 0.3, "lid": 0.1},
    "bored": {"lid": 0.52, "smile": -0.2, "wide": 0.4, "brow": -0.1},
    "excited": {"smile": 1.0, "open": 0.75, "wide": 0.9, "brow": 0.8, "lid": 0.02, "low_lid": 0.15},
    "worried": {"worry": 0.9, "brow": 0.4, "smile": -0.45, "wide": 0.45, "lid": 0.08},
    "determined": {"worry": -0.55, "lid": 0.24, "smile": 0.15, "wide": 0.45, "brow": -0.15},
    "embarrassed": {"smile": 0.35, "worry": 0.7, "lid": 0.3, "wide": 0.5, "look_x": 0.5, "look_z": -0.3},
}


def wave(t: float, speed: float, shift: float = 0.0) -> float:
    return math.sin((t * speed + shift) * 2 * math.pi)


def smooth(k: float) -> float:
    k = min(max(k, 0.0), 1.0)
    return k * k * (3 - 2 * k)


def spring(k: float) -> float:
    """Goes a little past, then settles."""
    k = min(max(k, 0.0), 1.0)
    return 1 - math.exp(-6 * k) * math.cos(8.2 * k) * (1 - k) if k < 1 else 1.0


def face(pose: Pose, feeling: str, strength: float = 1.0) -> Pose:
    f = FACES.get(feeling, FACES["neutral"])
    plain = Pose()
    clear = {
        n: getattr(plain, n)
        for n in ("brow", "worry", "lid", "low_lid", "look_x", "look_z", "smile", "open", "wide")
    }
    return replace(pose, **{n: v + (f.get(n, v) - v) * strength for n, v in clear.items()})


HIPS_L, HIPS_R = (-0.2, 0.02, 0.62), (0.2, 0.02, 0.62)
IN, DOWN, AWAY, BACK, UP = (0.7, 0.2, 0.0), (0, 0, -1), (0, 1, 0), (0, -1, 0), (0, 0, 1)


def _in(side: int) -> tuple[float, float, float]:
    return (-side, 0.2, 0.0)


def idle(t: float, d: float) -> Pose:
    return Pose(
        sway=0.012 * wave(t, 0.23),
        lean=1.5 + 0.8 * wave(t, 0.3),
        nod=1.5 * wave(t, 0.21, 0.3),
        turn=3 * wave(t, 0.13),
        left=(-0.25, 0.05 + 0.01 * wave(t, 0.3), 0.52),
        right=(0.25, 0.05 - 0.01 * wave(t, 0.3), 0.52),
    )


def talk(t: float, d: float) -> Pose:
    a, b = wave(t, 0.7), wave(t, 0.53, 0.3)
    return Pose(
        lean=3 + a,
        nod=4 * wave(t, 0.9),
        turn=6 * wave(t, 0.31),
        left=(-0.24, 0.2, 0.72 + 0.05 * b),
        right=(0.25, 0.22, 0.78 + 0.07 * a),
        left_palm=(0.4, 0, 1),
        right_palm=(-0.4, 0, 1),
        left_grip=0.15,
        right_grip=0.12,
    )


def wave_hand(t: float, d: float) -> Pose:
    return Pose(
        side=-4,
        tilt=6,
        right=(0.34 + 0.07 * wave(t, 1.8), 0.1, 1.16),
        right_palm=AWAY,
        right_grip=0.03,
        left=(-0.24, 0.05, 0.52),
    )


def walk(
    t: float,
    d: float,
    *,
    pace: float = 1.5,
    stride: float = 0.17,
    lift: float = 0.09,
    bounce: float = 0.025,
    lean: float = 5,
) -> Pose:
    a = t * pace * 2 * math.pi / 2

    def foot(shift: float) -> tuple[float, float, float]:
        c = a + shift
        return (stride * math.cos(c), max(0.0, -math.sin(c)) * lift, 24 * max(0.0, -math.cos(c)))

    (lf, lz, lt), (rf, rz, rt) = foot(0), foot(math.pi)
    swing = math.cos(a)
    return Pose(
        lift=-0.03 + bounce * abs(math.sin(a)),
        lean=lean,
        twist=7 * swing,
        sway=0.02 * math.sin(a),
        side=2 * math.sin(a),
        turn=-4 * swing,
        left_foot=(-0.08, lf, lz),
        right_foot=(0.08, rf, rz),
        left_toe=lt,
        right_toe=rt,
        left=(-0.25, 0.03 - 0.17 * swing, 0.58 + 0.04 * abs(swing)),
        right=(0.25, 0.03 + 0.17 * swing, 0.58 + 0.04 * abs(swing)),
    )


def run(t: float, d: float) -> Pose:
    p = walk(t, d, pace=2.9, stride=0.25, lift=0.2, bounce=0.07, lean=14)
    s = math.cos(t * 2.9 * math.pi)
    return replace(
        p,
        left=(-0.24, 0.1 - 0.2 * s, 0.76 - 0.1 * s),
        right=(0.24, 0.1 + 0.2 * s, 0.76 + 0.1 * s),
        left_grip=0.9,
        right_grip=0.9,
    )


def cheer(t: float, d: float) -> Pose:
    hop = abs(math.sin(t * math.pi * 1.9))
    squash = max(0.0, 0.25 - hop) * 0.25
    up = hop * 0.17
    return Pose(
        lift=up - squash,
        lean=-5,
        nod=-8,
        tilt=4 * wave(t, 0.95),
        left=(-0.3, 0.06, 1.2 + 0.03 * wave(t, 3.8)),
        right=(0.3, 0.06, 1.2 - 0.03 * wave(t, 3.8)),
        left_grip=0.95,
        right_grip=0.95,
        left_palm=AWAY,
        right_palm=AWAY,
        left_foot=(-0.11, -0.04 * hop, up * 0.95),
        right_foot=(0.11, -0.04 * hop, up * 0.95),
        left_toe=30 * hop,
        right_toe=30 * hop,
    )


def shock(t: float, d: float) -> Pose:
    j = math.exp(-5 * t) * wave(t, 6)
    return Pose(
        lift=0.01,
        lean=-9 + 2 * j,
        nod=-3,
        left=(-0.28, 0.2, 1.0 + 0.02 * j),
        right=(0.28, 0.2, 1.0 - 0.02 * j),
        left_palm=(0.4, 1, 0),
        right_palm=(-0.4, 1, 0),
        left_grip=0.03,
        right_grip=0.03,
    )


def think(t: float, d: float) -> Pose:
    return Pose(
        side=3,
        tilt=8 + 2 * wave(t, 0.3),
        nod=-4,
        look_x=0.5,
        look_z=0.6,
        right=(0.1, 0.24, 0.9 + 0.008 * wave(t, 1.2)),
        right_palm=(-0.3, -1, 0.3),
        right_grip=0.75,
        left=(-0.05, 0.2, 0.68),
        left_palm=(0, -1, 0),
        left_grip=0.5,
    )


def on_hips(t: float, d: float) -> Pose:
    return Pose(
        lean=-2,
        left=HIPS_L,
        right=HIPS_R,
        left_grip=0.8,
        right_grip=0.8,
        left_elbow=(-1, -0.35, 0),
        right_elbow=(1, -0.35, 0),
        nod=2 * wave(t, 0.4),
    )


def crossed(t: float, d: float) -> Pose:
    return Pose(
        lean=-3,
        left=(0.08, 0.21, 0.73),
        right=(-0.08, 0.235, 0.77),
        left_palm=(0, -1, 0),
        right_palm=(0, -1, 0),
        left_elbow=(-1, 0.2, -0.4),
        right_elbow=(1, 0.2, -0.4),
        tilt=3 * wave(t, 0.2),
    )


def shrug(t: float, d: float) -> Pose:
    k = smooth(t / 0.3) * (1 - 0.35 * smooth((t - 0.9) / 0.4))
    return Pose(
        lift=0.01 * k,
        tilt=10 * k,
        left=(-0.34, 0.16, 0.72 + 0.1 * k),
        right=(0.34, 0.16, 0.72 + 0.1 * k),
        left_palm=UP,
        right_palm=UP,
        left_grip=0.05,
        right_grip=0.05,
    )


def nod(t: float, d: float) -> Pose:
    return replace(idle(t, d), nod=8 + 9 * wave(t, 1.5))


def shake_head(t: float, d: float) -> Pose:
    return replace(idle(t, d), turn=20 * wave(t, 1.4), nod=5)


def point(t: float, d: float, *, up: float = 0.95) -> Pose:
    return Pose(
        side=3,
        turn=12,
        right=(0.38, 0.24, up + 0.01 * wave(t, 1)),
        right_palm=DOWN,
        right_grip=0.6,
        left=HIPS_L,
        left_grip=0.7,
    )


def hold_out(t: float, d: float) -> Pose:
    return Pose(
        lean=4,
        left=(-0.12, 0.32, 0.8),
        right=(0.12, 0.32, 0.8),
        left_palm=UP,
        right_palm=UP,
        left_grip=0.3,
        right_grip=0.3,
    )


def hold_one(t: float, d: float) -> Pose:
    """Something held up in the right hand and looked at."""
    return Pose(
        nod=10,
        turn=10,
        look_z=-0.3,
        look_x=0.2,
        right=(0.15, 0.27, 0.82 + 0.006 * wave(t, 0.5)),
        right_palm=(-0.3, -0.8, 0.5),
        right_grip=0.55,
        left=(-0.22, 0.08, 0.56),
    )


def scroll(t: float, d: float) -> Pose:
    p = hold_one(t, d)
    flick = max(0.0, wave(t, 1.1))
    return replace(p, left=(0.03, 0.3, 0.84 + 0.03 * flick), left_palm=(0.6, 0.5, -0.4), left_grip=0.6)


def type_(t: float, d: float) -> Pose:
    a, b = max(0.0, wave(t, 3.4)), max(0.0, wave(t, 3.1, 0.45))
    return Pose(
        lean=13,
        nod=6,
        look_z=-0.15,
        left=(-0.12, 0.35, 0.745 + 0.022 * a),
        right=(0.12, 0.35, 0.745 + 0.022 * b),
        left_palm=DOWN,
        right_palm=DOWN,
        left_grip=0.4,
        right_grip=0.4,
    )


def work(t: float, d: float) -> Pose:
    """Both hands busy at something on a table."""
    a = wave(t, 1.6)
    return Pose(
        lean=14,
        nod=14,
        look_z=-0.4,
        left=(-0.11, 0.33, 0.75),
        right=(0.1 + 0.04 * a, 0.34, 0.78 + 0.03 * wave(t, 1.6, 0.25)),
        left_palm=(0.6, 0, -0.8),
        right_palm=(-0.6, 0, -0.8),
        left_grip=0.6,
        right_grip=0.7,
    )


def hammer(t: float, d: float) -> Pose:
    k = (t * 1.7) % 1.0
    up = smooth(k / 0.6) if k < 0.6 else 1 - smooth((k - 0.6) / 0.14)
    return Pose(
        lean=10 - 5 * up,
        nod=12,
        look_z=-0.3,
        right=(0.2, 0.3 - 0.08 * up, 0.66 + 0.4 * up),
        right_palm=(-1, 0, 0),
        right_grip=0.95,
        left=(-0.06, 0.34, 0.66),
        left_palm=DOWN,
    )


def cry(t: float, d: float) -> Pose:
    s = wave(t, 2.4) * 0.5
    return Pose(
        lift=-0.02,
        lean=12 + s,
        nod=16 + 2 * s,
        left=(-0.1, 0.25, 0.99),
        right=(0.1, 0.25, 0.99),
        left_palm=(0.2, -1, 0),
        right_palm=(-0.2, -1, 0),
        left_grip=0.5,
        right_grip=0.5,
    )


def slump(t: float, d: float) -> Pose:
    k = smooth(t / 0.7)
    return Pose(
        lift=-0.025 * k,
        lean=12 * k,
        nod=20 * k,
        look_z=-0.4,
        left=(-0.2, 0.13, 0.47),
        right=(0.2, 0.13, 0.47),
    )


def laugh(t: float, d: float) -> Pose:
    s = wave(t, 3)
    return Pose(
        lean=-6 + 2 * s,
        nod=-10 + 3 * s,
        lift=0.008 * s,
        left=(-0.09, 0.2, 0.68),
        right=(0.09, 0.2, 0.68),
        left_palm=(0, -1, 0),
        right_palm=(0, -1, 0),
    )


def facepalm(t: float, d: float) -> Pose:
    return Pose(
        lean=8,
        nod=16,
        right=(0.05, 0.27, 1.11),
        right_palm=(0, -1, 0),
        right_grip=0.12,
        left=(-0.05, 0.17, 0.72),
        left_palm=(0, -1, 0),
        lid=1.0,
    )


def stretch(t: float, d: float) -> Pose:
    return Pose(
        lift=0.015,
        lean=-8,
        nod=-12,
        side=5 * wave(t, 0.3),
        left=(-0.2, 0.0, 1.32),
        right=(0.2, 0.0, 1.32),
        left_grip=0.9,
        right_grip=0.9,
        lid=0.95,
    )


def dance(t: float, d: float) -> Pose:
    a = wave(t, 1.0)
    return Pose(
        sway=0.06 * a,
        side=-7 * a,
        tilt=8 * a,
        lift=-0.03 + 0.03 * abs(a),
        left=(-0.26, 0.15, 0.85 + 0.17 * a),
        right=(0.26, 0.15, 0.85 - 0.17 * a),
        left_grip=0.8,
        right_grip=0.8,
        left_toe=20 * max(a, 0),
        right_toe=20 * max(-a, 0),
    )


def eat(t: float, d: float) -> Pose:
    k = smooth(0.5 + 0.5 * wave(t, 0.55, -0.25))
    return Pose(
        nod=6 * k,
        right=(0.12 - 0.05 * k, 0.29, 0.76 + 0.24 * k),
        right_palm=(-0.4, -1, 0),
        right_grip=0.7,
        left=(-0.18, 0.22, 0.62),
        open=0.35 * k,
    )


def drink(t: float, d: float) -> Pose:
    k = smooth(t / 0.5)
    return Pose(nod=-10 * k, right=(0.09, 0.29, 0.75 + 0.21 * k), right_palm=(-1, -0.2, 0), right_grip=0.7)


def reach(t: float, d: float) -> Pose:
    k = smooth(t / 0.45)
    return Pose(
        lean=10 * k,
        nod=8 * k,
        right=(0.15, 0.12 + 0.3 * k, 0.66 + 0.08 * k),
        right_palm=(-0.5, 0, -0.7),
        right_grip=0.3,
    )


def pick_up(t: float, d: float) -> Pose:
    k = smooth(t / 0.4) * (1 - smooth((t - 0.65) / 0.45))
    after = smooth((t - 0.65) / 0.45)
    return Pose(
        lift=-0.17 * k,
        slide=-0.06 * k,
        lean=5 + 38 * k,
        nod=12 * k,
        right=(0.14, 0.26 + 0.04 * k, 0.72 * after + (1 - after) * (0.52 - 0.4 * k)),
        right_palm=(-0.6, 0, -0.5),
        right_grip=0.3 + 0.4 * after,
        left=(-0.2, 0.12, 0.5 - 0.1 * k),
    )


def kneel(t: float, d: float) -> Pose:
    return Pose(
        lift=-0.3,
        slide=-0.03,
        lean=12,
        nod=14,
        look_z=-0.3,
        left_foot=(-0.12, -0.27, 0.02),
        right_foot=(0.12, -0.27, 0.02),
        left_toe=62,
        right_toe=62,
        left=(-0.17, 0.24, 0.33),
        right=(0.17, 0.24, 0.33),
        left_palm=DOWN,
        right_palm=DOWN,
    )


def hide(t: float, d: float) -> Pose:
    s = wave(t, 7) * 0.004
    return Pose(
        lift=-0.14,
        lean=16,
        nod=8,
        left=(-0.12 + s, 0.25, 0.92),
        right=(0.12 + s, 0.25, 0.92),
        left_palm=(0.2, -1, 0),
        right_palm=(-0.2, -1, 0),
        left_grip=0.7,
        right_grip=0.7,
    )


def look_around(t: float, d: float) -> Pose:
    a = wave(t, 0.42)
    return replace(idle(t, d), turn=34 * a, look_x=0.6 * a)


def hug(t: float, d: float) -> Pose:
    return Pose(
        lean=8,
        tilt=10,
        left=(-0.12, 0.36, 0.82),
        right=(0.12, 0.36, 0.82),
        left_palm=(0.6, -1, 0),
        right_palm=(-0.6, -1, 0),
        lid=0.9,
    )


def sleep(t: float, d: float) -> Pose:
    return Pose(
        lift=-0.01, lean=10 + 1.5 * wave(t, 0.25), nod=24 + 3 * wave(t, 0.25), tilt=9, lid=1.0, open=0.12
    )


def shout(t: float, d: float) -> Pose:
    s = math.exp(-1.2 * t) * abs(wave(t, 0.8))
    return Pose(
        lean=13,
        nod=-6,
        left=(-0.3, 0.02, 0.6 + 0.05 * s),
        right=(0.27, 0.24, 0.74 + 0.08 * s),
        left_grip=0.95,
        right_grip=0.95,
        left_foot=(-0.13, -0.07, 0.0),
        right_foot=(0.12, 0.09, 0.0),
        open=0.75 + 0.25 * abs(wave(t, 1.4)),
        wide=0.75,
        worry=-0.9,
        brow=-0.3,
    )


def throw(t: float, d: float) -> Pose:
    """Wound up behind the head, then flung, and the arm stays out after it."""
    wind, go = smooth(t / 0.3), smooth((t - 0.32) / 0.14)
    rest = smooth((t - 1.1) / 0.5)
    swing = go * (1 - 0.6 * rest)
    return Pose(
        lean=-12 * wind + 34 * swing,
        twist=22 * wind - 40 * swing,
        slide=-0.03 * wind + 0.07 * swing,
        right=(
            0.27 + 0.05 * wind - 0.1 * swing,
            0.06 - 0.12 * wind + 0.44 * swing,
            0.5 + 0.62 * wind - 0.28 * go - 0.2 * rest,
        ),
        right_palm=(0, 1, 0),
        right_grip=0.9 - 0.8 * go,
        left=(-0.2, 0.26 * wind - 0.3 * swing, 0.72),
        left_foot=(-0.1, 0.14 * wind, 0.0),
        right_foot=(0.1, -0.12 * wind, 0.0),
        right_toe=30 * swing,
        worry=-0.7,
    )


def _flail(t: float, k: float) -> Pose:
    return Pose(
        left=(-0.34, 0.12, 1.08 + 0.1 * k * wave(t, 2.6)),
        right=(0.34, 0.12, 1.08 - 0.1 * k * wave(t, 2.4)),
        left_grip=0.02,
        right_grip=0.02,
        left_palm=AWAY,
        right_palm=AWAY,
        left_foot=(-0.16, 0.14 * k, 0.12 * k * (1 + wave(t, 2.0))),
        right_foot=(0.16, 0.22 * k, 0.12 * k * (1 - wave(t, 2.0))),
        open=0.85,
        wide=0.4,
        brow=1.0,
        lid=0.0,
    )


def fall(t: float, d: float) -> Pose:
    """Arms and legs everywhere, and then flat on their back."""
    k = min(max((t - 0.25) / 0.45, 0.0), 1.0) ** 1.6
    settle = smooth((t - 0.75) / 0.5)
    bump = math.exp(-7 * (t - 0.7)) * abs(wave(t - 0.7, 2.2)) if t > 0.7 else 0.0
    return replace(
        _flail(t, 1 - settle),
        down=-86 * k + 9 * bump,
        lean=-8 * (1 - k),
        open=0.85 - 0.6 * settle,
        brow=1 - settle,
    )


def trip(t: float, d: float) -> Pose:
    """A foot catches, the arms go out, flat on their front, and then the head comes up."""
    k = min(max((t - 0.1) / 0.46, 0.0), 1.0) ** 1.6
    up = smooth((t - 1.05) / 0.4)
    bump = math.exp(-8 * (t - 0.56)) * abs(wave(t - 0.56, 2.4)) if t > 0.56 else 0.0
    return replace(
        _flail(t, 1 - k),
        down=14 * smooth(t / 0.16) + 70 * k - 6 * bump,
        nod=-34 * up,
        left=(-0.2, 0.26, 1.18),
        right=(0.2, 0.26, 1.18),
        open=0.8 - 0.6 * up,
        brow=1 - 0.7 * up,
    )


def collapse(t: float, d: float) -> Pose:
    """The knees go first and the rest follows."""
    k, over = smooth(t / 0.45), smooth((t - 0.35) / 0.55)
    return Pose(
        lift=-0.26 * k * (1 - over),
        lean=16 * k * (1 - over),
        nod=22 * k,
        down=84 * over,
        left=(-0.2, 0.12, 0.55),
        right=(0.2, 0.12, 0.55),
        left_foot=(-0.1, -0.2 * k * (1 - over), 0.0),
        right_foot=(0.1, -0.2 * k * (1 - over), 0.0),
        left_grip=0.2,
        right_grip=0.2,
        lid=0.4 + 0.6 * over,
        open=0.15,
    )


def push(t: float, d: float) -> Pose:
    s = 0.01 * wave(t, 1.6)
    return Pose(
        lean=26,
        slide=0.03,
        left=(-0.14, 0.42 + s, 0.86),
        right=(0.14, 0.42 + s, 0.86),
        left_palm=BACK,
        right_palm=BACK,
        left_grip=0.02,
        right_grip=0.02,
        left_foot=(-0.1, 0.1, 0.0),
        right_foot=(0.1, -0.26, 0.0),
        right_toe=30,
        worry=-0.8,
    )


def pull(t: float, d: float) -> Pose:
    s = 0.02 * wave(t, 1.2)
    return Pose(
        lean=-20,
        slide=-0.06,
        left=(-0.08, 0.34 + s, 0.74),
        right=(0.08, 0.36 + s, 0.74),
        left_grip=0.95,
        right_grip=0.95,
        left_foot=(-0.12, 0.2, 0.0),
        right_foot=(0.12, -0.02, 0.0),
        worry=-0.8,
    )


def punch(t: float, d: float) -> Pose:
    wind, go = smooth(t / 0.22), smooth((t - 0.24) / 0.1) * (1 - smooth((t - 0.6) / 0.35))
    return Pose(
        lean=6 + 12 * go,
        twist=18 * wind - 40 * go,
        right=(0.2 - 0.08 * go, 0.1 + 0.36 * go, 0.86),
        left=(-0.14, 0.22, 0.86),
        left_grip=1.0,
        right_grip=1.0,
        left_foot=(-0.11, 0.12, 0.0),
        right_foot=(0.11, -0.12, 0.0),
        worry=-0.9,
    )


def kick(t: float, d: float) -> Pose:
    wind, go = smooth(t / 0.25), smooth((t - 0.27) / 0.14) * (1 - smooth((t - 0.75) / 0.35))
    back = wind * (1 - smooth((t - 0.27) / 0.1))
    return Pose(
        lean=6 * back - 14 * go,
        left=(-0.33, 0.14 * go, 0.72),
        right=(0.33, -0.14 * go, 0.72),
        right_foot=(0.1, -0.22 * back + 0.42 * go, 0.12 * back + 0.3 * go),
        right_toe=40 * back - 20 * go,
        worry=-0.6,
    )


def crawl(t: float, d: float) -> Pose:
    a = wave(t, 0.9)
    return Pose(
        lift=-0.3,
        lean=62,
        nod=-42,
        left=(-0.17, 0.42 + 0.08 * a, 0.06),
        right=(0.17, 0.42 - 0.08 * a, 0.06),
        left_palm=DOWN,
        right_palm=DOWN,
        left_grip=0.05,
        right_grip=0.05,
        left_foot=(-0.12, -0.3 - 0.05 * a, 0.02),
        right_foot=(0.12, -0.3 + 0.05 * a, 0.02),
        left_toe=62,
        right_toe=62,
    )


def pray(t: float, d: float) -> Pose:
    return Pose(
        nod=12,
        left=(-0.025, 0.27, 0.84),
        right=(0.025, 0.27, 0.84),
        left_palm=(1, 0, 0),
        right_palm=(-1, 0, 0),
        left_grip=0.02,
        right_grip=0.02,
        lid=1.0,
    )


def swim(t: float, d: float) -> Pose:
    """Flat out, in water or in the air."""
    a, k = wave(t, 0.8), wave(t, 1.9)
    return Pose(
        down=72,
        nod=-38,
        left=(-0.22, 0.2 * a, 0.98 + 0.26 * abs(a)),
        right=(0.22, -0.2 * a, 0.98 + 0.26 * abs(a)),
        left_grip=0.05,
        right_grip=0.05,
        left_foot=(-0.09, 0.1 * k, 0.02),
        right_foot=(0.09, -0.1 * k, 0.02),
        left_toe=50,
        right_toe=50,
    )


ACTS: dict[str, Act] = {
    "shout": shout, "throw": throw, "fall": fall, "trip": trip, "collapse": collapse, "push": push, "pull": pull, "punch": punch, "kick": kick,
    "crawl": crawl, "pray": pray, "swim": swim,
    "idle": idle, "talk": talk, "wave": wave_hand, "walk": walk, "run": run, "cheer": cheer, "shock": shock, "think": think,
    "hands-on-hips": on_hips, "crossed-arms": crossed, "shrug": shrug, "nod": nod, "shake-head": shake_head, "point": point,
    "point-up": lambda t, d: point(t, d, up=1.2), "hold-out": hold_out, "hold": hold_one, "scroll": scroll, "type": type_, "work": work, "hammer": hammer,
    "cry": cry, "sigh": slump, "laugh": laugh, "facepalm": facepalm, "stretch": stretch, "dance": dance, "eat": eat, "drink": drink,
    "reach": reach, "pick-up": pick_up, "kneel": kneel, "hide": hide, "look-around": look_around, "hug": hug, "sleep": sleep,
    "walk-sad": lambda t, d: replace(walk(t, d, pace=1.1, stride=0.11, lift=0.05, bounce=0.012, lean=12), nod=18),
    "march": lambda t, d: walk(t, d, pace=1.8, stride=0.15, lift=0.2, bounce=0.04, lean=0),
    "sneak": lambda t, d: replace(walk(t, d, pace=0.9, stride=0.2, lift=0.16, bounce=0.03, lean=22), lift=-0.09),
    "jump": lambda t, d: replace(cheer(t, d), left=(-0.3, 0.12, 0.85), right=(0.3, 0.12, 0.85)),
}  # fmt: skip

# The plan's other words, shown as the nearest thing a person here can do.
ALSO: dict[str, str] = {
    **dict.fromkeys(("celebrate", "clap", "flex", "star-jump", "backflip", "high-five", "thumbs-up"), "cheer"),
    **dict.fromkeys(("whisper", "count", "air-quotes", "chef-kiss", "phone-call", "listen", "beckon", "stop", "peace", "sing", "toast", "blow-kiss", "conduct", "roll-eyes", "wink"), "talk"),
    **dict.fromkeys(("read", "selfie", "photograph", "film", "check-watch", "peer", "look-down"), "hold"),
    **dict.fromkeys(("write", "stir", "chop", "sew", "knit", "paint", "wipe", "peel", "iron", "cut", "fix", "drill", "saw", "play", "pour", "press", "open", "knock", "tap", "spray", "sweep", "vacuum", "wash", "cook", "build", "unscrew", "put-down", "pet", "stroke", "decorate", "knead", "light", "roll-out", "spread", "sprinkle", "water", "whisk", "flip", "shake", "juggle"), "work"),
    **dict.fromkeys(("scratch-head", "point-self", "rub-hands", "bite-nails", "shush", "tap-foot", "rub-belly"), "think"),
    **dict.fromkeys(("give", "handshake", "carry", "lift", "catch"), "hold-out"),
    **dict.fromkeys(("take", "drop", "swing"), "reach"),
    **dict.fromkeys(("sit", "bow", "look-sad"), "sigh"),
    "faint": "collapse", "slip": "fall", "raise-hand": "wave", "salute": "wave", "meditate": "pray", "squat": "kneel", "push-up": "crawl", "work-out": "jump",
    **dict.fromkeys(("shiver", "cover-eyes", "cover-ears", "cover-mouth", "hands-on-head", "pull-hair", "bang-head", "sneeze", "cough", "hold-nose"), "hide"),
    **dict.fromkeys(("kiss", "cuddle"), "hug"),
    **dict.fromkeys(("yawn",), "stretch"),
    **dict.fromkeys(("twirl", "dab", "floss", "hula"), "dance"),
    **dict.fromkeys(("dig",), "hammer"),
    **dict.fromkeys(("brush-teeth", "shave", "make-up", "comb-hair", "dry-hair", "taste", "blow", "wipe-sweat"), "eat"),
    **dict.fromkeys(("row", "fish", "cast"), "pull"),
    **dict.fromkeys(("fly", "float"), "swim"),
    **dict.fromkeys(("look-up", "look-back"), "look-around"),
    **dict.fromkeys(("back-away", "climb", "stomp", "skip-rope"), "march"),
}  # fmt: skip

MOVING = {"walk", "run", "walk-sad", "march", "sneak"}
# Done along the way they face, so they are seen from the side.
SIDEWAYS = {"shout", "throw", "push", "pull", "punch", "kick", "crawl", "swim"}
# On the go like this, they don't get up to walk.
LOW = {"crawl", "swim"}


def called(name: str) -> str:
    """The act of these that a word of the plan's stands for."""
    return name if name in ACTS else ALSO.get(name, "idle")


def act_named(name: str) -> Act:
    return ACTS[called(name)]


@dataclass(frozen=True)
class Key:
    at: float
    act: Act
    feeling: str = "neutral"
    ease: float = 0.3
    snap: bool = False  # overshoots like a surprise, instead of easing
    change: dict[str, Any] | None = None  # laid over the act: a held head tilt, a glance


def seated(pose: Pose, seat: float) -> Pose:
    """The same pose on a seat this high: the hands come down with the hips."""
    drop = seat + 0.085 - 0.53

    def low(p: tuple[float, float, float]) -> tuple[float, float, float]:
        return (p[0], p[1], p[2] + drop)

    return replace(
        pose,
        lift=drop,
        left=low(pose.left),
        right=low(pose.right),
        left_foot=(-0.105, 0.3, 0.0),
        right_foot=(0.105, 0.3, 0.0),
        left_toe=0.0,
        right_toe=0.0,
    )


def blink(name: str, t: float) -> float:
    """How shut the eyes are because of a blink, at times that differ from person to person."""
    seed = zlib.crc32(name.encode()) % 1000 / 1000
    gap = 2.3 + seed
    k = (t + seed * gap) % gap
    return max(0.0, 1 - abs(k - 0.09) / 0.09)


def perform(name: str, keys: Sequence[Key], t: float, *, seat: float | None = None, end: float = 1e9) -> Pose:
    """How somebody stands at time t, given everything they have been told to do."""
    pose = None
    for i, key in enumerate(keys):
        if t < key.at and pose is not None:
            break
        until = keys[i + 1].at if i + 1 < len(keys) else end
        since = max(t - key.at, 0.0)
        body = key.act(since, until - key.at)
        plain = Pose()
        own = {
            n: getattr(body, n)
            for n in ("lid", "open", "look_x", "look_z")
            if getattr(body, n) != getattr(plain, n)
        }
        target = replace(face(body, key.feeling), **own)
        if seat is not None:
            target = seated(target, seat)
        if key.change:
            target = replace(target, **key.change)
        if pose is None:
            pose = target
        else:
            k = since / max(key.ease, 1e-3)
            pose = between(pose, target, spring(k) if key.snap else smooth(k))
    assert pose is not None
    shut = blink(name, t)
    if pose.lid < 0.9 and pose.brow < 0.75:
        pose = replace(pose, lid=pose.lid + (1.05 - pose.lid) * shut)
    return replace(
        pose, lean=pose.lean + 0.6 * wave(t, 0.33), turn=pose.turn + 1.0 * wave(t, 0.19), lift=pose.lift
    )
