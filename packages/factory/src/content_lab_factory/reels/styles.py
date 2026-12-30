"""Visual styles: how an animation reel is DRAWN, not only its colours.

A style is a small set of drawing choices (outline, how areas are filled, light, how people
are built, how corners look, how motion steps, type) plus a sentence describing the look.
The renderer acts on every one, so two styles look like two illustrators.

Every page has a saved home look. Each reel gets its own version of it, tailored by the art
director to what the reel is about; when the content clearly calls for something else the
designer may leave it, and that new look is saved for later reels. The person can pick a
saved style instead. A style says how things are drawn, never what happens or in what order.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

LINES = ["none", "fine", "clean", "bold", "brush", "sketch"]
FILLS = ["flat", "gradient", "watercolour", "hatch", "halftone", "paper", "chalk", "riso"]
LIGHTS = ["flat", "soft", "glow", "noir", "golden"]
COLOURS = ["natural", "limited", "mono", "lines"]
BODIES = ["natural", "chibi", "lanky", "chunky", "noodle", "tall"]
FACES = ["dots", "big", "simple", "ovals", "dashes", "googly"]
CORNERS = ["natural", "sharp", "round"]
STEPS = ["smooth", "twos", "threes"]
CHOICES = {
    "line": LINES, "fill": FILLS, "colours": COLOURS, "light": LIGHTS, "body": BODIES, "face": FACES,
    "corners": CORNERS, "steps": STEPS,
}  # fmt: skip
_DEFAULTS = {
    "line": "clean", "fill": "flat", "colours": "natural", "light": "flat", "body": "natural", "face": "dots",
    "corners": "natural", "steps": "smooth",
}  # fmt: skip
# What the art director is told about the choices whose names don't say enough.
_MEANS = (
    "colours: natural = things keep their own colours; limited = the whole reel printed in only "
    "your six palette colours; mono = one colour from dark to light plus ONE strong accent, the "
    "most vivid in your palette; lines = a line drawing on bare paper, palette[0] the paper, ink "
    "the pen (light ink on dark paper is chalk or a blueprint) and one accent. body: chibi = big "
    "heads, lanky and tall = small heads on long bodies, chunky = wide, noodle = 1930s rubber "
    "limbs. face: dots = full eyes, big = bigger ones, simple = dot eyes, ovals = 1930s ovals, "
    "dashes = two strokes, googly = newspaper comic. Colours, body and face change a look the most."
)
#: The choices people notice first, side by side.
LOUDEST = ("colours", "body", "face", "fill", "line")
# How the look is heard (reels/ambience.py): background and effects follow it.
SOUNDS = ["natural", "warm", "hushed", "punchy", "sparse"]
MAX_SAVED = 60
_KEY = "visual_style:"
_HOME = "page_style:"
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class DStyle(BaseModel):
    """The style as the art director writes it for one reel."""

    model_config = ConfigDict(extra="forbid")
    name: str = Field(description="2-4 words naming the look, e.g. 'warm gouache kitchen'")
    look: str = Field(default="", description="One sentence a stranger could picture")
    line: str | None = None
    ink: str | None = Field(default=None, description="outline colour, hex")
    fill: str | None = None
    colours: str | None = None
    light: str | None = None
    body: str | None = None
    face: str | None = None
    corners: str | None = None
    steps: str | None = None
    sound: str | None = Field(default=None, description="how the look is heard")
    leaves_home: bool = Field(
        default=False,
        description="true only when this reel's content clearly needs a different look from the"
        " page's home look",
    )


# Starting looks for the kinds of page that exist today. A page about anything else gets its
# home look from the art director, on its first animated reel.
_STARTERS: list[tuple[str, dict[str, Any]]] = [
    (
        r"cook|recipe|food|kitchen|dinner",
        {
            "name": "warm gouache kitchen",
            "look": "A painted cookbook come to life: soft watercolour washes, no hard outlines,"
            " round shapes, golden light and steam.",
            "line": "none", "ink": "#5a3a28", "fill": "watercolour", "light": "golden",
            "body": "chunky", "face": "simple", "corners": "round", "steps": "twos",
            "palette": ["#fbeed9", "#f3cfa2", "#d9683c", "#5a3a28", "#7f9a5b", "#f2b544"],
        },
    ),
    (
        r"founder|entrepreneur|visionar|builder|startup",
        {
            "name": "lamplit film noir",
            "look": "A quiet late-night film: tall figures, fine lines, deep shadow and one warm"
            " lamp in the dark.",
            "line": "fine", "ink": "#0c0f18", "fill": "gradient", "light": "noir",
            "body": "lanky", "face": "dots", "corners": "natural", "steps": "smooth",
            "palette": ["#151a2b", "#27304a", "#f3a64a", "#f4ead8", "#5f7ea3", "#c4553b"],
        },
    ),
    (
        r"marvel",
        {
            "name": "loud newsprint comic",
            "look": "An old printed comic: heavy black ink, dots of colour, sharp corners and"
            " snappy poses.",
            "line": "bold", "ink": "#101010", "fill": "halftone", "light": "flat",
            "body": "natural", "face": "dots", "corners": "sharp", "steps": "twos",
            "palette": ["#fff3cf", "#f2c230", "#d8262c", "#101010", "#1f5fbf", "#ffffff"],
        },
    ),
    (
        r"\bdc\b|batman|gotham",
        {
            "name": "inked midnight engraving",
            "look": "A gothic graphic novel: brushy ink, scratched shading, near-black nights and"
            " one cold accent.",
            "line": "brush", "ink": "#07080c", "fill": "hatch", "colours": "mono", "light": "noir",
            "body": "lanky", "face": "simple", "corners": "sharp", "steps": "threes",
            "palette": ["#1a1f2b", "#37415a", "#8fa3bf", "#e9edf2", "#d9b23c", "#7b1e28"],
        },
    ),
    (
        r"couple|relationship|love|dating",
        {
            "name": "cut-paper love notes",
            "look": "Layered coloured paper: no outlines, soft shadows between the pieces, blush"
            " tones and gentle movement.",
            "line": "none", "ink": "#4a2c34", "fill": "paper", "colours": "limited", "light": "soft",
            "body": "natural", "face": "simple", "corners": "round", "steps": "twos",
            "palette": ["#fbe9e4", "#f1b8ae", "#c9505c", "#4a2c34", "#8a9a86", "#f4cf86"],
        },
    ),
]  # fmt: skip


def sound_of(style: dict[str, Any]) -> str:
    """How a look is heard when nobody said."""

    if style["light"] == "noir":
        return "hushed"
    if style["fill"] in ("halftone", "riso") or style["line"] == "bold":
        return "punchy"
    if style["light"] in ("golden", "soft") or style["fill"] in ("watercolour", "paper"):
        return "warm"
    return "natural"


def clean(raw: dict[str, Any] | None, base: dict[str, Any] | None = None) -> dict[str, Any]:
    """A style with every choice filled in: the asked ones, else the base's, else plain."""

    raw = raw or {}
    base = base or {}
    out: dict[str, Any] = {
        "name": " ".join(str(raw.get("name") or base.get("name") or "plain").split())[:60],
        "look": " ".join(str(raw.get("look") or base.get("look") or "").split())[:300],
    }
    for key, allowed in CHOICES.items():
        out[key] = next((v for v in (raw.get(key), base.get(key)) if v in allowed), _DEFAULTS[key])
    sound = sound_of(out)
    if raw.get("sound") in SOUNDS:
        sound = raw["sound"]
    elif base.get("sound") in SOUNDS and sound_of({**_DEFAULTS, **base}) == sound:
        sound = base["sound"]  # still drawn like the look it comes from, so heard like it
    out["sound"] = sound
    ink = next((c for c in (raw.get("ink"), base.get("ink")) if _HEX.match(str(c or ""))), None)
    out["ink"] = ink or "#1b1b1b"
    palette = [c for c in raw.get("palette") or base.get("palette") or [] if _HEX.match(str(c))]
    if palette:
        out["palette"] = palette[:6]
    if found := _set(raw.get("set") or base.get("set")):
        out["set"] = found
    return out


def _set(raw: Any) -> dict[str, Any] | None:
    # Not at the top: it uses the planner's forms, which know this module.
    from content_lab_factory.reels import sets

    return sets.clean(raw) if raw else None


def starter(page: dict[str, Any] | None) -> dict[str, Any] | None:
    """The home look a page starts with, from what it is about; None if nothing here fits."""

    dna = (page or {}).get("dna") or {}
    text = " ".join([str(dna.get("niche") or ""), *map(str, dna.get("niche_tags") or [])]).lower()
    return next((clean(s) for words, s in _STARTERS if re.search(words, text)), None)


def improvised(key: str) -> dict[str, Any]:
    """A look for when nobody could design one: stable for the same page or reel."""

    rng = random.Random(int(hashlib.sha256(f"style{key}".encode()).hexdigest(), 16))
    return clean(
        {"name": "house drawing", **{k: rng.choice(v) for k, v in CHOICES.items()}, "light": "soft"}
    )


# ---- saved styles ----------------------------------------------------------------------


def _heard(style: dict[str, Any]) -> dict[str, Any]:
    """Looks saved before looks had a sound get the one they are drawn like, and any drawing
    choice added since they were saved is the plain one."""

    style = {**_DEFAULTS, **{k: v for k, v in style.items() if v is not None}}
    return {**style, "sound": style.get("sound") or sound_of(style)}


def saved(db: Any) -> list[dict[str, Any]]:
    rows = db.all("SELECT key, value FROM settings WHERE key LIKE ? ORDER BY key", (f"{_KEY}%",))
    out = []
    for row in rows:
        value = row["value"]
        value = json.loads(value) if isinstance(value, str) else value
        if isinstance(value, dict):
            out.append({**_heard(value), "id": row["key"].removeprefix(_KEY)})
    return out


def save(db: Any, style: dict[str, Any], *, page_id: str | None = None) -> dict[str, Any]:
    """Keep a style. The same drawing choices under the same name are kept once."""

    style = clean(style)
    slug = re.sub(r"[^a-z0-9]+", "-", style["name"].lower()).strip("-")[:40] or "style"
    known = {s["id"]: s for s in saved(db)}
    ident = slug
    n = 2
    while ident in known and any(known[ident].get(k) != style.get(k) for k in (*CHOICES, "set")):
        ident = f"{slug}-{n}"
        n += 1
    if ident in known:
        return known[ident]
    if len(known) < MAX_SAVED:
        db.set_setting(_KEY + ident, {**style, "page_id": page_id})
    return {**style, "id": ident, "page_id": page_id}


def get(db: Any, ident: str | None) -> dict[str, Any] | None:
    value = db.get_setting(_KEY + ident) if ident else None
    return {**_heard(value), "id": ident} if isinstance(value, dict) else None


def home(db: Any, page: dict[str, Any] | None) -> dict[str, Any] | None:
    """The page's home look. Made and saved on first use when its subject has a starter."""

    if not page or not page.get("id"):
        return None
    found = get(db, db.get_setting(_HOME + page["id"]))
    if found is None and (first := starter(page)):
        found = set_home(db, page["id"], first)
    return found


def set_home(db: Any, page_id: str, style: dict[str, Any]) -> dict[str, Any]:
    kept = save(db, style, page_id=page_id)
    db.set_setting(_HOME + page_id, kept["id"])
    return kept


# ---- the designer's side ---------------------------------------------------------------


def _describe(style: dict[str, Any]) -> str:
    parts = ", ".join(f"{k} {style[k]}" for k in CHOICES if style.get(k))
    colours = f"; colours {' '.join(style['palette'])}" if style.get("palette") else ""
    return f"{style['name']}: {style.get('look', '')} ({parts}, ink {style.get('ink')}{colours})"


def brief(
    home_look: dict[str, Any] | None,
    chosen: dict[str, Any] | None,
    others: list[dict[str, Any]],
    recent: list[dict[str, Any]] | None = None,
    short: bool = False,
) -> str:
    """What the art director is told about how this reel should be drawn. ``short``: for a planner whose
    every word is paid for out of the same 10p as the drawings."""

    options = "; ".join(f"{k}: {'/'.join(v)}" for k, v in CHOICES.items())
    head = (
        "VISUAL STYLE. Fill direction.style: how everything is DRAWN. The renderer applies it to "
        f"the characters, places and drawings ({options}; ink = outline colour). {_MEANS} Your palette, "
        "fonts, texture, atmosphere and own SVGs must belong to the same look. A style never "
        "decides what happens, how many scenes there are or where things go. "
        f"direction.style.sound = how the look is heard, no music: {'/'.join(SOUNDS)}."
    )
    if short:
        head = f"direction.style is how everything is drawn ({options}; ink = outline colour). A look never decides what is shown."  # fmt: skip
    if chosen:
        return (
            f"{head}\nThe person chose this style, so keep it: {_describe(chosen)}. Tailor its "
            "colours, props and mood to this reel's story."
        )
    if home_look:
        text = (
            f"{head}\nThis page's home look: {_describe(home_look)}.\nMake this reel's own version"
            " of it: change the colours, bodies, faces, fill or line towards what THIS story is about"
            " and feels like, and keep one or two things a follower recognises the page by. If the "
            "content calls for something else (a joke in a serious page, another era, a dream, a "
            "horror bit), leave it: set leaves_home true and design a new look with its own name."
        )
    else:
        text = (
            f"{head}\nThis page has no home look yet. Invent one that suits what the page is about "
            "and could carry its next fifty reels, then give this reel its version of it."
        )
    if drawn := [r for r in recent or [] if any(r.get(k) for k in CHOICES)][:3]:
        text += (
            "\nThis page's last reels were drawn like this: "
            + " | ".join(", ".join(f"{k} {r[k]}" for k in LOUDEST if r.get(k)) for r in drawn)
            + ". Next to them this one should look like another illustrator's work: at least two of "
            "those choices differ from the newest."
        )
    if others:
        text += " Other saved looks you may use instead: " + " | ".join(
            f"{s['name']} ({s.get('look', '')[:90]})" for s in others[:8]
        )
    return text


def settle(
    asked: dict[str, Any] | None,
    *,
    home_look: dict[str, Any] | None = None,
    chosen: dict[str, Any] | None = None,
    key: str = "",
    recent: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """The style a reel is drawn in. A style the person chose keeps its drawing choices."""

    if chosen:
        return clean(
            {
                **(asked or {}),
                **{k: chosen[k] for k in (*CHOICES, "name", "look", "ink")},
                "sound": chosen.get("sound"),
                "set": chosen.get("set"),
            }
        )
    leaving = bool((asked or {}).get("leaves_home"))
    base = home_look if home_look and not leaving else None
    if not asked and not base:
        return improvised(key)
    return _unlike(clean(asked, base), recent or [], key)


def _unlike(style: dict[str, Any], recent: list[dict[str, Any]], key: str) -> dict[str, Any]:
    """Never the same drawing twice in a row: people and faces are drawn another way when the
    designer handed in the last reel's look again."""

    last = recent[0] if recent else {}
    if not all(last.get(k) for k in LOUDEST) or sum(style[k] != last[k] for k in LOUDEST) >= 2:
        return style
    rng = random.Random(int(hashlib.sha256(f"unlike{key}".encode()).hexdigest(), 16))
    out = dict(style)
    for choice in ("body", "face"):
        out[choice] = rng.choice([v for v in CHOICES[choice] if v != last[choice]])
    return out
