"""How finely an animation reel is drawn.

The level is picked before a reel is made and only used once, when the finished design is drawn
as a movie. The idea, script, scenes, movement, voice, words, sounds and timing are settled
before that and never hear about it. Every level is drawn by this computer from the same design,
so none costs more than another: what grows is the time drawing takes.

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

# Not built. Google's Gemini Omni 1.2 Flash redraws a finished video for about $0.07 a second at
# 720p (ai.google.dev pricing, checked 2026-12-24), so an 18-second reel is about £1: ten times
# the per-reel limit, and it may change what is drawn. Shown so the price can be compared.
FILMED = {
    "id": "filmed",
    "name": "AI-filmed 3D",
    "look": "An AI video model redraws the reel like a cinema cartoon. It may change details.",
    "typical_gbp": 1.0,
}


def known(level: object) -> str:
    """The level asked for, or standard when it isn't one."""

    return level if isinstance(level, str) and level in LEVELS else STANDARD
