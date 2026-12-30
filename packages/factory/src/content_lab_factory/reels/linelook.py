"""How words and line drawings look: the ground, colours, lettering, lines and movement.

Glowing lines (neon.py) was made by hand from one reel Mahi sent. The same engine can look like a
whiteboard, a notebook, a poster or plain moving type, once everything about its looks is a choice
instead of a constant. A look is those choices. GLOWING, with nothing chosen, is Glowing lines
exactly as it was. styles made from an uploaded reel (studio/copycat.py) are looks with other choices.

Sizes are worked out here once and sent along, so the layout in Python and the drawing in Neon.tsx
can't disagree about them.
"""

from __future__ import annotations

import re
from typing import Any

GROUNDS = ["glow", "flat", "fade", "paper", "grid", "dots"]
LINES = ["glow", "clean", "sketch", "marker"]
ARRIVES = ["rise", "pop", "fade", "slide", "type", "cut"]
MARKS = ["none", "box", "underline", "highlight"]
CAPS = ["none", "big", "all"]
EDGES = ["none", "outline", "shadow"]
LEAVES = ["blur", "fade", "cut"]
ALIGNS = ["left", "center"]
PLACES = ["mix", "top", "bottom"]
DRAWS = ["always", "some", "never"]
FILLS = ["none", "tint"]

CHOICES: dict[str, list[str]] = {
    "ground": GROUNDS, "line": LINES, "fill": FILLS, "arrive": ARRIVES, "mark": MARKS, "caps": CAPS,
    "edge": EDGES, "leave": LEAVES, "align": ALIGNS, "words": PLACES, "drawings": DRAWS,
}  # fmt: skip

GLOWING: dict[str, Any] = {
    "ground": "glow", "line": "glow", "fill": "none", "arrive": "rise", "mark": "none", "caps": "none",
    "edge": "none", "leave": "blur", "align": "left", "words": "mix", "drawings": "always",
    "back": "#030304", "back2": "#13121b", "ink": "#ffffff", "accent": "#ff2a45",
    "font": "inter", "big_font": "inter", "soft_font": "instrument-serif-italic",
    "thick": 1.0, "size": 1.0, "big": 1.0, "tilt": True,
}  # fmt: skip

#: How wide a letter of each font is on average, as a part of its size: small letters, capitals.
WIDTHS: dict[str, tuple[float, float]] = {
    "anton": (0.41, 0.41), "bebas": (0.34, 0.34), "archivo-black": (0.56, 0.67), "space-grotesk": (0.5, 0.54), "dm-serif": (0.45, 0.53), "dm-serif-italic": (0.43, 0.53),
    "playfair": (0.45, 0.57), "playfair-italic": (0.42, 0.58), "fraunces": (0.51, 0.65), "fraunces-italic": (0.51, 0.62), "instrument-serif": (0.34, 0.42), "instrument-serif-italic": (0.36, 0.42),
    "bricolage": (0.45, 0.52), "syne": (0.44, 0.55), "unbounded": (0.61, 0.72), "rubik-mono": (0.85, 0.85), "bungee": (0.61, 0.61), "permanent-marker": (0.51, 0.61), "caveat": (0.34, 0.46),
    "shrikhand": (0.53, 0.62), "righteous": (0.48, 0.56), "monoton": (0.61, 0.65), "press-start": (1.0, 1.0), "vt323": (0.4, 0.4), "space-mono": (0.61, 0.61), "space-mono-bold": (0.61, 0.61),
    "oswald": (0.37, 0.43), "abril": (0.46, 0.58), "bangers": (0.36, 0.36), "luckiest-guy": (0.51, 0.5), "major-mono": (0.74, 0.74), "big-shoulders": (0.25, 0.25), "cormorant": (0.39, 0.55),
    "cormorant-italic": (0.35, 0.5), "gloock": (0.47, 0.6), "special-elite": (0.52, 0.54), "black-ops": (0.55, 0.61), "teko": (0.27, 0.3), "barlow-condensed": (0.38, 0.42),
    "climate-crisis": (0.7, 0.83), "dm-sans": (0.48, 0.55), "manrope": (0.45, 0.52), "rubik": (0.46, 0.54), "archivo": (0.46, 0.59), "lobster": (0.39, 0.51), "pacifico": (0.41, 0.68),
    "yellowtail": (0.33, 0.55), "chakra-petch": (0.49, 0.56), "silkscreen": (0.67, 0.67), "ultra": (0.63, 0.72), "alfa-slab": (0.54, 0.68), "poppins": (0.52, 0.57), "poppins-black": (0.52, 0.58),
    "rock-salt": (0.61, 0.77), "kalam": (0.44, 0.55), "inter": (0.48, 0.59), "sixtyfour": (1.0, 1.0),
}  # fmt: skip

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_COLOURS = ("back", "back2", "ink", "accent")
_FONTS = ("font", "big_font", "soft_font")


def _light(colour: str) -> float:
    """Relative luminance, 0 to 1."""

    parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((_light(a), _light(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def blend(a: str, b: str, p: float) -> str:
    """``p`` of the way from one colour to the other."""

    return "#" + "".join(
        f"{round(int(a[i : i + 2], 16) * (1 - p) + int(b[i : i + 2], 16) * p):02x}" for i in (1, 3, 5)
    )


def _readable(colour: str, ground: str, least: float) -> str:
    """The colour, moved towards black or white until it can be read on the ground."""

    towards = max(("#ffffff", "#000000"), key=lambda c: contrast(c, ground))
    for step in range(11):
        tried = blend(colour, towards, step / 10)
        if contrast(tried, ground) >= least:
            return tried
    return towards


def clean(raw: dict[str, Any] | None) -> dict[str, Any]:
    """A look with every choice filled in, that can always be read."""

    raw = {k: v for k, v in (raw or {}).items() if v is not None}
    out = dict(GLOWING)
    for k, allowed in CHOICES.items():
        if raw.get(k) in allowed:
            out[k] = raw[k]
    for k in _COLOURS:
        if _HEX.match(str(raw.get(k) or "")):
            out[k] = str(raw[k]).lower()
    for k in _FONTS:
        if raw.get(k) in WIDTHS:
            out[k] = raw[k]
    for k, low, high in (("thick", 0.6, 2.2), ("size", 0.8, 1.35), ("big", 0.6, 1.4)):
        try:
            out[k] = round(min(high, max(low, float(raw.get(k, 1.0)))), 2)
        except (TypeError, ValueError):
            out[k] = 1.0
    out["tilt"] = bool(raw.get("tilt", True))
    if "back2" not in raw and "back" in raw:
        out["back2"] = out["back"]
    # Words cross the whole ground, so the harder of its two colours decides.
    middle = blend(out["back"], out["back2"], 0.5)
    if contrast(out["back"], out["back2"]) > 4:
        out["back2"] = middle = blend(out["back"], out["back2"], 0.3)
    if out["line"] == "glow" and not is_dark(out):
        out["line"] = "clean"  # nothing glows on paper
    out["ink"] = _readable(out["ink"], middle, 7.0)
    out["accent"] = _readable(out["accent"], middle, 3.0)
    return out


def is_dark(look: dict[str, Any]) -> bool:
    return _light(look["back"]) < 0.2


#: Glowing lines measured by hand: size, line height, letter width. The font's own width scales the last.
_BASE = {"plain": (64, 1.28, 0.51), "big": (136, 1.08, 0.56), "serif": (156, 1.02, 0.39)}
_FONT_OF = {"plain": "font", "big": "big_font", "serif": "soft_font"}
_WEIGHT = {"plain": 500, "big": 800, "serif": 400}
_TRACKING = {"plain": "-0.025em", "big": "-0.055em", "serif": "-0.02em"}


def types(look: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Size, height and average letter width of each kind of word."""

    out = {}
    for kind, (size, high, wide) in _BASE.items():
        font = look[_FONT_OF[kind]]
        usual = GLOWING[_FONT_OF[kind]]
        caps = look["caps"] == "all" or (look["caps"] == "big" and kind != "plain")
        w = WIDTHS[font][caps] / WIDTHS[usual][0]
        # A wide font is set smaller and a narrow one bigger: as much on a line, as heavy to look at.
        fit = min(1.35, max(0.6, w**-0.7))
        px = round(size * fit * look["size"] * (1.0 if kind == "plain" else look["big"]))
        same = font == usual and not caps
        out[kind] = {
            "size": px,
            "high": high if same else max(high, 1.2),
            "wide": round(wide * w, 3),
            "font": font,
            "weight": _WEIGHT[kind],
            "tracking": _TRACKING[kind] if same else "0em" if caps else "-0.02em",
            "caps": caps,
        }
    return out


def for_drawing(look: dict[str, Any]) -> dict[str, Any]:
    """The look as Neon.tsx gets it: with sizes, and the in-between colours worked out."""

    ground = blend(look["back"], look["back2"], 0.5)
    glowing = all(look[k] == GLOWING[k] for k in _COLOURS)
    return {
        **{k: look[k] for k in (*CHOICES, *_COLOURS, "thick", "tilt")},
        "quiet": "#8d8d96" if glowing else _readable(blend(look["ink"], ground, 0.42), ground, 3.2),
        "faint": "#55555e" if glowing else blend(look["ink"], ground, 0.66),
        "sheet": "#0c0b10" if glowing else blend(look["back"], look["ink"], 0.035),
        "types": types(look),
    }


def in_words(look: dict[str, Any]) -> str:
    """What the planner of the pictures is told it looks like."""

    lines = {"glow": "glowing line drawings", "clean": "clean line drawings", "sketch": "hand-sketched line drawings", "marker": "thick marker drawings"}[look["line"]]  # fmt: skip
    ground = "a dark" if is_dark(look) else "a light"
    return f"big moving words and {lines} on {ground} background, with one accent colour"
