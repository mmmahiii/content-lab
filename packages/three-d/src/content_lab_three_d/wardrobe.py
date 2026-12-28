"""Hats and whatever else people wear, by the names the app's plans use.

Hats are shaped round the middle of the head; the rest hangs on the chest.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np

from .paint import mix
from .shapes import Shape, ball, hoop, join, loft, moved, slab, smooth_path, tube, turned

Worn = tuple[str, Shape, str, str]  # part, shape, colour, kind

BRIM = 0.335  # a hat's opening: outside the head and ordinary hair


def _cone(high: float, wide: float, at: float, *, bend: float = 0.0) -> Shape:
    rows, a = [], np.arange(40) * 2 * math.pi / 40
    for k in np.linspace(0, 1, 16):
        r = wide * (1 - k) ** 0.9 + 0.012
        rows.append(
            np.stack(
                [
                    r * np.cos(a) + bend * k**2.2,
                    r * 0.95 * np.sin(a) + 0.02,
                    np.full(40, at + high * k - abs(bend) * 0.5 * k**3),
                ],
                axis=-1,
            )
        )
    return loft(rows)


def _brim(wide: float, at: float, *, up: float = 0.0, curl: float = 0.0, inner: float = 0.22) -> Shape:
    """A flat ring round the head. `curl` lifts its sides, as on a cowboy hat."""
    a = np.arange(56) * 2 * math.pi / 56
    rows = []
    for r, dz in (
        (inner, 0.0),
        (wide - 0.012, up),
        (wide, up + 0.008),
        (wide - 0.012, up + 0.018),
        (inner, 0.018),
    ):
        lift = curl * np.cos(a) ** 2 * ((r - inner) / (wide - inner)) ** 2
        rows.append(np.stack([r * np.cos(a), r * 0.95 * np.sin(a), at + dz + lift], axis=-1))
    return loft(rows, caps=False)


def _dome(wide: float, high: float, at: float) -> Shape:
    return turned(
        [
            (wide, at),
            (wide * 1.01, at + 0.02),
            *[(wide * math.cos(b), at + 0.02 + high * math.sin(b)) for b in np.linspace(0.1, 1.45, 9)],
            (0.0, at + 0.02 + high),
        ]
    )


def _star(size: float, at: tuple[float, float, float]) -> Shape:
    a = np.arange(10) * math.pi / 5 + math.pi / 2
    r = np.where(np.arange(10) % 2, size * 0.45, size)
    ring = lambda y, k: np.stack(
        [at[0] + r * k * np.cos(a), np.full(10, at[1] + y), at[2] + r * k * np.sin(a)], axis=-1
    )
    return loft([ring(-0.012, 0.85), ring(0, 1), ring(0.012, 0.85)])


def _party(c: str) -> list[Worn]:
    dots = [
        ball(
            0.02,
            (0.2 * (1 - k) * math.sin(b), -0.21 * (1 - k) * math.cos(b), 0.25 + 0.38 * k),
            rows=8,
            around=12,
        )
        for k, b in ((0.1, 0.5), (0.2, -0.4), (0.38, 0.35), (0.5, -0.5), (0.68, 0.2))
    ]
    return [
        ("hat", _cone(0.38, 0.2, 0.24), c, "plain"),
        ("hat dots", join(*dots), "#fff3d6", "plain"),
        ("hat top", ball(0.045, (0, 0.02, 0.63)), "#fff3d6", "cloth"),
    ]


def _wizard(c: str) -> list[Worn]:
    stars = [
        _star(0.045, (x, y, z)) for x, y, z in ((-0.1, -0.235, 0.33), (0.11, -0.19, 0.44), (0.0, -0.17, 0.53))
    ]
    return [
        ("hat", join(_cone(0.62, 0.29, 0.17, bend=0.14), _brim(0.46, 0.165)), c, "cloth"),
        ("hat stars", join(*stars), "#f5c542", "metal"),
    ]


def _witch(c: str) -> list[Worn]:
    band = hoop(0.283, 0.024, (0, 0.012, 0.215))
    return [
        ("hat", join(_cone(0.58, 0.28, 0.17, bend=0.2), _brim(0.5, 0.165)), "#2c2438", "cloth"),
        ("hat band", band, c, "cloth"),
        (
            "hat buckle",
            moved(slab((0.08, 0.016, 0.065), corner=0.007), (0, -0.29, 0.215)),
            "#f5c542",
            "metal",
        ),
    ]


def _santa(c: str) -> list[Worn]:
    return [
        ("hat", _cone(0.44, 0.31, 0.16, bend=0.26), "#d3303a", "cloth"),
        ("hat trim", hoop(0.31, 0.05, (0, 0.005, 0.18)), "#fbf6ee", "cloth"),
        ("hat top", ball(0.06, (0.27, 0.02, 0.46)), "#fbf6ee", "cloth"),
    ]


def _top(c: str) -> list[Worn]:
    body = turned([(0.0, 0.17), (0.245, 0.17), (0.235, 0.3), (0.262, 0.56), (0.255, 0.575), (0.0, 0.575)])
    return [
        ("hat", join(body, _brim(0.4, 0.165, curl=0.03)), "#22222c", "cloth"),
        ("hat band", hoop(0.246, 0.02, (0, 0, 0.215)), c, "cloth"),
    ]


def _cowboy(c: str) -> list[Worn]:
    return [
        ("hat", join(_dome(0.275, 0.25, 0.15), _brim(0.5, 0.15, curl=0.13)), "#a9713f", "cloth"),
        ("hat band", hoop(0.28, 0.018, (0, 0, 0.19)), "#5b3a20", "cloth"),
    ]


def _crown(c: str) -> list[Worn]:
    a = np.arange(60) * 2 * math.pi / 60
    tip = 0.075 * np.abs(((a / (2 * math.pi) * 6) % 1) - 0.5) * 2
    ring = lambda r, z: np.stack([r * np.cos(a), r * 0.95 * np.sin(a), z], axis=-1)
    band = loft(
        [
            ring(0.265, np.full(60, 0.2)),
            ring(0.275, np.full(60, 0.2)),
            ring(0.292, 0.31 + tip),
            ring(0.28, 0.312 + tip),
        ],
        caps=False,
    )
    gems = [
        ball(0.021, (0.283 * math.sin(b), -0.27 * math.cos(b), 0.25), rows=10, around=14)
        for b in np.arange(6) * math.pi / 3
    ]
    return [("hat", band, "#f3bb35", "metal"), ("hat gems", join(*gems), "#d9365e", "gloss")]


def _graduate(c: str) -> list[Worn]:
    tassel = tube(
        smooth_path([(0, 0, 0.325), (0.26, -0.24, 0.325), (0.29, -0.27, 0.27), (0.29, -0.27, 0.16)], 5),
        0.008,
        around=8,
    )
    return [
        (
            "hat",
            join(
                _dome(0.31, 0.12, 0.16),
                moved(slab((0.62, 0.62, 0.022), corner=0.006), (0, 0, 0.31), (0, 0, 45)),
            ),
            "#20242f",
            "cloth",
        ),
        ("hat tassel", join(tassel, ball((0.02, 0.02, 0.045), (0.29, -0.27, 0.14))), "#f3bb35", "cloth"),
    ]


def _hard(c: str) -> list[Worn]:
    return [
        (
            "hat",
            join(
                _dome(BRIM, 0.26, 0.1),
                _brim(0.39, 0.1),
                tube(
                    [
                        (0, 0.32 * math.sin(b), 0.13 + 0.275 * math.cos(b))
                        for b in np.linspace(-1.35, 1.35, 20)
                    ],
                    0.024,
                ),
            ),
            "#f6b92c",
            "plastic",
        )
    ]


def _helmet(c: str) -> list[Worn]:
    # Open at the front: a shell round the back and top, with a padded rim round the face.
    a = np.linspace(-2.05, 2.05, 48)
    rows = [
        np.stack(
            [
                0.4 * math.cos(b) * np.sin(a),
                0.385 * math.cos(b) * np.cos(a) + 0.02,
                np.full(48, 0.4 * math.sin(b)),
            ],
            axis=-1,
        )
        for b in np.linspace(-0.75, 1.5, 22)
    ]
    inside = [r * 0.955 for r in reversed(rows)]
    shell = loft([*rows, *inside], closed=False)
    rim = [
        (
            0.4 * math.cos(b) * math.sin(s * 2.05),
            0.385 * math.cos(b) * math.cos(2.05) + 0.02,
            0.4 * math.sin(b),
        )
        for s, bs in ((-1, np.linspace(-0.75, 1.5, 16)), (1, np.linspace(1.5, -0.75, 16)))
        for b in bs
    ]
    return [
        ("hat", shell, "#f2f3f6", "gloss"),
        ("hat rim", tube([*rim, rim[0]], 0.022, around=10), c, "plastic"),
    ]


def _detective(c: str) -> list[Worn]:
    return [
        ("hat", join(_dome(0.295, 0.24, 0.14), _brim(0.42, 0.15, up=-0.02)), "#8d6b4a", "cloth"),
        ("hat band", hoop(0.292, 0.02, (0, 0, 0.195)), "#4a3524", "cloth"),
    ]


def _sun(c: str) -> list[Worn]:
    return [
        ("hat", join(_dome(0.31, 0.24, 0.14), _brim(0.54, 0.15, up=-0.06)), "#ecd08f", "cloth"),
        ("hat band", hoop(0.312, 0.024, (0, 0, 0.19)), c, "cloth"),
    ]


def _pirate(c: str) -> list[Worn]:
    a = np.linspace(-1, 1, 25)
    face = lambda y: np.concatenate(
        [
            np.stack([0.46 * a, np.full(25, y), 0.2 + 0.05 * a**2], axis=-1),
            np.stack([-0.46 * a, np.full(25, y), 0.27 + 0.25 * (1 - np.abs(a) ** 1.7)], axis=-1),
        ]
    )
    skull = join(
        ball((0.05, 0.02, 0.047), (0, -0.3, 0.38)), slab((0.05, 0.03, 0.035), (0, -0.3, 0.335), corner=0.008)
    )
    return [
        ("hat", join(loft([face(-0.29), face(-0.26)]), _dome(0.3, 0.17, 0.17)), "#24222c", "cloth"),
        ("hat badge", skull, "#fbf6ee", "plain"),
    ]


def _band(c: str) -> list[Worn]:
    return [("hat", hoop(0.318, 0.03, (0, 0.01, 0.15)), c, "cloth")]


def _halo(c: str) -> list[Worn]:
    return [("hat", hoop(0.2, 0.02, (0, 0, 0.53)), "#ffd75c", "metal")]


def _horns(c: str) -> list[Worn]:
    return [
        (
            "hat",
            join(
                *[
                    tube(
                        smooth_path(
                            [(s * 0.15, -0.05, 0.25), (s * 0.24, -0.07, 0.38), (s * 0.2, -0.08, 0.52)], 6
                        ),
                        list(np.linspace(0.05, 0.008, 13)),
                    )
                    for s in (-1, 1)
                ]
            ),
            "#c4343c",
            "gloss",
        )
    ]


def _ears(c: str) -> list[Worn]:
    ear = lambda s, k, y: moved(
        turned([(0.09 * k, 0), (0.06 * k, 0.09 * k), (0.012, 0.17 * k), (0, 0.175 * k)]),
        (s * 0.19, y, 0.265),
        (0, s * 20, 0),
        (1, 0.5, 1),
    )
    return [
        ("hat", join(*[ear(s, 1.0, 0) for s in (-1, 1)]), "#33303c", "cloth"),
        ("hat inside", join(*[ear(s, 0.68, -0.03) for s in (-1, 1)]), "#f2a1b5", "cloth"),
    ]


def _bow(c: str) -> list[Worn]:
    return [
        (
            "hat",
            join(
                *[
                    ball((0.09, 0.04, 0.065), (0.17 + s * 0.085, -0.12, 0.315), rows=12, around=18)
                    for s in (-1, 1)
                ],
                ball(0.034, (0.17, -0.15, 0.315), rows=10, around=14),
            ),
            c,
            "cloth",
        )
    ]


def _flowers(c: str) -> list[Worn]:
    spots = [(0.325 * math.sin(b), -0.31 * math.cos(b), 0.2) for b in np.arange(11) * 2 * math.pi / 11]
    petals = [
        ball(
            (0.03, 0.03, 0.03),
            (x * 1.02 + 0.034 * math.cos(q), y * 1.02, z + 0.034 * math.sin(q)),
            rows=8,
            around=12,
        )
        for x, y, z in spots
        for q in np.arange(5) * 2 * math.pi / 5
    ]
    return [
        ("hat", hoop(0.318, 0.014, (0, 0, 0.2)), "#5c9b58", "leaf"),
        ("hat petals", join(*petals), "#f48fb1", "plain"),
        (
            "hat hearts",
            join(*[ball(0.024, (x * 1.09, y * 1.09, z), rows=8, around=12) for x, y, z in spots]),
            "#ffd75c",
            "plain",
        ),
    ]


def _mask(c: str) -> list[Worn]:
    a = np.linspace(-1.15, 1.15, 30)
    band = lambda r, z: np.stack([r * np.sin(a), -r * 0.95 * np.cos(a), np.full(30, z)], axis=-1)
    return [
        (
            "hat",
            loft(
                [
                    band(0.29, -0.05),
                    band(0.335, -0.035),
                    band(0.345, 0.03),
                    band(0.335, 0.1),
                    band(0.29, 0.115),
                ],
                closed=False,
            ),
            c,
            "cloth",
        )
    ]


def _earrings(c: str) -> list[Worn]:
    return [
        (
            "jewels",
            join(*[ball(0.024, (s * 0.31, -0.02, -0.13), rows=10, around=14) for s in (-1, 1)]),
            "#f3bb35",
            "metal",
        )
    ]


HATS: dict[str, Callable[[str], list[Worn]]] = {
    "party-hat": _party, "wizard-hat": _wizard, "witch-hat": _witch, "santa-hat": _santa, "top-hat": _top, "cowboy-hat": _cowboy, "crown": _crown,
    "graduation-cap": _graduate, "hard-hat": _hard, "helmet": _helmet, "detective-hat": _detective, "sun-hat": _sun, "pirate-hat": _pirate,
    "headband": _band, "halo": _halo, "horns": _horns, "cat-ears": _ears, "bow": _bow, "flower-crown": _flowers, "eye-mask": _mask, "earrings": _earrings,
}  # fmt: skip


def on_the_body(accessory: str, accent: str) -> list[Worn]:
    """Things hung on the chest: x across, y back, z up from the hips to the neck at 0.42."""
    if accessory == "scarf":
        tail = tube(
            smooth_path([(0.06, -0.12, 0.39), (0.08, -0.175, 0.3), (0.075, -0.185, 0.16)], 6),
            0.036,
            around=12,
        )
        return [("scarf", join(hoop(0.105, 0.045, (0, 0, 0.405)), tail), accent, "knit")]
    if accessory == "medal":
        ribbon = tube(
            smooth_path([(-0.08, -0.08, 0.38), (0, -0.175, 0.23), (0.08, -0.08, 0.38)], 8), 0.012, around=8
        )
        return [
            ("ribbon", ribbon, "#2f5fb3", "cloth"),
            (
                "medal",
                moved(
                    turned([(0, 0), (0.05, 0), (0.052, 0.008), (0.05, 0.016), (0, 0.016)]),
                    (0, -0.175, 0.2),
                    (90, 0, 0),
                ),
                "#f3bb35",
                "metal",
            ),
        ]
    if accessory == "backpack":
        straps = [
            tube(
                smooth_path(
                    [
                        (s * 0.1, 0.1, 0.4),
                        (s * 0.12, -0.08, 0.39),
                        (s * 0.13, -0.165, 0.22),
                        (s * 0.17, -0.02, 0.08),
                    ],
                    7,
                ),
                0.02,
                around=10,
            )
            for s in (-1, 1)
        ]
        return [
            (
                "pack",
                join(moved(slab((0.32, 0.17, 0.36), corner=0.07), (0, 0.23, 0.22)), *straps),
                accent,
                "cloth",
            ),
            (
                "pack pocket",
                moved(slab((0.22, 0.06, 0.15), corner=0.028), (0, 0.32, 0.14)),
                mix(accent, "#000000", 0.18),
                "cloth",
            ),
        ]
    return []


def cape(sway: float) -> Shape:
    """A cape from the shoulders to the shins, moving a little."""
    rows, a = [], np.linspace(-1, 1, 41)
    for k in np.linspace(0, 1, 18):
        wide = 0.15 + 0.24 * k**0.8
        fold = 0.02 * k * np.cos(a * 11)
        rows.append(
            np.stack(
                [
                    wide * a,
                    0.1 + 0.16 * k + fold - 0.1 * a**2 * (1 - k * 0.5) + 0.05 * k * sway,
                    np.full(41, 0.4 - 0.76 * k),
                ],
                axis=-1,
            )
        )
    return loft([*rows, *[r + (0, 0.008, 0) for r in reversed(rows)]], closed=False)


def spare(outfit: str) -> dict[str, Any]:
    """Outfits that are another one in other colours: what to change in the look."""
    return {
        "spacesuit": {"outfit": "turtleneck", "top": "#eef0f4", "bottom": "#e4e7ee", "shoes": "#c9ced9"},
        "chef": {"outfit": "chef", "top": "#f7f4ee"},
        "tuxedo": {"outfit": "tuxedo", "top": "#1f212b", "bottom": "#1f212b", "accent": "#1a1a22"},
        "armour": {"outfit": "turtleneck", "top": "#aab4c2", "bottom": "#8d97a6"},
        "ninja": {"outfit": "turtleneck", "top": "#23242e", "bottom": "#23242e", "shoes": "#15161c"},
        "hi-vis": {"outfit": "vest", "top": "#f2e13a"},
        "lab-coat": {"outfit": "lab-coat", "top": "#f4f5f7"},
        "uniform": {"outfit": "shirt"},
        "pyjamas": {"outfit": "shirt"},
    }.get(outfit, {})


__all__ = ["HATS", "Worn", "cape", "on_the_body", "spare"]
