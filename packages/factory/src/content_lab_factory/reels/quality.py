"""How finely an animation reel is drawn.

The level is picked before a reel is made and used when the finished design is drawn as a movie.
Whoever writes, judges or designs the reel is never told of it. All but the AI-filmed one are drawn
by this computer, which is free: what grows is the time it takes. The two cheapest 3D levels also
have cheaper AI do the writing (THRIFT), so that they cost less money too.

packages/reel-templates/src/designed/light/quality.ts holds what each level looks like.
"""

from __future__ import annotations

from typing import Any

STANDARD = "standard"

# extra_minutes: how much longer a reel takes to draw than at the standard level, until reels of
# that level have been timed (history.minutes_each). From two real reels on the laptop's graphics
# chip, 2026-12-24, while it was in use: 1.3 to 2 times as long for better, 1.5 to 2 for best and
# 1.1 to 1.2 for 3d, where standard takes two to two and a half minutes. Rounded up.
LEVELS: dict[str, dict[str, Any]] = {
    STANDARD: {"name": "Standard", "look": "Flat drawing, as it is today.", "extra_minutes": 0},
    "better": {
        "name": "Better",
        "look": "The same drawing with light on it: rounded shading and real shadows.",
        "extra_minutes": 1,
    },
    "best": {
        "name": "Much better",
        "look": "Lit like a film: deep shadows, glowing edges and a softly blurred background.",
        "extra_minutes": 2,
    },
    "3d": {
        "name": "3D look",
        "look": "No outlines. People and things look moulded, like clay models under a lamp.",
        "extra_minutes": 1,
    },
}

# Filmed by a video model instead of drawn (reels/film.py). The only level that costs more: about
# $0.07 a second of film. Two real reels (17 and 18 s) come to 18 and 22 s of film, about £1.00 and
# £1.20, until filmed reels have been made to go by.
FILMED = "filmed"
FILM_TYPICAL_GBP = 1.10
LEVELS[FILMED] = {
    "name": "AI-filmed 3D",
    "look": "An AI video model films each scene like a cinema cartoon. Faces, small movements and"
    " props can differ a little from the drawing.",
    "extra_minutes": 5,  # not timed yet: a few minutes of filming, three scenes at a time
}

# Built and drawn in Blender by this computer (reels/modelled.py). Blender is free; the first reel
# also fetches it. Each step up changes what is seen: more shape, then a sharper and smoother
# picture, then real light. The minutes are for 30 s of reel, from a 13 s one timed at every level on
# the laptop, 2026-12-28 (0.7, 1.1, 4.7 and 23 minutes).
ROUGH, QUICK, GOOD, MODELLED = "modelled-rough", "modelled-quick", "modelled-good", "modelled"
LEVELS |= {
    ROUGH: {
        "name": "Terrible 3D",
        "look": "Like a very old handheld game: big pixels, hardly any shapes, and it shakes. The"
        " cheapest AI writes the story too.",
        "extra_minutes": 2,
    },
    QUICK: {
        "name": "Blocky 3D",
        "look": "Like somebody's first try in Blender: everything is cut from flat, hard-edged"
        " pieces and moves in jerks.",
        "extra_minutes": 3,
    },
    GOOD: {
        "name": "Plastic 3D",
        "look": "Round, shiny plastic toys with hard shadows, like an early computer cartoon.",
        "extra_minutes": 11,
    },
    MODELLED: {
        "name": "Best 3D",
        "look": "Real light, soft shadows and smooth movement, like a toy cartoon film.",
        "extra_minutes": 52,
    },
}
BUILT = {ROUGH, QUICK, GOOD, MODELLED}

# Levels whose scenes arrive as finished clips, with the 3D look as the way back when they can't.
CLIPS = {FILMED} | BUILT


# The money goes on the strong AI that picks the idea and writes the script, not on the drawing. The
# cheap levels do with less of it: "all" has the cheapest AI do everything, "some" keeps the strong
# one for writing the script once. Voices and checks are the same at every level.
THRIFT = {ROUGH: "all", QUICK: "some"}
# What such a reel should cost, until some have been made. Worked out from the size of each request.
THRIFTY_GBP = {ROUGH: 0.03, QUICK: 0.065}


def known(level: object) -> str:
    """The level asked for, or standard when it isn't one."""

    return level if isinstance(level, str) and level in LEVELS else STANDARD


def thrift(brief: dict[str, Any]) -> str:
    """How much of the strong model a reel asked for like this does without."""

    return THRIFT.get(known(brief.get("quality")), "") if brief.get("kind") == "animation" else ""
