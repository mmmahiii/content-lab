"""Each reel's own colour system, and the final pass that keeps every reel readable.

A reel gets one theme (a curated palette with roles) chosen per reel, avoiding the page's
recent themes. After the design is policed, ``harmonise`` makes the whole reel follow that
theme and its type system:

- every colour in the design snaps to the theme (skin and hair excepted), so a reel reads as
  one designed piece instead of a mix of whatever colours each scene picked;
- every piece of text is checked against what is really behind it (its plate, the gradient
  stops, the pattern, the drawn world) and gets the theme colour that reads best, or a plate
  when nothing in the theme reads well enough;
- highlighted words keep dark-on-light or light-on-dark contrast inside their highlight;
- stickers and decorative shapes never sit on top of words: they move to free space, shrink
  or go, and always draw underneath the words;
- the reel uses one display face and one text face.
"""

from __future__ import annotations

import hashlib
import math
import random
from typing import Any

from content_lab_factory.reels import staging

# name: (bg, surface, ink, accent, accent2, pop)
THEMES: dict[str, tuple[str, str, str, str, str, str]] = {
    "riso pink & teal": ("#f7efe5", "#f2c6d0", "#1f1d2b", "#ff4f7b", "#00a6a6", "#ffd23f"),
    "midnight gold": ("#0b1230", "#1b2650", "#f7f1e1", "#f5c04a", "#7aa2ff", "#ff7a59"),
    "matcha latte": ("#eef1e6", "#c9d6b4", "#22301f", "#5d7b3a", "#c98b5e", "#f2c14e"),
    "cherry cola": ("#2a0a0f", "#4a1119", "#fff1e6", "#ff3b4e", "#ffb4a2", "#ffd166"),
    "blueprint": ("#0f2a5c", "#183b7a", "#eaf2ff", "#7cc4ff", "#ffd25a", "#ff6b6b"),
    "tangerine dream": ("#fff4e8", "#ffd9b3", "#2b1a10", "#ff6a13", "#2f7d6d", "#ffc53d"),
    "lavender haze": ("#f3eefe", "#d9ccfa", "#24183f", "#7c4dff", "#ff7eb3", "#33c3a3"),
    "forest brass": ("#0f2a22", "#1f4a3c", "#f1ead2", "#c9a227", "#e07a5f", "#9bd1a5"),
    "neon arcade": ("#0b0612", "#1a1030", "#ffffff", "#ff2bd6", "#00e5ff", "#c6ff00"),
    "sand & terracotta": ("#efe3d0", "#e0c9a6", "#2b1d14", "#c8553d", "#6b7f3a", "#f2a541"),
    "ice & cobalt": ("#eaf3ff", "#c8defa", "#0b1a3a", "#1e4dff", "#00b8a9", "#ff5d73"),
    "espresso & cream": ("#1b120c", "#3a2618", "#f7ead6", "#e6a157", "#c75146", "#8fb996"),
    "bubblegum": ("#ffe3ef", "#ffc2da", "#3a0d24", "#ff3e8a", "#6c5ce7", "#ffd23f"),
    "acid lime": ("#101010", "#1f1f1f", "#f5f5f5", "#c6ff00", "#ff4fd8", "#3df5ff"),
    "ocean sunset": ("#1d1a3a", "#33275e", "#fff3e6", "#ff8a5b", "#ffd166", "#4cc9f0"),
    "newsprint": ("#f4f1ea", "#e3ddd0", "#141414", "#e63022", "#1f4fd1", "#f5b700"),
    "mint chip": ("#e8f7f0", "#c3ead8", "#10302a", "#14a37f", "#ff6f61", "#4b3b2a"),
    "plum & peach": ("#2d1433", "#4a2257", "#ffeedd", "#ff9e7a", "#f6c344", "#8ad3c8"),
    "butter & cornflower": ("#fff8dc", "#ffe9a8", "#1d2440", "#4a6cff", "#ff7a45", "#2bb39a"),
    "charcoal & coral": ("#1e1f22", "#2c2e33", "#f4f4f2", "#ff6f59", "#4ecdc4", "#ffe66d"),
    "sage & rose": ("#eef0e6", "#d5dcc7", "#2b2b26", "#c06c84", "#6c8e5e", "#f3b562"),
    "electric violet": ("#12002b", "#24064f", "#f6f0ff", "#a259ff", "#00f5d4", "#ffbe0b"),
    "tomato & olive": ("#f6efe4", "#ead9c3", "#2a2416", "#e4572e", "#6a7f2a", "#f3a712"),
    "arctic night": ("#0a1420", "#13263b", "#e6f4ff", "#5ce1e6", "#ff6b9a", "#f9f871"),
    "peach fuzz": ("#ffe7da", "#ffc9b0", "#3b1f17", "#ff7a59", "#5a4fcf", "#2ec4b6"),
    "racing green": ("#0c3b2e", "#135443", "#f7f1e3", "#f2b134", "#e85d4a", "#a8dadc"),
    "pop art": ("#ffe600", "#fff6a8", "#111111", "#ff2d55", "#1d4ed8", "#ffffff"),
    "dusty blue": ("#e6edf3", "#c7d6e3", "#1b2733", "#3d6e99", "#e9806e", "#f1c453"),
    "wine bar": ("#2b0f19", "#4b1a2b", "#f8e9e1", "#e0a96d", "#c94b6d", "#9cc5a1"),
    "candy stripe": ("#fffafa", "#ffd6d6", "#2a1a1f", "#ff4d6d", "#00a8e8", "#ffb703"),
    "slate & saffron": ("#20232a", "#2f343e", "#eef1f5", "#f4a300", "#6ec1e4", "#ef476f"),
    "pistachio": ("#f1f7e4", "#d8ebb5", "#1f2a16", "#7fb53b", "#e76f51", "#264653"),
    "midnight rose": ("#1a1423", "#2b1f38", "#fbeff4", "#ff6f91", "#ffc75f", "#845ec2"),
    "clay & sky": ("#f3e9e2", "#e5d3c5", "#2b2422", "#b5654a", "#5b8fb9", "#e9c46a"),
    "mono red": ("#0e0e0e", "#1c1c1c", "#f2f2f2", "#ff3131", "#9a9a9a", "#ffffff"),
    "aqua lemonade": ("#e6fbff", "#bff3fb", "#062f3a", "#00a8c8", "#ffcc29", "#ff5e78"),
    "graphite & lilac": ("#2a2a33", "#3a3a47", "#f5f3ff", "#c3b1ff", "#ffd6a5", "#8ce99a"),
    "harvest": ("#fbf0dc", "#f1d9a7", "#3a2412", "#d1495b", "#edae49", "#00798c"),
    "cyber teal": ("#031b1d", "#0a2e31", "#e8fffc", "#1de9b6", "#ff3d7f", "#ffd600"),
    "blush & ink": ("#f9e8e3", "#f1cfc5", "#1c1b29", "#2d4bd8", "#e85a4f", "#f2c14e"),
}
ROLES = ("bg", "surface", "ink", "accent", "accent2", "pop")


def pick_theme(reel_id: str, recent: list[str] | None = None) -> str:
    """A theme for this reel (stable per reel), avoiding themes the page used recently."""

    rng = random.Random(int(hashlib.sha256(f"theme|{reel_id}".encode()).hexdigest(), 16))
    text = " ".join(recent or []).lower()
    fresh = [t for t in THEMES if t not in text]
    return rng.choice(fresh or list(THEMES))


def theme_palette(name: str) -> list[str]:
    return list(THEMES.get(name) or THEMES["newsprint"])


def theme_brief(name: str) -> str:
    cols = THEMES.get(name) or THEMES["newsprint"]
    roles = ", ".join(f"{r} {c}" for r, c in zip(ROLES, cols, strict=True))
    return (
        f"COLOUR SYSTEM for this reel: '{name}' ({roles}). Use ONLY these six colours "
        "(any colour you write is snapped to the nearest of them). bg/surface are for "
        "backgrounds, walls and plates; ink is body text; accent/accent2 for headlines, "
        "highlights and shapes; pop sparingly for one detail. Text must contrast strongly "
        "with what is directly behind it (never accent text on an accent plate). Use one "
        "display font and one text font for the whole reel."
    )


# ---- colour maths -----------------------------------------------------------------------


def _rgb(c: str | None) -> tuple[float, float, float] | None:
    if not isinstance(c, str) or not c.startswith("#"):
        return None
    h = c[1:]
    if len(h) == 3:
        h = "".join(x * 2 for x in h)
    if len(h) not in (6, 8):
        return None
    try:
        return tuple(int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]
    except ValueError:
        return None


def lum(c: str | None) -> float | None:
    rgb = _rgb(c)
    if rgb is None:
        return None
    lin = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a: str | None, b: str | None) -> float:
    la, lb = lum(a), lum(b)
    if la is None or lb is None:
        return 21.0
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _lab(c: str) -> tuple[float, float, float]:
    rgb = _rgb(c) or (0.0, 0.0, 0.0)
    lin = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in rgb]
    x = (lin[0] * 0.4124 + lin[1] * 0.3576 + lin[2] * 0.1805) / 0.95047
    y = lin[0] * 0.2126 + lin[1] * 0.7152 + lin[2] * 0.0722
    z = (lin[0] * 0.0193 + lin[1] * 0.1192 + lin[2] * 0.9505) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116

    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def snap(c: str | None, palette: list[str]) -> str | None:
    """The palette colour nearest to ``c`` (perceptually)."""

    if _rgb(c) is None:
        return c
    lc = _lab(c)  # type: ignore[arg-type]
    return min(palette, key=lambda p: math.dist(lc, _lab(p)))


def best_on(backs: list[str], palette: list[str], prefer: str | None = None) -> tuple[str, float]:
    """The palette colour reading best on all of ``backs`` (worst case), and its contrast."""

    def worst(c: str) -> float:
        return min((ratio(c, b) for b in backs), default=21.0)

    if prefer and worst(prefer) >= 4.5:
        return prefer, worst(prefer)
    best = max(palette, key=worst)
    return best, worst(best)


# ---- what is behind a layer ------------------------------------------------------------

_THIN = {
    "stars",
    "synthwave",
    "tunnel",
    "bokeh",
    "road",
    "rain-window",
    "aurora",
    "space",
    "geometric",
}
_SOLID_PLATES = {
    "box",
    "highlight",
    "pill",
    "brush",
    "bar",
    "tape",
    "sticker",
    "card",
}
# A highlight only paints the lower part of each line: the words also sit on the background.
_PARTIAL_PLATES = {"highlight"}


def backdrop(bg: dict[str, Any]) -> list[str] | None:
    """The colours text can land on in this background (None: footage, handled elsewhere)."""

    cols = [c for c in bg.get("colors") or [] if _rgb(c)]
    kind = bg.get("kind")
    if kind in ("media", "split", "grid") or not cols:
        return None
    if kind == "solid":
        return cols[:1]
    if kind == "gradient":
        return cols[:4]
    if kind == "pattern":
        return cols[:2]
    world = bg.get("world")
    if world in _THIN:
        return cols[:1]
    return cols[:4]


# ---- the pass ---------------------------------------------------------------------------

_KEEP = {"skin", "hair_color"}  # people keep natural skin and hair
_COLOUR_KEYS = {
    "color",
    "plate_color",
    "emphasis_color",
    "shadow_color",
    "stroke",
    "accent",
    "top_color",
    "bottom_color",
    "frame_color",
    "tint",
}
_LIST_KEYS = {"colors", "duo"}
TEXTY = {"text", "wordwall", "list", "counter", "note", "chat", "card", "chart"}
DECOR_SHAPES_ALLOWED_ON_TEXT = {"underline-scribble", "circle-scribble"}


def _snap_all(obj: dict[str, Any], palette: list[str]) -> None:
    for k, v in list(obj.items()):
        if k in _KEEP:
            continue
        if k in _COLOUR_KEYS and isinstance(v, str) and _rgb(v):
            obj[k] = snap(v, palette)
        elif k in _LIST_KEYS and isinstance(v, list):
            obj[k] = [snap(c, palette) if isinstance(c, str) else c for c in v]


def _lines(text: str, size: float, w: float) -> int:
    per = max(1, int(w / max(1.0, size * 0.52)))
    return max(1, math.ceil(len(text) / per))


def box(la: dict[str, Any]) -> tuple[float, float, float, float] | None:
    """Approximate (x0, y0, x1, y1) of a layer on the 1080x1920 frame."""

    k = la.get("kind")
    x, y, w = float(la.get("x", 0)), float(la.get("y", 0)), float(la.get("w", 0))
    if k == "sticker":
        s = float(la.get("size", 240))
        return x - s / 2, y - s / 2, x + s / 2, y + s / 2
    if k == "text":
        size = float(la.get("size", 90))
        h = min(float(la.get("max_h", 900)), _lines(la.get("text", ""), size, w) * size * 1.25)
        return x, y, x + w, y + h + 20
    if k == "wordwall":
        x0 = x if "x" in la else 60.0
        return x0, y, x0 + (w or 960.0), y + float(la.get("max_h", 600))
    if k == "counter":
        return x, y, x + w, y + float(la.get("size", 200)) * 1.5
    if k in ("shape", "svg", "media", "chart", "character"):
        return x, y, x + w, y + float(la.get("h", w))
    if k == "animal":
        return x, y, x + w, y + w * 0.8
    if k in ("list", "note", "chat", "card"):
        n = len(la.get("items") or la.get("lines") or la.get("messages") or [1])
        return x, y, x + w, y + 140 + n * 110
    return None


def _overlap(a: tuple[float, ...], b: tuple[float, ...], pad: float = 24) -> bool:
    return not (
        a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1]
    )


def _decoration(la: dict[str, Any]) -> bool:
    if la.get("kind") == "sticker":
        return True
    if la.get("kind") == "shape":
        return la.get("shape") not in DECOR_SHAPES_ALLOWED_ON_TEXT and not (
            float(la.get("w", 0)) >= 1000 and float(la.get("h", 0)) >= 1700
        )
    return False


def declutter(layers: list[dict[str, Any]], notes: list[str], index: int) -> None:
    """Stickers and decorative shapes never cover words: move them, shrink them, or drop them."""

    words = [b for la in layers if la.get("kind") in TEXTY and (b := box(la))]
    if not words:
        layers.sort(key=_depth)
        return
    for la in list(layers):
        if not _decoration(la):
            continue
        b = box(la)
        if b is None or not any(_overlap(b, t) for t in words):
            continue
        w, h = b[2] - b[0], b[3] - b[1]
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        placed = False
        for scale in (1.0, 0.75, 0.55):
            sw, sh = w * scale, h * scale
            spots = [
                (px, py) for py in range(260, 1700, 60) for px in (sw / 2 + 40, 540, 1040 - sw / 2)
            ]
            spots.sort(key=lambda p: math.dist(p, (cx, cy)))
            for px, py in spots:
                cand = (px - sw / 2, py - sh / 2, px + sw / 2, py + sh / 2)
                if cand[0] < 0 or cand[2] > 1080 or cand[3] > 1800:
                    continue
                if any(_overlap(cand, t) for t in words):
                    continue
                if la["kind"] == "sticker":
                    la["x"], la["y"], la["size"] = round(px), round(py), round(sw)
                else:
                    la["x"], la["y"] = round(cand[0]), round(cand[1])
                    la["w"], la["h"] = round(sw), round(sh)
                placed = True
                break
            if placed:
                break
        if not placed:
            layers.remove(la)
            notes.append(
                f"scene {index}: removed a {la.get('sticker') or la.get('shape')} that covered words"
            )
    _clear_figures(layers, notes, index)
    layers.sort(key=_depth)


_FIGURES = ("character", "animal")


def _depth(la: dict[str, Any]) -> int:
    """Draw order: decorations at the back, everything else as the designer placed it."""

    return 0 if _decoration(la) else 1


def _clear_figures(layers: list[dict[str, Any]], notes: list[str], index: int) -> None:
    """Words never sit on a drawn person or pet: lift them above it, or give them a plate,
    and draw them in front of it."""

    figures = [(la, b) for la in layers if la.get("kind") in _FIGURES and (b := box(la))]
    if not figures:
        return
    for la in list(layers):
        if la.get("kind") not in ("text", "wordwall"):
            continue
        b = box(la)
        if b is None:
            continue
        under = [f for f, fb in figures if _overlap(b, fb, pad=0)]
        if not under:
            continue
        others = [o for x in layers if x is not la and x.get("kind") in TEXTY and (o := box(x))]
        h = b[3] - b[1]
        top = min(fb[1] for _, fb in figures if _overlap(b, fb, pad=0))
        y = top - h - 40
        moved = (b[0], y, b[2], y + h)
        clear = not any(_overlap(moved, o) for o in others) and not any(
            _overlap(moved, fb, pad=0) for _, fb in figures
        )
        if y >= 160 and clear:
            la["y"] = round(y)
            notes.append(f"scene {index}: lifted words off a drawn figure")
        elif la["kind"] == "text" and la.get("plate", "none") in ("none", "underline"):
            la["plate"] = "box"
            la.pop("plate_color", None)
        # Draw the words in front of every figure they touched.
        last = max(layers.index(f) for f in under)
        if layers.index(la) < last:
            layers.remove(la)
            layers.insert(last, la)  # the figure moved up one when the words left


def _staged(scene: dict[str, Any]) -> bool:
    bg = scene.get("background") or {}
    return (bg.get("kind") == "world" and bg.get("world") in staging.PLACES) or any(
        la.get("kind") in ("character", "object", "animal") for la in scene["layers"]
    )


def _over_drawing(layers: list[dict[str, Any]], palette: list[str]) -> None:
    """Words over a staged scene. The camera moves, so anything can be behind them: every
    line carries its own edge or plate, thick enough to read over a face or a window."""

    ink = min((c for c in palette if lum(c) is not None), key=lambda c: lum(c) or 0)
    dark = ink if (lum(ink) or 0) < 0.12 else "#16121f"
    for la in layers:
        k = la.get("kind")
        if k not in TEXTY or k in ("card", "note", "chat"):
            continue
        plate = la.get("plate", "none")
        if k == "text" and plate in ("speech", "thought", "shout"):
            continue
        if k == "text" and plate in _SOLID_PLATES - _PARTIAL_PLATES:
            pc = la["plate_color"] = la.get("plate_color") or "#ffffff"
            if ratio(la.get("color"), pc) < 4.5:
                la["color"] = dark if ratio(dark, pc) >= ratio("#ffffff", pc) else "#ffffff"
            la.pop("stroke", None)
            la.pop("stroke_width", None)
            _fix_emphasis(la, [pc], [*palette, dark, "#ffffff"])
            continue
        if k == "text" and plate in ("glass", "highlight", "outline-box", "stamp-frame"):
            la["plate"] = "none"
        if k == "wordwall":
            la["colors"] = [
                c if (lum(c) or 0) > 0.35 else "#ffffff" for c in la.get("colors") or ["#ffffff"]
            ]
            la["shadow"] = dark
            la.pop("outline_rows", None)
            continue
        if (lum(la.get("color")) or 0) < 0.35:
            la["color"] = "#ffffff"
        if k == "text":
            la.pop("gradient", None)
            la["stroke"] = dark
            la["stroke_width"] = round(min(20.0, max(8.0, float(la.get("size", 80)) * 0.16)), 1)
            la["shadow"] = "none"
            la.pop("opacity", None)
            if (lum(la.get("emphasis_color")) or 0) < 0.35:
                la["emphasis_color"] = "#ffd84a"
        else:
            la["shadow"] = "outline"


def _fix_text(la: dict[str, Any], backs: list[str] | None, palette: list[str]) -> None:
    ink, surface = palette[2], palette[1]
    k = la["kind"]
    plate = la.get("plate", "none")
    if k == "text" and plate in ("speech", "thought", "shout"):
        return  # comic bubbles are always light with dark lettering
    if k == "text" and plate in _SOLID_PLATES:
        pc = la["plate_color"] = la.get("plate_color") or surface
        under = [pc] + (backs or []) if plate in _PARTIAL_PLATES else [pc]
        colour, score = best_on(under, palette, la.get("color"))
        if score < 4.5:
            # Nothing in the theme reads on that plate: use the theme's own pairing, on a
            # full box (a highlight leaves half of each letter on the background).
            if plate in _PARTIAL_PLATES:
                la["plate"] = "box"
            la["plate_color"], colour = (
                (surface, ink)
                if ratio(ink, surface) >= 4.5
                else (
                    palette[0],
                    ink,
                )
            )
        la["color"] = colour
        la.pop("stroke", None)
        la.pop("stroke_width", None)
        _fix_emphasis(la, [la["plate_color"]], palette)
        return
    # Border-only plates (outline-box, stamp-frame) leave the words on the background.
    if backs is None:
        _fix_emphasis(la, None, palette)
        return  # footage: scrim, stroke and shadow handle it
    big = k == "wordwall" or float(la.get("size", 0)) >= 110
    need = 3.0 if big else 4.5
    if k == "wordwall":
        fixed = []
        for c in la.get("colors") or [ink]:
            fixed.append(
                c if min(ratio(c, b) for b in backs) >= need else best_on(backs, palette)[0]
            )
        la["colors"] = list(dict.fromkeys(fixed))
        return
    if k in ("card", "note", "chat"):
        return  # they draw their own panels
    colour, score = best_on(backs, palette, la.get("color"))
    if score < need and k == "text" and not la.get("stroke_width"):
        # No theme colour reads on every part of this background: give the words a plate.
        la["plate"] = "box"
        la["plate_color"] = surface if ratio(ink, surface) >= 4.5 else palette[0]
        la["color"] = ink
        la.pop("stroke", None)
        la.pop("stroke_width", None)
        la["shadow"] = "none"
        _fix_emphasis(la, [la["plate_color"]], palette)
        return
    la["color"] = colour
    if la.get("stroke_width") and la.get("stroke"):
        la["stroke"] = "#000000" if (lum(colour) or 0) > 0.4 else "#ffffff"
    if k == "text":
        _fix_emphasis(la, backs, palette)


def _fix_emphasis(la: dict[str, Any], backs: list[str] | None, palette: list[str]) -> None:
    if la.get("kind") != "text" or not la.get("emphasis"):
        return
    need = 3.0 if float(la.get("size", 90)) >= 110 else 4.5
    style = la.get("emphasis_style", "colour")
    ec = la.get("emphasis_color")
    if style == "highlight":
        # The highlighted word is drawn in dark ink: its highlight must be light, and must
        # stand apart from what is around it.
        light = [c for c in palette if ratio(c, "#111111") >= 7]
        around = backs or []
        if ec not in light or any(ratio(ec, b) < 1.3 for b in around):
            pool = [c for c in light if all(ratio(c, b) >= 1.3 for b in around)] or light
            la["emphasis_color"] = max(
                pool, key=lambda c: min([ratio(c, b) for b in around] or [2])
            )
        return
    if style in ("colour", "color", "underline", "font", "bigger", "italic") and (
        backs and (ec is None or min(ratio(ec, b) for b in backs) < need)
    ):
        options = [c for c in palette if c != la.get("color")]
        la["emphasis_color"] = best_on(backs, options)[0]


def _type_system(scenes: list[dict[str, Any]], display_fonts: set[str]) -> None:
    """One display face and one text face for the whole reel."""

    texts = [la for sc in scenes for la in sc["layers"] if la.get("kind") in ("text", "wordwall")]
    if not texts:
        return
    first = texts[0].get("font")
    weights: dict[str, float] = {}
    for la in texts:
        f = la.get("font")
        if f and f != first:
            weights[f] = weights.get(f, 0) + len(la.get("text", ""))
    body = max(weights, key=lambda f: weights[f]) if weights else None
    display = first
    if body is None:
        return
    if display in display_fonts and body in display_fonts and len(weights) > 1:
        # Two loud faces: keep the loud one for headlines, the quietest other one for text.
        quiet = [f for f in weights if f not in display_fonts]
        if quiet:
            body = max(quiet, key=lambda f: weights[f])
    for la in texts:
        f = la.get("font")
        if f in (display, body):
            continue
        if la["kind"] == "wordwall" or float(la.get("size", 0)) >= 110:
            la["font"] = display
        else:
            la["font"] = body


def harmonise(
    design: dict[str, Any],
    palette: list[str],
    notes: list[str],
    display_fonts: set[str],
    *,
    free: bool = False,
) -> None:
    """Make the whole policed design follow its theme, read clearly, and stay uncluttered."""

    if free:
        # Keep a guaranteed high-contrast repair pair even for a monochrome design.
        palette = [*palette, "#000000", "#ffffff"]
        if ratio(palette[1], palette[2]) < 4.5:
            palette[2] = best_on([palette[1]], palette)[0]
    for i, sc in enumerate(design["scenes"]):
        bg = sc["background"]
        if not free:
            _snap_all(bg, palette)
            sc.pop("tint", None)
            for a in sc.get("atmosphere") or []:
                _snap_all(a, palette)
            for la in sc["layers"]:
                _snap_all(la, palette)
                for m in la.get("messages") or []:
                    if isinstance(m, dict):
                        _snap_all(m, palette)
        if _staged(sc):
            _over_drawing(sc["layers"], palette)
            continue
        backs = backdrop(bg)
        declutter(sc["layers"], notes, i)
        for la in sc["layers"]:
            if la.get("kind") in TEXTY:
                _fix_text(la, backs, palette)
        if bg.get("kind") == "world":
            # Drawn places leave their wall decor (windows, clocks, signs) out of where words sit.
            clear = [
                [round(b[0]), round(b[1]), round(b[2] - b[0]), round(b[3] - b[1])]
                for la in sc["layers"]
                if la.get("kind") not in ("character", "animal") and not _decoration(la)
                for b in [box(la)]
                if b
            ]
            if clear:
                bg["keep_clear"] = clear
    if not free:
        _type_system(design["scenes"], display_fonts)
