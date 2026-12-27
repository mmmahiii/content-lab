"""How finely an animation reel is drawn.

The level is picked before a reel is made and only used once, when the finished design is drawn
as a movie. The idea, script, scenes, movement, voice, words, sounds and timing are settled
before that and never hear about it. All but the AI-filmed one are drawn by this computer from
the same design, so none of those costs more than another: what grows is the time it takes.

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

# Built and drawn in Blender by this computer (reels/modelled.py). All free: they differ in how long
# each picture is worked on. The first one also fetches Blender, which is free too. The minutes are
# for 30 s, from a whole 13 s test reel at each level on the laptop, 2026-12-27.
ROUGH, QUICK, GOOD, MODELLED = "modelled-rough", "modelled-quick", "modelled-good", "modelled"
LEVELS |= {
    ROUGH: {
        "name": "Rough 3D",
        "look": "Like somebody's first try in Blender: plain plastic colours and hard shadows.",
        "extra_minutes": 4,
    },
    QUICK: {
        "name": "Simple 3D",
        "look": "Modelled people and places with real light, a little soft and choppy.",
        "extra_minutes": 7,
    },
    GOOD: {
        "name": "Good 3D",
        "look": "The same with smoother movement and a sharper picture.",
        "extra_minutes": 21,
    },
    MODELLED: {
        "name": "Best 3D",
        "look": "The finest detail, like a toy cartoon film. By far the slowest: best left to run"
        " overnight.",
        "extra_minutes": 100,
    },
}
BUILT = {ROUGH, QUICK, GOOD, MODELLED}

# Levels whose scenes arrive as finished clips, with the 3D look as the way back when they can't.
CLIPS = {FILMED} | BUILT


def known(level: object) -> str:
    """The level asked for, or standard when it isn't one."""

    return level if isinstance(level, str) and level in LEVELS else STANDARD
