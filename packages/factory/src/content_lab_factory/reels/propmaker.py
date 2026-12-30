"""Draws a thing the library has not got, the first time a script needs it, and keeps it.

The renderer draws over 600 things (packages/reel-templates/src/designed/toon). A script may
still name an accordion bus or a trophy shaped like a potato. Those used to come out as a box
with the word on it. Here the cheap model draws them in a few flat shapes; the renderer then
gives those shapes the reel's own outline, shade and light, so they sit with everything else.
Each drawing is saved, so the next reel that names it gets the same one for nothing.
"""

from __future__ import annotations

import logging
import math
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from content_lab_factory.providers.llm import WriterUnavailable
from content_lab_factory.reels import journeys, scriptwise, staging
from content_lab_factory.spend import SpendBlocked

_KEY = "drawn_prop:"
MODEL = "claude-haiku-5-5"
MOST = 10  # things drawn for one reel, about 0.05p each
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
- `cm`: how long its longest side is in real life, in centimetres (earring 3, mug 10, shoe 28, bicycle 180).
- A heap, a bunch or a trayful of something shows the pieces: ten or more of them, each its own shape, \
overlapping, in two or three shades (up to 30 shapes for these).
- A changed version of an ordinary thing (cracked, patched, bent) is first that thing the way \
everybody draws it, then the change, big and plain. A laptop is a thin-edged wide screen (a rect \
in a rect) and, below it, a wider flat keyboard with rows of keys, no lamp or sun on the screen.
- A crack is 5 to 8 thin jagged polylines running out from one point, fill="none", dark, \
stroke-width="5"; never a filled shape.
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
    cm: float | None = None


class Drawings(BaseModel):
    model_config = ConfigDict(extra="ignore")
    drawings: list[Drawing]


class Shelf:
    """The drawings made so far, kept with the app's settings."""

    def __init__(self, db: Any | None = None, painter: Any | None = None) -> None:
        self.db = db
        self.painter = painter  # draws a whole reel's new things on one sheet (sheet.py)
        self.new: dict[str, dict[str, Any]] = {}

    def get(self, name: str) -> dict[str, Any] | None:
        if name in self.new:
            return self.new[name]
        found = self.db.get_setting(_KEY + name) if self.db is not None else None
        if not isinstance(found, dict) or not (svg := mended(str(found.get("svg") or ""))):
            return None
        return {**found, "svg": svg}

    def like(self, name: str, what: str) -> dict[str, Any] | None:
        """A drawing somebody recognised, of the same thing in nearly the same words."""

        if not hasattr(self.db, "all"):
            return None
        kind, want = staging.key(name).split("-")[-1], _telling_words(what)
        rows = self.db.all("SELECT key FROM settings WHERE key LIKE ?", (f"{_KEY}%{kind}%:%",))
        for row in rows:
            called, _, looks = str(row["key"]).removeprefix(_KEY).partition(":")
            have = _telling_words(looks.replace("-", " "))
            if re.sub(r"-\d+$", "", called).split("-")[-1] != kind or not want or not have:
                continue
            if len(want & have) / len(want | have) >= 0.8:
                art = self.get(f"{called}:{looks}")
                if art and art.get("known"):
                    return art
        return None

    def judged(self, name: str, known: bool) -> None:
        """Whether a first-time viewer saw what it is. What nobody recognised isn't used again."""

        art = self.get(name)
        if art and known:
            self.put(name, {**art, "known": True})
        elif art and not art.get("known"):
            self.new.pop(name, None)
            if self.db is not None:
                self.db.set_setting(_KEY + name, None)

    def put(self, name: str, art: dict[str, Any]) -> None:
        self.new[name] = art
        if self.db is not None:
            self.db.set_setting(_KEY + name, art)


def _telling_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 2 and w not in ("the", "with", "and")}


def described(lines: list[Any]) -> dict[str, str]:
    """ "potato trophy: a gold trophy shaped like a potato": the director's special orders."""

    out = {}
    for line in lines or []:
        name, _, what = str(line).partition(":")
        if staging.key(name) and what.strip():
            out[staging.key(name)[:40]] = " ".join(what.split())[:240]
    return out


#: What makes one thing different from every other of its kind.
_NOT_JUST_ANY = re.compile(
    r"crack|broke|shatter|smash|torn|ripp|stitch|sewn|patch|tape|bent|burn|melt|dent|clip|pinned|stuck|heap|pile|"
    r"spill|sogg|flopp|limp|froz|shaped|snap|hal[fv]|missing|cover|full of|empty|dripping|giant|made of|lots|stack|"
    r"tower|wrapp|bandag|repair|glued|two|three|several|hole|button|layer|single|"
    r"lying|written|says|letter|word|number|label|logo|picture|showing|face|eyes|rott|mould|old|dirty|stain|wilt|dead|dying",
    re.IGNORECASE,
)


def changed(what: str) -> bool:
    """Do these words say that something has happened to it, or only what it is like?"""

    what = re.sub(r"\w+-wrapped\b", "", what)  # a leather-wrapped handle was always like that
    return bool(_NOT_JUST_ANY.search(what) or _BY_NOW.search(what))


_BY_NOW = re.compile(
    r"\b(?:black|charred|open|closed|shut|wet|soaked|full|bigger|smaller|huge|tiny|now|grown|eaten|"
    r"bitten|unplugged|off|on fire|smoking|glowing|upside|folded|painted|clean|shiny)\b",
    re.IGNORECASE,
)


def _ours(name: str, what: str) -> str | None:
    """The library's name for it: a "heel" is one because it is "a red high heel"."""

    return staging.thing_name(name) or staging.thing_name(re.split(r",|\s(?:with|on|in|off|from|of the|lying|sitting|tilting|hanging|falling|across|beside|behind)\s", what)[0])


def _is_ours(name: str, what: str) -> bool:
    """ "heel: a red high heel" asks for a high heel, and the library has a better one than a
    stranger would sketch. "Laptop: a crack down the screen" is a laptop of its own."""

    known = _ours(name, what)
    plain = name.count("-") <= 1
    return bool(known and plain and not _NOT_JUST_ANY.search(f"{name} {what}"))


def unknown(name: Any, special: dict[str, str]) -> bool:
    k = staging.key(name)
    if not k or k == "none":
        return False
    known = staging.thing_name(k)
    if known in scriptwise.READ - scriptwise.SHAPED:
        # What is written on a card or a sign is the point of it, and ours is sure to show it.
        return False
    return (k in special and not _is_ours(k, special[k])) or (known is None and staging.creature_name(k) is None)


def _wanted(
    scenes: list[dict[str, Any]], special: dict[str, str], as_described: bool = False
) -> list[str]:
    """Names in the scenes that nobody has drawn, most used first."""

    count: dict[str, int] = {}
    for sc in scenes:
        for la in sc.get("layers") or []:
            for field in ("thing", "being", "prop"):
                k = staging.key(la.get(field))[:40]
                if not k or la.get("markup"):
                    continue
                if unknown(k, special) or (as_described and k in special):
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


def paint_sheet(names: list[str], special: dict[str, str], shelf: Shelf, wrong: dict[str, str] | None = None) -> list[str]:  # fmt: skip
    """New things drawn together by the image model, when the reel has one and can pay for it."""

    painter = shelf.painter
    if painter is None or not names or not painter.affordable():
        return []
    orders = {n: special.get(n, "") + (f" (last time it was taken for: {wrong[n][:120]})" if wrong and n in wrong else "") for n in names}  # fmt: skip
    drawn = painter(orders)
    for n, art in drawn.items():
        shelf.put(_shelf_name(n, special), art)
    return list(drawn)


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
    system: str = SYSTEM,
    most: int = MOST,
    as_described: bool = False,
) -> list[str]:
    """Give every undrawn thing in the storyboard a drawing. Returns what was newly drawn.

    ``as_described``: whatever is described is drawn for this reel, even if the library has one.

    Never fails a reel: a thing that could not be drawn stays as it was."""

    scenes = document.get("scenes") or []
    kinds = {staging.thing_name(n): n for n in special if staging.thing_name(n) == n and not _is_ours(n, special[n])}  # fmt: skip
    was: list[tuple[dict[str, Any], str, Any]] = []
    for sc in scenes if not as_described else []:
        for la in sc.get("layers") or []:
            for field in ("thing", "being", "prop"):
                k = staging.key(la.get(field))[:40]
                if k in special and staging.thing_name(k) is None and _is_ours(k, special[k]):
                    la[field] = _ours(k, special[k])
            # "button: a brown button with two holes" is that one, not the library's red buzzer.
            called = staging.key(la.get("id"))[:40]
            for field in ("thing", "being"):
                if la.get(field) in journeys.OPEN_TOP:
                    continue  # somebody sits in it, which nobody can in a drawing of its own
                if (
                    la.get(field)
                    and called in special
                    and not _is_ours(called, special[called])
                    and staging.key(la[field])[:40] not in special
                ):
                    was.append((la, field, la[field]))
                    la[field] = called
                elif la.get(field) and staging.key(la[field])[:40] not in special and (same := kinds.get(staging.thing_name(la[field]))):  # fmt: skip
                    # "golden fries" on the tray are the fries that were described.
                    was.append((la, field, la[field]))
                    la[field] = same
    names = _wanted(scenes, special, as_described)
    if not names:
        return []
    # "The trophy" of one reel is not the trophy of another when the director described it.
    kept = {n: _shelf_name(n, special) for n in names}
    for n in names:
        # Drawn well once, in other words: it is that one again, for nothing.
        if n in special and shelf.get(kept[n]) is None and (art := shelf.like(n, special[n])):
            shelf.put(kept[n], art)
    missing = [n for n in names if shelf.get(kept[n]) is None][:most]
    drawn: list[str] = []
    if missing and writer is not None:
        orders = "\n".join(f"- {n}" + (f": {special[n]}" if n in special else "") for n in missing)
        try:
            got = writer.structured(
                purpose="draw_props",
                system=system,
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
                    art = trimmed(art)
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


#: What things are carried or kept in: as big as what goes in them needs.
_VESSELS = {"tray", "plate", "bowl", "pan", "pot", "board", "basket", "bag", "box", "laptop", "suitcase"}  # fmt: skip


def _life_size(name: str, w: float, h: float, cm: float | None = None) -> tuple[int, int]:
    """A cracked laptop is about as big as any other laptop. REEL_0059's was drawn two and a half
    times that, and the founder holding it up at the end had it in front of her face."""

    like = next((staging.THINGS[n] for n in (name, name.rsplit("-", 1)[-1]) if n in staging.THINGS), None)  # fmt: skip
    if not like and cm and 0 < cm < 3000 and max(w, h) > 0:
        # A person is 820 for about 170 cm; small things are drawn up to twice too big, to be seen.
        most = max(60.0, min(1200.0, cm * 4.8 * (2 - min(1.0, max(0.0, math.log10(cm / 10))))))
        # Asked how big "a heaped baking tray" is, Haiku said 10 cm: never under what it's called.
        kind = staging.THINGS.get(staging.thing_name(name) or "")
        if kind and staging.key(name).rsplit("-", 1)[-1] in _VESSELS:
            most = max(most, 0.85 * max(float(kind["w"]), float(kind["h"])))
        k = most / max(w, h)
        return round(w * k), round(h * k)
    if not like or max(w, h) <= 0:
        return round(w), round(h)
    grown = max(w, h) / max(float(like["w"]), float(like["h"]))
    k = min(1.4, max(0.8, grown)) / grown
    return round(w * k), round(h * k)


_NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?"
#: How many numbers each path command takes, and which of them are x and y of a point on the way.
_TAKES = {"M": 2, "L": 2, "T": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "A": 7, "Z": 0}


def _along_arc(
    a: tuple[float, float], b: tuple[float, float], arc: list[float]
) -> list[tuple[float, float]]:
    """Points along an SVG arc from a to b: its two ends say nothing about how far it bulges."""

    rx, ry, lean, large, sweep = abs(arc[0]), abs(arc[1]), math.radians(arc[2]), arc[3], arc[4]
    if not rx or not ry or a == b:
        return []
    c, s = math.cos(lean), math.sin(lean)
    dx, dy = (a[0] - b[0]) / 2, (a[1] - b[1]) / 2
    px, py = c * dx + s * dy, c * dy - s * dx
    k = math.sqrt(max(1.0, (px / rx) ** 2 + (py / ry) ** 2))
    rx, ry = rx * k, ry * k
    q = (rx * py) ** 2 + (ry * px) ** 2
    f = math.sqrt(max(0.0, ((rx * ry) ** 2 - q) / q)) * (1 if bool(large) != bool(sweep) else -1)
    mx, my = f * rx * py / ry, -f * ry * px / rx
    start = math.atan2((py - my) / ry, (px - mx) / rx)
    turn = math.atan2((-py - my) / ry, (-px - mx) / rx) - start
    if sweep and turn < 0:
        turn += 2 * math.pi
    elif not sweep and turn > 0:
        turn -= 2 * math.pi
    cx, cy = c * mx - s * my + (a[0] + b[0]) / 2, s * mx + c * my + (a[1] + b[1]) / 2
    ways = [start + turn * i / 24 for i in range(1, 24)]
    return [(cx + rx * math.cos(w) * c - ry * math.sin(w) * s, cy + rx * math.cos(w) * s + ry * math.sin(w) * c) for w in ways]  # fmt: skip


def _points(d: str) -> list[tuple[float, float]] | None:
    """The points of a path, control points included. None when it can't be followed."""

    x = y = sx = sy = 0.0
    out: list[tuple[float, float]] = []
    bend, was = (0.0, 0.0), ""  # the last curve's control point, which S and T carry on from
    for cmd, rest in re.findall(r"([a-zA-Z])([^a-zA-Z]*(?:e[-+]?\d[^a-zA-Z]*)*)", d):
        up, n = cmd.upper(), _TAKES.get(cmd.upper())
        if n is None:
            return None
        v = [float(q) for q in re.findall(_NUMBER, rest)]
        if n == 0:
            x, y = sx, sy
            continue
        if not v or len(v) % n:
            return None
        for i in range(0, len(v), n):
            part = v[i : i + n]
            ox, oy = (x, y) if cmd.islower() else (0.0, 0.0)
            if up == "H":
                x = ox + part[0]
            elif up == "V":
                y = oy + part[0]
            else:
                pairs = [part[5:7]] if up == "A" else [part[j : j + 2] for j in range(0, n, 2)]
                spots = [(ox + a, oy + b) for a, b in pairs]
                out += _along_arc((x, y), spots[-1], part) if up == "A" else spots[:-1]
                if up in "ST":
                    carried = was in ("CS" if up == "S" else "QT")
                    on = (2 * x - bend[0], 2 * y - bend[1]) if carried else (x, y)
                    out.append(on)
                    bend = spots[0] if up == "S" else on
                elif up in "CQ":
                    bend = spots[-2]
                x, y = spots[-1]
            if up == "M" and i == 0:
                sx, sy = x, y
            out.append((x, y))
            was = up
    return out


def trimmed(art: dict[str, Any]) -> dict[str, Any]:
    """The drawing without the empty paper round it. A tray drawn along the bottom of a tall box
    had its chips floating where the top of the box was."""

    svg = str(art.get("svg") or "")
    box = re.search(rf"viewBox\s*=\s*['\"]\s*({_NUMBER})[\s,]+({_NUMBER})[\s,]+({_NUMBER})[\s,]+({_NUMBER})", svg)  # fmt: skip
    if not box or "transform" in svg:
        return art
    xs: list[float] = []
    ys: list[float] = []
    for tag, inside in re.findall(r"<\s*([a-zA-Z]+)\b([^>]*)>", svg):
        at = {k: v for k, _, v in re.findall(r"([\w-]+)\s*=\s*(['\"])(.*?)\2", inside)}
        try:
            n = {k: float(v) for k, v in at.items() if re.fullmatch(_NUMBER, v.strip())}
            if tag == "rect":
                spots = [(n.get("x", 0), n.get("y", 0)), (n.get("x", 0) + n["width"], n.get("y", 0) + n["height"])]  # fmt: skip
            elif tag in ("circle", "ellipse"):
                rx, ry = n.get("rx", n.get("r", 0)), n.get("ry", n.get("r", 0))
                spots = [(n["cx"] - rx, n["cy"] - ry), (n["cx"] + rx, n["cy"] + ry)]
            elif tag == "line":
                spots = [(n["x1"], n["y1"]), (n["x2"], n["y2"])]
            elif tag in ("polygon", "polyline"):
                v = [float(q) for q in re.findall(_NUMBER, at["points"])]
                spots = list(zip(v[::2], v[1::2], strict=True))
            elif tag == "path":
                got = _points(at["d"])
                if got is None:
                    return art
                spots = got
            else:
                continue
        except (KeyError, ValueError):
            return art
        xs += [q for q, _ in spots]
        ys += [q for _, q in spots]
    if not xs:
        return art
    x0, y0, w, h = (float(q) for q in box.groups())
    # Half a pen's width outside the shapes, and never more paper than there was.
    left, top = max(x0, min(xs) - 4), max(y0, min(ys) - 4)
    right, low = min(x0 + w, max(xs) + 4), min(y0 + h, max(ys) + 4)
    if right - left < 10 or low - top < 10 or (right - left > 0.94 * w and low - top > 0.94 * h):
        return art
    sx, sy = float(art["w"]) / w, float(art["h"]) / h
    out = {**art, "w": (right - left) * sx, "h": (low - top) * sy}
    out["svg"] = f"{svg[: box.start(1)]}{left:g} {top:g} {right - left:g} {low - top:g}{svg[box.end(4) :]}"  # fmt: skip
    # `face` is measured from the corner of the thing; `words` stays in the drawing's own numbers.
    if len(face := art.get("face") or []) >= 2:
        out["face"] = [face[0] - (left - x0) * sx, face[1] - (top - y0) * sy, *face[2:]]
    return out


#: These are flat all the way to their edges. Everything else has a shape of its own.
_FLAT = re.compile(r"wall|poster|sign|screen|picture|painting|photo|page|paper|card|board|book|map|flag|"
                   r"window|door|rug|carpet|curtain|tile|banner|letter|note|ticket|blanket|towel|box|brick")  # fmt: skip


def unbacked(art: dict[str, Any], name: str) -> dict[str, Any]:
    """The thing without the sheet of colour it was painted on: a round tunnel hung on the wall as a
    grey square with a tunnel in it."""

    svg = str(art.get("svg") or "")
    box = re.search(rf"viewBox\s*=\s*['\"]\s*({_NUMBER})[\s,]+({_NUMBER})[\s,]+({_NUMBER})[\s,]+({_NUMBER})", svg)  # fmt: skip
    first = re.search(r"<svg[^>]*>\s*(<rect\b([^>]*?)/>)", svg)
    if not box or not first or _FLAT.search(name.lower()) or len(re.findall(r"<\s*[a-z]", svg)) < 5:
        return art
    at = {k: v for k, _, v in re.findall(r"([\w-]+)\s*=\s*(['\"])(.*?)\2", first[2])}
    if at.get("stroke", "none") != "none" or at.get("rx"):
        return art
    try:
        x, y, w, h = (float(at.get(k, 0)) for k in ("x", "y", "width", "height"))
        x0, y0, bw, bh = (float(q) for q in box.groups())
    except ValueError:
        return art
    whole = x <= x0 + 1 and y <= y0 + 1 and x + w >= x0 + bw - 1 and y + h >= y0 + bh - 1
    return {**art, "svg": svg.replace(first[1], "", 1)} if whole else art


def _drawn(art: dict[str, Any], name: str = "") -> dict[str, Any]:
    art = trimmed(unbacked(art, name or str(art.get("name") or "")))
    size = _life_size(name, float(art["w"]), float(art["h"]), art.get("cm"))
    out = {"markup": art["svg"], "w": size[0], "h": size[1]}
    if len(art.get("words") or []) == 4:
        out["words_at"] = art["words"]
    sits = art.get("sits")
    if sits == "wall" or (sits == "float" and _IN_THE_AIR.search(str(art.get("name") or name))):
        out["sits"] = sits
    return out
