"""Draws a thing the library has not got, the first time a script needs it, and keeps it.

The renderer draws over 600 things (packages/reel-templates/src/designed/toon). A script may
still name an accordion bus or a trophy shaped like a potato. Those used to come out as a box
with the word on it. Here the cheap model draws them in a few flat shapes; the renderer then
gives those shapes the reel's own outline, shade and light, so they sit with everything else.
Each drawing is saved, so the next reel that names it gets the same one for nothing.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from content_lab_factory.providers.llm import WriterUnavailable
from content_lab_factory.reels import scriptwise, staging
from content_lab_factory.spend import SpendBlocked

_KEY = "drawn_prop:"
MODEL = "claude-haiku-5-5"
MOST = 6  # things drawn for one reel
_SHAPES = {"svg", "path", "rect", "circle", "ellipse", "line", "polygon", "polyline"}

SYSTEM = """You draw props for a hand-drawn cartoon. For every name you are given, draw that one \
object by itself, seen from the front or its most telling side, so that a child knows what it is \
from the outline alone.

- One <svg viewBox='0 0 W H'>, its attributes in single quotes, closed with </svg>, with only path, rect, circle, ellipse, line and polygon inside. \
No groups, transforms, gradients, styles, ids, animation, shadows or lettering.
- 6 to 18 shapes, back to front: the big body first, then its parts, then two or three details \
that could belong to nothing else. Curves where the real thing curves.
- Flat hex fills, two or three clear colours and their darker partner. Parts get stroke="ink" \
stroke-width="6"; small details get no stroke.
- It stands on the bottom edge and fills the box. W and H are its size in px next to a person 820 \
tall, drawn a little large, as cartoons do: a mug is 96 by 92, a guitar 170 by 460, a chair 300 by \
520, a car 860 by 340.
- `face`: x, y and width of the plainest big area on it, where a face would go.
- `words`: x, y, w, h of the area where something written on it would go, if it has one.
- `sits`: stand, wall (it hangs) or float (it flies or hangs in the air; a bridge stands).
No brands, logos or real people."""


class Drawing(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str
    w: float = Field(ge=20, le=1400)
    h: float = Field(ge=20, le=1400)
    svg: str
    face: list[float] = Field(default_factory=list)
    words: list[float] = Field(default_factory=list)
    sits: str = "stand"


class Drawings(BaseModel):
    model_config = ConfigDict(extra="ignore")
    drawings: list[Drawing]


class Shelf:
    """The drawings made so far, kept with the app's settings."""

    def __init__(self, db: Any | None = None) -> None:
        self.db = db
        self.new: dict[str, dict[str, Any]] = {}

    def get(self, name: str) -> dict[str, Any] | None:
        if name in self.new:
            return self.new[name]
        found = self.db.get_setting(_KEY + name) if self.db is not None else None
        if not isinstance(found, dict) or not (svg := mended(str(found.get("svg") or ""))):
            return None
        return {**found, "svg": svg}

    def put(self, name: str, art: dict[str, Any]) -> None:
        self.new[name] = art
        if self.db is not None:
            self.db.set_setting(_KEY + name, art)


def described(lines: list[Any]) -> dict[str, str]:
    """ "potato trophy: a gold trophy shaped like a potato": the director's special orders."""

    out = {}
    for line in lines or []:
        name, _, what = str(line).partition(":")
        if staging.key(name) and what.strip():
            out[staging.key(name)[:40]] = " ".join(what.split())[:240]
    return out


def unknown(name: Any, special: dict[str, str]) -> bool:
    k = staging.key(name)
    if not k or k == "none":
        return False
    known = staging.thing_name(k)
    if known in scriptwise.READ - scriptwise.SHAPED:
        # What is written on a card or a sign is the point of it, and ours is sure to show it.
        return False
    return k in special or (known is None and staging.creature_name(k) is None)


def _wanted(scenes: list[dict[str, Any]], special: dict[str, str]) -> list[str]:
    """Names in the scenes that nobody has drawn, most used first."""

    count: dict[str, int] = {}
    for sc in scenes:
        for la in sc.get("layers") or []:
            for field in ("thing", "being", "prop"):
                if la.get(field) and not la.get("markup") and unknown(la[field], special):
                    k = staging.key(la[field])[:40]
                    count[k] = count.get(k, 0) + 1
    return sorted(count, key=lambda k: -count[k])


def mended(svg: str) -> str:
    """The drawing as far as it goes when it breaks off in the middle ("... <rect x="), else empty.

    REEL_0059's laptop came back with its crack and its red stitches but without the last shape.
    It was kept as good, then dropped without a word, and the reel about a stitched screen
    showed a brand new laptop."""

    if re.search(r"</svg\s*>\s*$", svg):
        return svg
    whole = svg[: svg.rfind(">") + 1]
    enough = len(re.findall(r"<\s*(?!svg|/)[a-zA-Z]", whole)) >= 3
    return f"{whole}</svg>" if "<svg" in whole and enough else ""


def sound(art: Drawing) -> bool:
    """A drawing we can use: simple shapes, enough of them, and mostly inside its box."""

    tags = [t.lower() for t in re.findall(r"<\s*([a-zA-Z]+)", art.svg)]
    return "svg" in tags and set(tags) <= _SHAPES and 3 <= len(tags) - 1 <= 60


def furnish(
    document: dict[str, Any],
    *,
    special: dict[str, str],
    shelf: Shelf,
    writer: Any = None,
    reel_id: str | None = None,
    look: str = "",
) -> list[str]:
    """Give every undrawn thing in the storyboard a drawing. Returns what was newly drawn.

    Never fails a reel: a thing that could not be drawn stays as it was."""

    scenes = document.get("scenes") or []
    was: list[tuple[dict[str, Any], str, Any]] = []
    for sc in scenes:
        for la in sc.get("layers") or []:
            # "button: a brown button with two holes" is that one, not the library's red buzzer.
            called = staging.key(la.get("id"))[:40]
            for field in ("thing", "being"):
                if (
                    la.get(field)
                    and called in special
                    and staging.key(la[field])[:40] not in special
                ):
                    was.append((la, field, la[field]))
                    la[field] = called
    names = _wanted(scenes, special)
    if not names:
        return []
    # "The trophy" of one reel is not the trophy of another when the director described it.
    kept = {n: _shelf_name(n, special) for n in names}
    missing = [n for n in names if shelf.get(kept[n]) is None][:MOST]
    drawn: list[str] = []
    if missing and writer is not None:
        orders = "\n".join(f"- {n}" + (f": {special[n]}" if n in special else "") for n in missing)
        try:
            got = writer.structured(
                purpose="draw_props",
                system=SYSTEM,
                prompt=f"Draw these, using each name exactly as written:\n{orders}\n\n"
                + (f"The cartoon they are for looks like this: {look}" if look else ""),
                output=Drawings,
                subject=reel_id,
                max_tokens=1200 + 1500 * len(missing),
                effort="low",
                estimate_input_tokens=900,
                **({"model": MODEL} if str(getattr(writer, "model", "")).startswith("claude-") else {}),
            )  # fmt: skip
            for art in got.drawings:
                name = next((n for n in missing if staging.key(art.name) == n), None)
                art.svg = mended(art.svg)
                if name and sound(art):
                    shelf.put(kept[name], art.model_dump(exclude={"name"}))
                    drawn.append(name)
            if lost := [n for n in missing if n not in drawn]:
                logging.getLogger(__name__).warning("Props that came back unusable for %s: %s", reel_id, ", ".join(lost))  # fmt: skip
        except (WriterUnavailable, SpendBlocked) as exc:
            logging.getLogger(__name__).warning("Props not drawn for %s: %s", reel_id, exc)
    for sc in scenes:
        extra = []
        for la in sc.get("layers") or []:
            for field in ("thing", "being", "prop"):
                name = staging.key(la.get(field))[:40]
                art = shelf.get(kept[name]) if name in kept and not la.get("markup") else None
                if not art:
                    continue
                if field == "prop":
                    # Held from the start: a thing of its own, in that hand.
                    who = la.get("id") or "lead"
                    extra.append({"kind": "object", "id": name, "thing": name, "place": f"hand of {who}", "x": 540, "effect": "none", **_drawn(art, name)})  # fmt: skip
                    la["prop"] = None
                elif field == "being":
                    la.update(markup=art["svg"], mw=art["w"], mh=art["h"])
                    if len(art.get("face") or []) >= 3:
                        la["face_at"] = art["face"][:3]
                else:
                    la.update(_drawn(art, name))
        sc["layers"] = [*(sc.get("layers") or []), *extra]
    for la, field, library in was:
        if not la.get("markup"):
            la[field] = library  # never drawn: the library's own is better than an empty box
    return drawn


def _shelf_name(name: str, special: dict[str, str]) -> str:
    what = special.get(name)
    return name if not what else f"{name}:{staging.key(re.sub(r'[^a-zA-Z0-9 ]', '', what))[:80]}"


#: What really is up in the air. A bridge that "floats" hung in the sky with everything put on it.
_IN_THE_AIR = re.compile(
    r"balloon|cloud|kite|drone|plane|airship|blimp|rocket|satellite|planet|moon|star|sun|comet|ufo|saucer|"
    r"bubble|bird|butterfly|bee|ghost|spirit|halo|feather|snowflake|firework|parachute|helicopter|hologram|"
    r"float|flying|hover|speech|thought|icon|heart|notification|island",
    re.IGNORECASE,
)


def _life_size(name: str, w: float, h: float) -> tuple[int, int]:
    """A cracked laptop is about as big as any other laptop. REEL_0059's was drawn two and a half
    times that, and the founder holding it up at the end had it in front of her face."""

    like = next((staging.THINGS[n] for n in (name, name.rsplit("-", 1)[-1]) if n in staging.THINGS), None)  # fmt: skip
    if not like or max(w, h) <= 0:
        return round(w), round(h)
    grown = max(w, h) / max(float(like["w"]), float(like["h"]))
    k = min(1.4, max(0.8, grown)) / grown
    return round(w * k), round(h * k)


def _drawn(art: dict[str, Any], name: str = "") -> dict[str, Any]:
    size = _life_size(name, float(art["w"]), float(art["h"]))
    out = {"markup": art["svg"], "w": size[0], "h": size[1]}
    if len(art.get("words") or []) == 4:
        out["words_at"] = art["words"]
    sits = art.get("sits")
    if sits == "wall" or (sits == "float" and _IN_THE_AIR.search(str(art.get("name") or name))):
        out["sits"] = sits
    return out
