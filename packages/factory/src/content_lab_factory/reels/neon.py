"""Glowing words and line drawings on black, for a narrator.

Mahi, 30 December 2026, sending a video: "I want another mode that makes videos like this style. Forget
the actual content in this video for now just make this style." Every word appears as it is said, most of
them small, the ones that matter huge, in a serif or in red. One line drawing at a time draws itself
under them (a curve, a row of things, a card, an amount), and what is drawn stays and changes for as long as
the narrator talks about it.

The script is written the way every narrated reel is (telling.py). The planner here only says which words
matter and what is drawn at which word. The words themselves come from the voice, so they can't be
wrong or late; where everything goes is worked out by this module and Neon.tsx. A mode, never a
template: what is said, in what order and with which drawings is the topic's.
"""

from __future__ import annotations

import contextvars
import functools
import gzip
import json
import logging
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

from content_lab_factory.reels import linelook, staging
from content_lab_factory.reels.explain import _said, moment
from content_lab_factory.reels.form import Text, Yes, _one_of

if TYPE_CHECKING:
    from collections.abc import Callable

    #: Told an icon's name and what it is filed under, says which one this page may show instead, '' for none.
    Fitting = Callable[[str, str], str]

KINDS = ["icons", "flow", "versus", "many", "chart", "bars", "number", "card", "bubble", "ring", "timeline", "steps", "cycle"]  # fmt: skip
SHAPES = ["falls", "rises", "takes-off", "levels-off", "peak", "dip", "wave", "flat", "slides", "climbs"]
PALETTE = ["#060509", "#13121b", "#ffffff", "#ff2a45", "#8d8d96", "#ffffff"]
#: Drawings and words are there just before the word is heard.
EARLY = 0.06
#: The most lines drawn for one reel that no set has.
MOST_DRAWN = 5

CAN_SHOW = """The pictures are glowing line drawings on black under big moving words, one drawing at a
time: any object, animal, building or tool as a simple line icon; a row or a chain of them, each leading to the next;
two against each other; a crowd of the same thing with some picked out; a curve that falls, takes off, peaks or
dips, with points on it named; amounts as bars; one huge number; a share of a whole; a card with a few written lines,
crossed out or stamped; what somebody says or thinks in a bubble; dates on a line; numbered steps; a circle
that feeds itself. No scenes, faces, acting, colours or photographs. A character or a famous person can only be
the thing they are known by (a shield, a crown) and their name in words."""

OPENING = """THE OPENING decides whether anyone stays. The first sentence of `say` is 3 to 8 words, and with the sound off, read
off a black screen in half a second, it makes a stranger need the next one: an order that goes against what
everybody does ("Forget hooks for a second."), a flat claim that sounds wrong and is true, what it costs them, a
number that can't be right. The strongest word is among its first five, the subject is in it by name, and
nothing comes before it: no setting up, no "your first draft has eight lines in it".
It is literal. Somebody who sees only that sentence can say what the reel is about and what it claims. No comparison, image or riddle
that has to be explained afterwards: "Your reel gets one flash", with a fishing lure, told nobody it was about Instagram;
"People leave your reel in one second" does. Nor is the rest hung on a comparison: say the thing itself. The second sentence says what is at stake or turns it round, inside three seconds. `first_frame` is one
big drawing of exactly that claim, already changing: the curve dropping, the thing being crossed out."""

OPENS = """

Read the first sentence alone, as somebody scrolling does. If they couldn't say from it what the reel is about, or it is a comparison or a
riddle explained later, score scroll_stop 0 and glance 0, and write a literal first sentence of 3 to 8 words in problem."""

VOICE = """The voice_style is always quick and sure, somebody who can't wait to tell you, plus what suits this one: cheeky, dry,
amazed, blunt. Never calm, slow, soft or hushed, and never a written pause."""

PICTURES = """THE PICTURES change with the words, about every one to three seconds. A scene is one step of the
telling, usually 3 to 5 seconds, and its `action` says what is drawn in it, as line drawings, in order, and at
which words: "a curve that starts high and falls away; then, on 'three days', a point on it lights up red". Show
what the sentence means: how it changes, how much, what leads to what, which one of two. One drawing that
carries on over two or three scenes and changes with what is said (a point is added, one is crossed out, some
of the crowd leave) beats a new one each time. A surprise isn't drawn before it is said. `setting` is
always "black"."""


# ---- the form -----------------------------------------------------------------------------------


class _Box(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Mark(_Box):
    words: Text = Field(description="1 to 3 words of the narration, copied exactly, that stand out")
    look: _one_of(["big", "serif"], "big") = Field(default="big", description="big: heavy, for what is claimed. serif: a large elegant italic, for the idea or feeling")  # type: ignore[valid-type]  # fmt: skip
    red: Yes = Field(default=False, description="true for the one word the sentence turns on. About every second sentence")  # type: ignore[valid-type]  # fmt: skip
    struck: Yes = Field(default=False, description="true: crossed out right after it is said, because it is wrong or over")  # type: ignore[valid-type]  # fmt: skip


class Item(_Box):
    icon: Text = Field(default="", description="one plain thing to draw, 1-2 words: 'eye', 'coffee cup'. '' = none")  # fmt: skip
    label: Text = Field(default="", description="1-3 words beside it, when the drawing alone doesn't say it")
    text: Text = Field(default="", description="card: the line written on it. bubble: what they say, under 9 words. number: as it is read, '£3,000'. bars, ring: the amount as read, '80%'. timeline, steps: the date or the step, under 5 words")  # fmt: skip
    amount: float = Field(default=0, description="bars: how much. ring: percent. many: how many. chart: how far along the curve the point is, 0 to 100")  # fmt: skip
    from_words: Text = Field(default="", description="the 2-4 words it comes in at, copied exactly. '' = with its drawing")  # fmt: skip
    red: Yes = Field(default=False, description="true: this is the one it is about")  # type: ignore[valid-type]
    crossed: Yes = Field(default=False, description="true: crossed out at its words")  # type: ignore[valid-type]

    @model_validator(mode="after")
    def _without(self) -> Item:
        """ "eye off" and "no phone" are the thing itself, crossed out."""

        w = self.icon.replace("-", " ").split()
        bare = [x for x in w if x.lower() not in ("off", "no", "without", "slash", "crossed")]
        if bare and len(bare) < len(w) and not find(self.icon):
            self.icon, self.crossed = " ".join(bare), True
        return self


#: Shapes that only stand for something. On their own they show nothing: a holiday became a ring that said "day 1".
_ONLY_SHAPES = {"dot", "point", "circle", "circle-dot", "ring", "square", "shape", "blob"}
_TIMES = (("calendar", r"\b(?:days?|weeks?|months?|years?|weekend)\b"), ("clock", r"\b(?:hours?|minutes?|seconds?|time)\b"))


class Figure(_Box):
    from_words: Text = Field(description="the 2-4 words it is drawn at, copied exactly. '' = as the scene starts")  # fmt: skip
    kind: _one_of(KINDS, "icons") = "icons"  # type: ignore[valid-type]
    stays: Yes = Field(default=False, description="true: this is the last drawing again, still there, and only what is new or changed in it is given here")  # type: ignore[valid-type]  # fmt: skip
    title: Text = Field(default="", description="card: 1-3 words at its top")
    items: list[Item] = Field(default_factory=list)
    shape: _one_of(["", *SHAPES], "") = Field(default="", description="chart: how the curve goes")  # type: ignore[valid-type]  # fmt: skip
    other: _one_of(["", *SHAPES], "") = Field(default="", description="chart: a second, dashed curve to compare it with. flat: it hardly moves")  # type: ignore[valid-type]  # fmt: skip
    other_words: Text = Field(default="", description="chart: the words at which the dashed curve comes in")
    up: Text = Field(default="", description="chart: what goes up, 1-3 words")
    along: Text = Field(default="", description="chart: what goes along, 1-2 words: 'time'")
    zones: list[Text] = Field(default_factory=list, description="chart: 2-4 parts of the way along, 1-2 words each, instead of `along`")  # fmt: skip
    turns_red: Text = Field(default="", description="chart: the words at which the curve turns red")
    stamp: Text = Field(default="", description="card: 1 word stamped across it, 'wrong'")
    stamp_words: Text = Field(default="", description="the words it is stamped at")
    leave_words: Text = Field(default="", description="many: the words at which those not picked out walk off")
    thinks: Yes = Field(default=False, description="bubble: true if it is thought, not said")  # type: ignore[valid-type]  # fmt: skip

    @model_validator(mode="after")
    def _things(self) -> Figure:
        """A thing for a bare shape where its name gives one, and a name for the one of a group that has none."""

        if self.kind not in ("icons", "flow", "versus", "cycle"):
            return self
        for it in self.items:
            if staging.key(it.icon) in _ONLY_SHAPES:
                it.icon = next((icon for icon, w in _TIMES if re.search(w, it.label.lower())), "")
        if self.kind == "icons" and any(it.label for it in self.items):
            for it in self.items:
                if it.icon and not it.label and not self.stays:
                    it.label = it.icon.replace("-", " ")
        return self


class Scene(_Box):
    beat: int = Field(description="Which script beat this scene shows (0-based)")
    marks: list[Mark] = Field(default_factory=list)
    figures: list[Figure] = Field(default_factory=list)


class Direction(_Box):
    name: Text = Field(description="2-4 words for this reel's idea in pictures")
    why: Text = Field(default="", description="the drawing it keeps coming back to, under 15 words")


class Neon(_Box):
    BY_TOOL: ClassVar[bool] = True
    direction: Direction
    scenes: list[Scene]


ROOMS = (4000, 3200, 2600, 2100)
COUNTED = 1.7

SYSTEM = """You plan the pictures of a short vertical video. A narrator talks. On black, every word appears big \
as it is said, and under the words one glowing white line drawing at a time draws itself, with a touch of red. It \
looks like the best explainer videos: calm, exact, always moving. You get the finished script (never rewrite \
it) and fill in a form. An engine sets the words and draws exactly what you choose.

For each scene:
1. `marks`: the words that carry the sentence, one or two for every sentence, copied exactly, 1 to 3 words each, \
never next to each other. Read alone in order they should give the gist. The rest stays small. Red is for the one \
that hurts, wins or surprises.
2. `figures`: what is drawn, in the order of the words. One to a scene, two when the scene turns. Ask: with the \
sound off, which drawing makes this sentence plain? The drawing shows what the words can't: how it changes, how much, \
what leads to what, which of the two. Never a drawing that only decorates.

The kinds:
- icons: one thing, or two to six together, each with its `icon`. For who or what it is about.
- flow: two to four, an arrow from each to the next. The first causes or becomes the next.
- versus: two, one against the other.
- many: the first item is the crowd (`icon`, `amount` 5 to 50). A second item is how many of them are picked out in red \
(`amount`, `label`): one in five, 7 of 10. `leave_words`: the rest walk off. Also for many that shrink to few or melt into one: \
14 'calendar', the second item `amount` 1, and the rest leave at the word that says so.
- chart: a curve for anything that goes up, down or away over time, also what nobody measured (interest, trust, pain). \
`shape`, `up` and `along` or `zones`. Items are named points on it, each `amount` percent of the way along, with a \
`label` and perhaps an `icon`. `other`: the second thing when two are compared, going the way it is told (`flat` when it hardly changes), or what would have \
happened instead; it comes in at `other_words`.
- bars: two to four amounts the script gives. number: one number the script gives, huge, `label` says of what. ring: \
a share of a whole.
- card: a sheet with one to four short written lines (`text`): a list, a rule, a message, a receipt. When the narrator counts them \
("eight lines"), write the ones that are named; the sheet is filled up to that number, 8 at most, with unnamed lines. A line can be `crossed`. \
`stamp` puts one word across it.
- bubble: `icon` says or thinks `text`: 'user' for a person.
- timeline: two to four moments, `text` the date, `label` what happened. steps: two to four things to do, in order.
- cycle: three or four `icon`s in a circle, each feeding the next.

Rules:
- It keeps going: when the next sentence is about the same drawing, use the same kind with `stays` true and give only what is \
new: another point on the curve, the one now crossed out (same `icon` and `label`), the picked-out ones. Do that at least once \
in a reel, and come back to the main drawing at the end if it fits.
- Each scene has a figure. Vary the kinds: not three the same running, unless it stays.
- `icon` is a plain thing everybody can draw: 'clock', 'frying pan', 'dog', 'castle'. No feelings, actions or whole scenes: \
for an idea take the everyday thing it is about. Those under READY are drawn already; at most \
4 others in a reel. A person is 'user', people are 'users'. A known character is the thing they are known by, with their name as the \
`label`.
- Draw the thing itself, not a sign for it: 'beach' for a beach, not 'wave'; 'map' for being lost, not 'pin'.
- Something too small or strange to see (a gas, a germ, a chemical) is shown by what it is kept in, comes out of or does: 'flask', \
'cloud', 'droplet'. Never a dot, star, circle or square that only stands for it.
- `from_words` is copied from that scene's narration, word for word, in order. A surprise is not drawn before it is said.
- What is counted out loud is drawn in that number: "four of them, no" has four crossed out, "three cups" is three cups, "seven of \
ten" is a crowd of 10 with 7 picked out. If that can't be drawn, draw something that isn't counted.
- Numbers are the ones the narrator says, never made up. A curve without numbers is fine.
- Labels are 1 to 3 words and never repeat the sentence. Leave out every box that has nothing in it.
- Every sentence brings something new into the drawing at its own words (a next item, a point, a cross, `turns_red`, a stamp), so \
nothing stands still for more than about two seconds. Give every item after the first its own `from_words`.
- The opening stops people or nobody sees the rest. Scene 0: the first mark is the word that stings and comes in the first five \
words of the narration, `big` or `serif`, red if it hurts. The first drawing is there from the first word and is one large thing (icons with one \
item, or a chart, number, versus or card) that shows the claim itself, not a small object that only names the topic. It is the real subject as people know it (a phone for a reel, a battery for a battery), \
never something it is compared with. Something happens to it \
before the first two sentences are over: it is crossed out, turns red, falls, or a second thing comes against it."""

EXAMPLE = """Two scenes filled in (from another reel; never copy it). The narrator says: "Your coffee is lying to \
you. It never gives you energy." and then "It just hides how tired you are, for about 5 hours. Then all of it \
comes back at once."
{"beat": 0, "marks": [{"words": "lying", "look": "serif", "red": true}, {"words": "never", "look": "big"}], "figures": [
 {"from_words": "", "kind": "flow", "items": [{"icon": "coffee cup"}, {"icon": "battery", "label": "energy", "from_words": "gives you energy", "crossed": true}]}]}
{"beat": 1, "marks": [{"words": "hides", "look": "serif"}, {"words": "5 hours", "look": "big"}, {"words": "at once", "look": "big", "red": true}], "figures": [
 {"from_words": "", "kind": "chart", "shape": "dip", "up": "how tired you feel", "along": "time", "items": [{"icon": "coffee cup", "amount": 18, "label": "one cup"}, {"amount": 88, "label": "all of it", "from_words": "comes back at once", "red": true}], "turns_red": "Then all of it"}]}"""


# ---- line icons -----------------------------------------------------------------------------------

_LINES = Path(__file__).parent.parent / "assets" / "neon-lines.json.gz"
#: What people say, and what the sets call it.
_CALLED = {
    "person": "user", "man": "user", "woman": "user", "human": "user", "someone": "user", "viewer": "user", "customer": "user",
    "people": "users", "crowd": "users-group", "audience": "users-group", "team": "users-group", "family": "users-group", "friends": "users", "couple": "users",
    "gear": "settings", "cog": "settings", "envelope": "mail", "letter": "mail", "money": "cash", "pound": "currency-pound", "dollar": "currency-dollar",
    "glass": "glass-full", "water": "glass-full", "glass-of-water": "glass-full", "cup": "coffee", "mug": "coffee", "coffee-cup": "coffee", "coffee-mug": "coffee", "tea": "cup", "fire": "flame", "phone": "device-mobile", "smartphone": "device-mobile", "mobile": "device-mobile", "laptop": "device-laptop",
    "tv": "device-tv", "television": "device-tv", "computer": "device-desktop", "camera": "camera", "video": "video", "house": "home", "shop": "building-store", "store": "building-store",
    "office": "building", "company": "building", "city": "buildings", "hospital": "building-hospital", "bank": "building-bank", "castle": "building-castle", "factory": "building-factory",
    "church": "building-church", "bridge": "building-bridge", "lighthouse": "building-lighthouse", "bin": "trash", "rubbish-bin": "trash", "fork-and-knife": "tools-kitchen-2", "cutlery": "tools-kitchen-2",
    "idea": "bulb", "light-bulb": "bulb", "lightbulb": "bulb", "plane": "plane", "aeroplane": "plane", "airplane": "plane", "lightning": "bolt", "energy": "bolt", "earth": "world", "globe": "world",
    "spider-web": "spider", "judge": "gavel", "law": "gavel", "music": "music", "song": "music", "doctor": "stethoscope", "medicine": "pill", "exam": "certificate", "warning": "alert-triangle", "danger": "alert-triangle",
    "timer": "stopwatch", "alarm-clock": "alarm", "paper": "file-text", "document": "file-text", "script": "file-text", "contract": "file-text", "note": "note", "target": "target", "goal": "target", "graph": "chart-line",
    "card": "note", "baby": "baby-carriage", "muscle": "barbell", "gym": "barbell", "dumbbell": "barbell", "weights": "barbell", "fridge": "fridge", "bathroom": "bath", "road-sign": "sign-right", "handshake": "heart-handshake", "deal": "heart-handshake",
    "lift": "elevator", "lorry": "truck", "van": "truck-delivery", "button": "circle-dot", "lift-button": "circle-dot", "push-button": "circle-dot", "finger": "hand-finger", "pointing-finger": "hand-finger",
    "crate": "package", "parcel": "package", "supermarket": "building-store", "open-door": "door-open", "firefighter": "firetruck", "fire-engine": "firetruck", "fireman": "firetruck", "frying-pan": "pan",
    "word": "typography", "words": "typography", "boat": "sailboat", "sweets": "candy", "seed": "seedling", "plant": "plant", "wind": "wind", "cold": "snowflake", "ice": "snowflake", "heat": "temperature", "thermometer": "temperature",
    "wave": "big-wave", "waves": "sea-waves", "sea": "sea-waves", "ocean": "sea-waves", "pin": "map-pin", "location": "map-pin", "lost": "map-question", "footprints": "footsteps", "footprint": "footsteps",
    "gate": "door-open", "dot": "circle-dot", "point": "circle-dot", "drop": "droplet", "tear": "droplet", "tears": "droplet", "chemical": "flask", "gas": "cloud", "wall": "wall",
}  # fmt: skip
# Words that name signs on a screen in icon sets, not things.
_VAGUE = {"one", "two", "three", "four", "five", "six", "ten", "out", "off", "back", "full", "look", "step", "log", "ease", "zoom", "tab", "file", "text", "code", "logic", "math", "equal", "real", "work", "drag", "shut", "press", "wash", "line", "card", "user", "circle", "square", "all", "get", "always", "check", "plus", "minus", "copy", "arrow", "alert", "update", "app", "api"}  # fmt: skip
# Drawn as a speck in a corner of their box: signs for a screen, lost as a picture.
_SPECKS = {"point", "dot", "xmark", "ai", "direction", "wifi-0", "wifi-1", "wifi-low", "wifi-zero", "alert-small", "help-small", "info-small", "loader-quarter"}  # fmt: skip
_FILLER = {"a", "an", "the", "of", "with", "and", "big", "small", "old", "new", "open", "single", "one", "little", "simple", "red", "white"}  # fmt: skip


@functools.lru_cache(maxsize=1)
def _lines() -> dict[str, dict[str, Any]]:
    return json.loads(gzip.decompress(_LINES.read_bytes()))


@functools.lru_cache(maxsize=1)
def _by_word() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for name in _lines():
        for w in set(name.split("-")):
            out.setdefault(w, []).append(name)
    return out


@functools.lru_cache(maxsize=1)
def _by_tag() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for name, icon in _lines().items():
        for w in str(icon.get("t") or "").split():
            out.setdefault(w, []).append(name)
    return out


def _single(word: str) -> str:
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if re.search(r"(?:ch|sh|x|ss)es$", word):
        return word[:-2]
    return word[:-1] if word.endswith("s") and not word.endswith("ss") and len(word) > 3 else word


def find(name: str, *, loose: bool = False) -> str | None:
    """The line icon of this thing. ``loose``: also one that is only filed under the word."""

    k = re.sub(r"[^a-z0-9-]", "", staging.key(name)).strip("-")
    if not k:
        return None
    have = _lines()
    parts = [p for p in k.split("-") if p and p not in _FILLER] or k.split("-")
    ones = [_single(p) for p in parts]
    for q in (k, "-".join(parts), "-".join(ones)):
        if q in _CALLED:
            return _CALLED[q]
        if q in have and q not in _SPECKS:
            return q
    # "guitar" is "guitar-pick" to nobody: the whole of the thing's own name, or nearly.
    fits = [n for n in _by_word().get(ones[-1], []) if n not in _SPECKS and set(ones) <= {_single(p) for p in n.split("-")}]
    fits = [n for n in fits if len(n.split("-")) <= len(ones) + 1 and not n.startswith("case-") and _single(n.split("-")[-1]) in (*ones, "simple", "outline", "alt")]  # fmt: skip
    if fits:
        return min(fits, key=lambda n: (len(n), n))
    # "torii gate" is the torii: one of its words, filed under all the others. Drawing it again cost 0.3p (REEL_0102).
    if len(ones) > 1:
        for w in ones:
            if w in have and w not in _SPECKS and set(ones) - {w} <= {_single(t) for t in str(have[w].get("t") or "").split()}:
                return w
    if loose:
        for w in (ones[-1], *ones[:-1]):
            if w in _CALLED:
                return _CALLED[w]
            if w in have and w not in _SPECKS:
                return w
            if tagged := (_by_tag().get(w) or _by_word().get(w)):
                return min(tagged, key=lambda n: (len(n.split("-")), len(n), n))
    return None


def ready(scenes: list[dict[str, Any]], *also: str) -> str:
    """The icons this script could use, by name."""

    said = " ".join([*also, *(f"{s.get('said') or ''} {s.get('action') or ''}" for s in scenes)]).lower()
    words = dict.fromkeys(_single(w) for w in re.findall(r"[a-z]{3,}", said))
    names: dict[str, None] = {}
    for w in words:
        own = find(w)
        if own and w not in _VAGUE:
            names[own] = None
        if w in _WEAK or w in _VAGUE:
            continue
        for n in sorted(_by_word().get(w, []), key=len)[:3]:
            if len(n.split("-")) <= 2 and not _VAGUE & set(n.split("-")):
                names[n] = None
    always = "user, users, clock, calendar, heart, brain, eye, home, coin, cash, lock, key, trophy, flame, bolt, bulb, phone, door, book, skull, bed, car, star, shield, crown, scale, magnet, hourglass, battery, rocket, bomb, ghost"  # fmt: skip
    return f"READY and close to this script: {', '.join(list(names)[:110]) or 'none'}. Also ready: {always}, and most other everyday things."  # fmt: skip


class LineDrawing(_Box):
    name: Text
    paths: list[str] = Field(description="the `d` of each stroke, in the order a hand would draw them")
    red: int = Field(default=-1, description="which stroke (from 0) is the detail that is red, -1 for none")


class LineDrawings(_Box):
    drawings: list[LineDrawing]


PAINTER = """You draw line icons in the manner of the best open icon sets: a 24 by 24 box, one even line 1.5 wide with round \
ends, no fills. For each name give the `d` of 3 to 12 strokes that together make the thing known at a glance to somebody who \
doesn't see its name.

- The outline everybody knows it by, from the side that shows most, filling the box from 2 to 22. Few, sure, smooth curves \
(C, Q, A) where the real thing curves; never a pile of boxes and circles. Then two to five inner strokes that make it that thing and \
not another: the mane of a lion, the rim and long handle of a frying pan.
- Strokes meet where the parts meet. Nothing floats. Leave air: no two lines closer than 1.5.
- No letters, no shading, no background.

For comparison, this is an 'eye': ["M10 12a2 2 0 1 0 4 0a2 2 0 0 0 -4 0", "M21 12c-2.4 4 -5.4 6 -9 6c-3.6 0 -6.6 -2 -9 -6c2.4 -4 5.4 -6 9 -6c3.6 0 6.6 2 9 6"]
and a 'cooking pot': ["M2 12h20", "M20 12v8a2 2 0 0 1 -2 2H6a2 2 0 0 1 -2 -2v-8", "m4 8 16 -4", "m8.86 6.78 -.45 -1.81a2 2 0 0 1 1.45 -2.43l1.94 -.48a2 2 0 0 1 2.43 1.46l.45 1.8"]"""

_KEPT = "neon_line:"
_D = re.compile(r"^[Mm][\d\s.,\-+eEMmLlHhVvCcSsQqTtAaZz]{3,900}$")


def _sound(d: LineDrawing) -> dict[str, Any] | None:
    # All of it in one path is as good a drawing as one path a stroke.
    given = [s.strip() for p in d.paths for s in re.split(r"(?=M)", p) if s.strip()]
    paths = [p for p in given if _D.match(p)][:20]
    if len(paths) < 2 or len(paths) < 0.7 * len(given):
        return None
    if any(abs(float(n)) > 40 for p in paths for n in re.findall(r"-?\d+\.?\d*", p)):
        return None
    return {"d": paths} | ({"a": d.red} if 0 <= d.red < len(paths) else {})


def _fits(icon: str, fitting: Fitting | None) -> str:
    return fitting(icon, str(_lines()[icon].get("t") or "")) if fitting else icon


def draw_icons(names: list[str], *, db: Any, writer: Any, model: str | None, reel_id: str, fitting: Fitting | None = None) -> dict[str, dict[str, Any]]:  # fmt: skip
    """An icon for every name: from the sets, from an earlier reel, or drawn now and kept."""


    out: dict[str, dict[str, Any]] = {}
    missing: list[str] = []
    for name in dict.fromkeys(n for n in names if n):
        k = staging.key(name)
        if own := find(name):
            if own := _fits(own, fitting):
                out[k] = _bare(own)
        elif db is not None and isinstance(kept := db.get_setting(_KEPT + k), dict) and kept.get("d"):
            out[k] = kept
        else:
            missing.append(name)
    if missing and writer is not None and getattr(writer, "enabled", False):
        ask = missing[:MOST_DRAWN]
        try:
            got = writer.structured(
                purpose="draw_props",
                system=PAINTER,
                prompt="Draw these, using each name exactly as written:\n" + "\n".join(f"- {n}" for n in ask),
                output=LineDrawings,
                subject=reel_id,
                max_tokens=600 + 550 * len(ask),
                effort="low",
                estimate_input_tokens=1100,
                **({"model": model} if model else {}),
            )
            for d in got.drawings:
                k = staging.key(d.name)
                if any(staging.key(n) == k for n in ask) and (icon := _sound(d)):
                    out[k] = icon
                    if db is not None:
                        db.set_setting(_KEPT + k, icon)
        except Exception as exc:  # noqa: BLE001 - the nearest icon there is does for a drawing nobody made
            logging.getLogger(__name__).warning("Reel %s: icons not drawn: %s", reel_id, exc)
    for name in missing:
        k = staging.key(name)
        if k not in out and (near := find(name, loose=True)) and (near := _fits(near, fitting)):
            out[k] = _bare(near)
    return out


def _bare(name: str) -> dict[str, Any]:
    return {k: v for k, v in _lines()[name].items() if k in ("d", "a")}


# ---- the words -------------------------------------------------------------------------------------

#: Size, height of a line and average width of a letter for each look (Neon.tsx LOOKS measures it exactly).
_TYPE = {"plain": (64, 82, 0.51), "big": (136, 147, 0.56), "serif": (156, 159, 0.39)}
#: The same for the look being laid out, when it isn't Glowing lines (linelook.py).
_SIZES: contextvars.ContextVar[dict[str, tuple[int, int, float]]] = contextvars.ContextVar("sizes", default=_TYPE)  # fmt: skip
WIDE = 940
_BREAKS = {"and", "but", "because", "so", "that", "which", "when", "until", "if", "for", "with", "without", "to", "from", "than", "while", "where", "into", "in", "on", "at", "as", "like", "or", "then", "before", "after", "by"}  # fmt: skip
_WEAK = {"the", "a", "an", "of", "to", "and", "or", "but", "is", "are", "was", "it", "its", "it's", "in", "on", "at", "for", "with", "your", "you", "that", "this", "just", "so", "be", "not", "no", "his", "her", "their", "my", "our", "i"}  # fmt: skip


def _wide(words: list[dict[str, Any]]) -> float:
    k = _SIZES.get()
    return sum(len(w["t"]) * k[w["look"]][0] * k[w["look"]][2] + 18 for w in words)


def _marked(timed: list[tuple[str, float]], marks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every word with how it looks. Marks nobody can find in the line are dropped."""

    # At the size the words have here a dash or a full stop is noise; "?" and "!" are not.
    out = [{"t": re.sub(r"(?<!\.)\.$", "", w), "at": max(0.0, round(at - EARLY, 2)), "look": "plain"} for w, at in timed]  # fmt: skip
    heard = [(q[0] if (q := _said(w)) else "") for w, _ in timed]
    after = -1
    for n, m in enumerate(marks):
        want = _said(m["words"])[:4]
        spots = [i for i in range(len(heard) - len(want) + 1) if want and heard[i : i + len(want)] == want]
        # In the order they are said; one named out of turn is still found.
        spots = [i for i in spots if i > after] or spots
        spots = [i for i in spots if all(out[j]["look"] == "plain" for j in range(i, i + len(want)))]
        if not spots:
            continue
        i = after = spots[0]
        for j in range(i, i + len(want)):
            out[j] |= {"look": m["look"], "mark": n} | ({"red": True} if m.get("red") else {})
            if m.get("struck"):
                out[j]["struck"] = round(out[i + len(want) - 1]["at"] + 0.55, 2)
    for i, (w, _) in enumerate(timed):
        out[i]["ends"] = 2 if re.search(r"[.!?…]['\"”’)]*$", w) else 1 if re.search(r"[,;:–—-]$", w) else 0
    return [w for w in out if w["t"].strip(" –—-")]


def _own_marks(timed: list[tuple[str, float]]) -> list[dict[str, Any]]:
    """What stands out where the planner marked nothing: a number, else the longest word, per sentence."""

    marks, sentence = [], []
    for i, (w, _) in enumerate(timed):
        sentence.append(w)
        if re.search(r"[.!?…]['\"”’)]*$", w) or i == len(timed) - 1:
            strong = [q for q in sentence if re.search(r"\d", q)] or [q for q in sentence if _said(q) and _said(q)[0] not in _WEAK]  # fmt: skip
            if strong:
                best = max(strong, key=lambda q: (bool(re.search(r"\d", q)), len(q)))
                marks.append({"words": best, "look": ("big", "serif")[len(marks) % 2], "red": len(marks) % 2 == 1})  # fmt: skip
            sentence = []
    return marks


def _phrases(words: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """The line cut where a voice would: at its stops, and before a joining word when it runs on."""

    out: list[list[dict[str, Any]]] = [[]]
    for i, w in enumerate(words):
        same = i and w.get("mark") is not None and w.get("mark") == words[i - 1].get("mark")
        # Nothing is left behind on a page of its own: "than before" says nothing alone.
        left = next((n + 1 for n, q in enumerate(words[i:]) if q["ends"]), len(words) - i)
        joins = len(out[-1]) >= 6 and w["t"].lower() in _BREAKS and left >= 4
        if out[-1] and not same and (joins or len(out[-1]) >= 14):
            out.append([])
        out[-1].append(w)
        if w["ends"] == 2 or (w["ends"] == 1 and len(out[-1]) >= 2):
            out.append([])
    return [p for p in out if p]


def _rows(phrase: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """The lines of a phrase: small words run on, a big one shares its line only with a few."""

    rows: list[list[dict[str, Any]]] = []
    i = 0
    while i < len(phrase):
        j = i + 1
        if phrase[i].get("mark") is not None:
            while j < len(phrase) and phrase[j].get("mark") == phrase[i]["mark"]:
                j += 1
            run = phrase[i:j]
            last = rows[-1] if rows else []
            if last and len(last) <= 2 and all(w["look"] == "plain" for w in last) and _wide(last + run) <= WIDE:
                last += run
            elif _wide(run) > WIDE * 1.25 and len(run) > 1:
                rows.append([])
                for w in run:
                    if rows[-1] and _wide([*rows[-1], w]) > WIDE:
                        rows.append([])
                    rows[-1].append(w)
            else:
                rows.append(run)
        else:
            while j < len(phrase) and phrase[j].get("mark") is None:
                j += 1
            run = phrase[i:j]
            last = rows[-1] if rows else []
            if last and last[-1].get("mark") is not None and len(run) <= 2 and _wide(last + run) <= WIDE:
                last += run
            else:
                rows.append([])
                for n, w in enumerate(run):
                    # No word left alone on a line of small ones.
                    lone = n == len(run) - 2 and len(run) > 3 and _wide([*rows[-1], w, run[-1]]) > WIDE
                    if rows[-1] and (_wide([*rows[-1], w]) > WIDE or lone):
                        rows.append([])
                    rows[-1].append(w)
        i = j
    return rows


def _high(rows: list[list[dict[str, Any]]]) -> float:
    k = _SIZES.get()
    return sum(max(k[w["look"]][1] for w in r) for r in rows)


def pages(timed: list[tuple[str, float]], marks: list[dict[str, Any]], seconds: float, *, last: bool, most: float = 430) -> list[dict[str, Any]]:  # fmt: skip
    """What is on screen together: a phrase or two, the earlier one going grey as the next is said."""

    if not timed:
        return []
    found: list[list[list[list[dict[str, Any]]]]] = []  # pages of phrases of rows of words
    for phrase in _phrases(_marked(timed, marks)):
        rows = _rows(phrase)
        page = found[-1] if found else None
        count = sum(len(r) for p in page or [] for r in p)
        full = page is None or _high([r for p in page for r in p]) + _high(rows) > most or count + len(phrase) > 14
        if page and not full:
            # A finished sentence of some length makes room for the next.
            full = page[-1][-1][-1]["ends"] == 2 and count >= 6
        if full:
            found.append([])
        found[-1].append(rows)
    out = []
    for n, page in enumerate(found):
        starts = [p[0][0]["at"] for p in page]
        ends = round(found[n + 1][0][0][0]["at"] + 0.04, 2) if n + 1 < len(found) else round(seconds, 3)
        lines = []
        for k, rows in enumerate(page):
            for r in rows:
                words = [{q: v for q, v in w.items() if q not in ("mark", "ends")} for w in r]
                words[-1]["t"] = re.sub(r"(?<=.)[,;:]$", "", words[-1]["t"])
                lines.append({"words": words} | ({"dims": starts[k + 1]} if k + 1 < len(page) else {}))
        out.append({"at": starts[0], "out": ends, "lines": lines, "high": _high([r for p in page for r in p])})
    if out and last:
        out[-1]["stays"] = True
    return out


# ---- the drawings ------------------------------------------------------------------------------------

#: How many things each kind holds, fewest and most.
_HOLDS = {"icons": (1, 6), "flow": (2, 4), "versus": (2, 2), "many": (1, 2), "chart": (0, 4), "bars": (2, 4), "number": (1, 1), "card": (0, 8), "bubble": (1, 1), "ring": (1, 1), "timeline": (2, 4), "steps": (2, 4), "cycle": (3, 4)}  # fmt: skip
_WRITTEN = {"card", "bubble", "timeline", "steps", "number"}
_BEFORE = -9.0
_TICK = re.compile(r"\s*[✓✔☑✅]\ufe0f?\s*")
#: These show nothing at all before their first thing comes.
_BARE = {"icons", "flow", "versus", "many", "bars", "number", "ring", "timeline", "steps", "cycle"}
_STILL = re.compile(r"\b(?:hardly|barely|scarcely) (?:\w+ )?(?:moved?|changed?|dropped|fell|budged?)\b|\b(?:stayed|stays|held|holds) (?:flat|steady|the same|level)\b|\bdidn't (?:move|change|drop|budge)\b", re.IGNORECASE)  # fmt: skip


def _item(it: dict[str, Any], kind: str, at: float, icons: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    out: dict[str, Any] = {"at": round(at, 2), "name": staging.key(it["icon"])}
    if icon := icons.get(staging.key(it["icon"])):
        out["icon"] = icon
    if it["label"] and staging.key(it["label"]) not in ("none", "n-a"):
        # Cut off in the middle ("onions cry for a") it reads as a fault: a whole sentence is left out instead.
        words = it["label"].split()
        if len(words) <= 4 or "icon" not in out:
            out["label"] = " ".join(words[:4])
    if it["text"] and kind in {*_WRITTEN, "bars", "ring"}:
        out["text"] = " ".join(it["text"].split()[: 12 if kind == "bubble" else 7])
    if it["amount"]:
        out["amount"] = float(it["amount"])
    if it["red"]:
        out["red"] = True
    if kind in ("icons", "flow", "versus", "cycle") and "icon" not in out:
        return None
    if kind in _WRITTEN and not (out.get("text") or out.get("label")):
        return None
    if kind == "many" and "icon" not in out and "amount" not in out:
        return None
    if kind == "bars" and not out.get("amount"):
        return None
    if kind == "number" and "text" not in out:
        out["text"] = f"{out['amount']:,.10g}" if out.get("amount") else out.pop("label")
    return out


def _done(it: dict[str, Any]) -> dict[str, Any]:
    """The thing as it is once the change it waits for has come."""

    then = it.get("then") or {}
    return {k: v for k, v in it.items() if k != "then"} | {k: v for k, v in then.items() if k != "at"}


def _same(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if a["name"] and a["name"] == b["name"]:
        return True
    said = [{staging.key(q[k]) for k in ("text", "label") if q.get(k)} for q in (a, b)]
    return bool(said[0] & said[1])


def _digits(text: Any) -> list[str]:
    return [n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,.]*", str(text or ""))]


def _heard(said: str) -> set[str]:
    """The numbers the narrator gives, also as a word, and the days in the weeks they name."""

    line = said.lower()
    heard = set(_digits(line)) | {str(_number(w)) for w in re.findall(rf"\b{_N}\b", line)}
    return heard | {str(7 * _number(w)) for w in re.findall(rf"\b{_N}[ -]weeks?\b", line)}


def _known(fig: dict[str, Any], said: str) -> bool:
    """Only numbers the narrator gives are drawn as numbers."""

    if fig["kind"] not in ("number", "bars", "ring"):
        return True
    heard = _heard(said)
    if fig["kind"] == "bars":
        # Which one is longer still holds: only the number nobody says goes.
        for it in fig["items"]:
            if any(n not in heard for n in _digits(it.get("text"))):
                it["text"] = ""
            elif not it.get("text") and f"{it.get('amount', 0):g}" in heard:
                it["text"] = f"{it['amount']:g}"
        return True
    return all(n in heard for it in fig["items"] for n in _digits(it.get("text")))


_NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_N = rf"(\d+|one|{'|'.join(_NUMBERS)})"
_LISTED = "lines|things|rules|tips|steps|words|items|reasons|sentences|ideas|jobs|tasks|mistakes|questions|ingredients|points|ways|habits|options|names|signs|facts"  # fmt: skip


def _number(word: str) -> int:
    return 1 if word == "one" else _NUMBERS.get(word) or int(word)


def counted(filled: list[dict[str, Any]], said: str, sheet: dict[str, Any]) -> list[dict[str, Any]]:
    """The drawings with as many of a thing as the narrator says. The planner writes four lines on a sheet of
    "eight lines" (REEL_0082). ``sheet``: the list the reel is about so far, its `total` and `titles`."""

    line = re.sub(r"\[[^\]]*\]|[^a-z0-9' ]", " ", said.lower())
    line = " ".join(line.split())
    whole = re.search(rf"\b{_N} (?:\w+ )?(?:{_LISTED})\b", line) or re.search(rf"\bthere(?:'s| are| were) (?:only |just )?{_N}\b", line)  # fmt: skip
    part = re.search(rf"\b{_N} of (?:them|these|those)\b", line)
    share = re.search(rf"\b{_N} (?:out of|of|in)(?: every)? {_N}\b", line)
    if whole and _number(whole[1]) < 2:
        whole = None  # "one thing" is no list
    if whole:
        sheet["total"] = _number(whole[1])
        sheet["titles"] = set()
    out = []
    for f in filled:
        f = {**f, "items": [dict(it) for it in f["items"]]}
        its, title = f["items"], staging.key(f["title"])
        if f["kind"] == "card" and its:
            if sheet.get("total") and (whole or part or (title and title in sheet["titles"])):
                f["total"] = sheet["total"]
                sheet["titles"].add(title)
            if part:
                f["cross"] = _number(part[1])
        elif f["kind"] == "many" and share and its and 1 < _number(share[2]) <= 50 and _number(share[1]) < _number(share[2]):  # fmt: skip
            its[0]["amount"] = _number(share[2])
            if len(its) > 1:
                its[1]["amount"] = _number(share[1])
        elif f["kind"] == "icons" and len(its) == 1 and its[0]["icon"] and not f["stays"]:
            for hit in re.finditer(rf"(?=\b{_N} (?:\w+ )?([a-z]{{3,}})\b)", line):
                if 1 < _number(hit[1]) <= _HOLDS["icons"][1] and find(hit[2]) == (find(its[0]["icon"]) or ""):
                    f["items"] = its + [{**its[0], "label": "", "from_words": ""} for _ in range(_number(hit[1]) - 1)]  # fmt: skip
                    break
        out.append(f)
    return out


def _fill(items: list[dict[str, Any]], total: int, cross: int, late: float, until: float) -> None:
    """A sheet's unnamed lines up to ``total``, and ``cross`` of its lines crossed out."""

    most = _HOLDS["card"][1]
    for n in range(min(total, most) - len(items) if total <= most else 0):
        items.append({"at": round(min(late + 0.1 * (n + 1), until), 2), "name": "", "blank": True})
    gone = [it["crossed"] for it in items if "crossed" in it]
    # One crossed out is one example; two or more are meant to be all of them.
    if len(gone) > 1:
        rest = [it for it in items if "crossed" not in it][: max(0, cross - len(gone))]
        for n, it in enumerate(rest):
            it["crossed"] = round(min(max(gone) + 0.15 * (n + 1), until), 2)


#: Their things come one after the other, each when it is said.
_ONE_BY_ONE = {"icons", "flow", "versus", "bars", "timeline", "steps", "card"}


def _named(it: dict[str, Any], timed: list[tuple[str, float]], after: int) -> tuple[float, int] | None:
    """When the narrator says this thing by its own name."""

    for name in (it["label"], it["icon"], it["text"]):
        words = [w for w in _said(name) if w not in _WEAK]
        for q in ([" ".join(_said(name))] if len(words) > 1 else []) + [w for w in words if len(w) > 2 and not w.isdigit()]:
            if hit := moment(q, timed, after):
                return hit
    return None


def figures(spec: dict[str, Any], filled: list[dict[str, Any]], icons: dict[str, dict[str, Any]], before: dict[str, Any] | None, said: str) -> list[dict[str, Any]]:  # fmt: skip
    """The scene's drawings with their moments. ``before``: what the last scene ended on."""

    timed, seconds = spec.get("timed") or [], float(spec["seconds"])
    out: list[dict[str, Any]] = []
    after = 0
    for k, f in enumerate(filled):
        found = moment(f["from_words"], timed, after) if f["from_words"] else None
        at = max(0.0, found[0] - 0.15) if found and (out or found[0] > 0.9) else 0.0
        if out:
            # Two drawings never share a moment, and none is a flash.
            at = max(at, out[-1]["at"] + 1.1) if found else out[-1]["at"] + max(1.4, (seconds - out[-1]["at"]) / 2)
        if at > seconds - 0.7:
            continue
        after = found[1] if found else after
        prev = out[-1] if out else before
        kind = f["kind"]
        stays = bool(f["stays"] and prev and (prev["kind"] == kind or not f["items"]))
        if stays:
            kind = prev["kind"]
        items: list[dict[str, Any]] = [{**it, "at": _BEFORE} | {k: _BEFORE for k in ("crossed", "ticked", "quiets") if k in it} for it in map(_done, prev["items"])] if stays else []  # fmt: skip
        late, look = at, after
        own = [_named(it, timed, look) if n and not it["from_words"] and kind in _ONE_BY_ONE else None for n, it in enumerate(f["items"])]  # fmt: skip
        # Everything at once, and then nothing for seconds: one after the other instead.
        ends = seconds
        if k + 1 < len(filled):
            following = moment(filled[k + 1]["from_words"], timed, after) if filled[k + 1]["from_words"] else None
            ends = max(at + 1.1, following[0] - 0.15) if following else at + max(1.4, (seconds - at) / 2)
        alone = kind in _ONE_BY_ONE and before is not None and not f.get("total") and not stays and not any(own) and not any(it["from_words"] for it in f["items"])
        step = min(1.4, max(0.16, (ends - at - 1.2) / max(1, len(f["items"])))) if alone else 0.16
        for n, it in enumerate(f["items"]):
            heard = moment(it["from_words"], timed, look) if it["from_words"] else own[n]
            if heard and not it["from_words"] and not late <= heard[0] < ends - 0.4:
                heard = None
            when = max(at, heard[0] - 0.12) if heard else (late + (step if n else 0.1))
            when = min(when, seconds - 0.5)
            look, late = heard[1] if heard else look, when
            # "find the folder ✓" is the line that is there already, ticked (REEL_0091 wrote it twice).
            ticked = kind == "card" and bool(_TICK.search(it["text"]))
            new = _item(it | {"text": _TICK.sub("", it["text"]).strip()} if ticked else it, kind, when, icons)
            if new is None:
                continue
            if kind == "chart" and n == 0 and not stays:
                new.setdefault("amount", 0.0)  # the start of the curve
            old = next((q for q in items if not q.get("blank") and _same(q, new)), None) if stays else None
            if old:
                change = {k: new[k] for k in ("red", "label", "amount") if k in new and new[k] != old.get(k)}
                if change and when > at + 0.3:
                    # At its word, not before it is said.
                    old["then"] = {"at": round(when, 2), **change}
                else:
                    old |= change
                if it["crossed"]:
                    old["crossed"] = round(when, 2)
                if ticked:
                    old["ticked"] = round(when, 2)
                continue
            if ticked:
                new["ticked"] = round(min(when + 0.6, seconds - 0.3), 2)
            if it["crossed"]:
                # Seen first, then crossed out.
                new["crossed"] = round(min(when + 0.6, seconds - 0.3), 2)
            unnamed = next((i for i, q in enumerate(items) if q.get("blank") and "crossed" not in q), None)
            if unnamed is None:
                items.append(new)
            else:
                items[unnamed] = new  # one of the counted lines gets its name
        if kind == "card" and items:
            _fill(items, f.get("total") or 0, f.get("cross") or 0, late, seconds - 0.3)
        few, most = _HOLDS[kind]
        if kind == "many" and stays and len(items) > 2:
            items = [items[0], items[-1]]
        items = items[-most:] if kind == "chart" else items[:most]
        fig: dict[str, Any] = {"kind": kind, "at": round(at, 2), "items": items}
        if stays:
            fig |= {k: prev[k] for k in ("title", "shape", "up", "along", "zones", "other", "stamp", "thinks") if k in prev}
            fig |= {k: _BEFORE for k in ("reds", "other_at", "away") if k in prev}
            if "stamp" in fig:
                fig["stamp"] = {**fig["stamp"], "at": _BEFORE}
            fig |= {"held": True, "age": round(prev.get("age", 0.0) + prev["out"] - prev["at"] if not out else prev.get("age", 0.0) + at - prev["at"], 2)}  # fmt: skip
        fig |= {k: " ".join(f[k].split()[:4]) for k in ("title", "up", "along") if f[k]}
        if kind == "chart":
            if f["shape"]:
                fig["shape"] = f["shape"]
            fig.setdefault("shape", "rises")
            if zones := [" ".join(z.split()[:3]) for z in f["zones"] if z][:4]:
                fig["zones"] = zones
            other = "flat" if f["other"] and _STILL.search(str(spec.get("said") or "")) and fig["shape"] != "flat" else f["other"]
            if other and other != fig["shape"]:
                hit = moment(f["other_words"], timed) if f["other_words"] else None
                fig |= {"other": other, "other_at": round(max(at + 0.2, min(hit[0], seconds - 0.8)) if hit else at + (0.2 if stays else 1.0), 2)}  # fmt: skip
                fig.setdefault("reds", fig["other_at"])
            if f["turns_red"] and (red := moment(f["turns_red"], timed)):
                fig["reds"] = round(max(at + 0.3, red[0]), 2)
            named = [i for i, it in enumerate(items) if it["at"] > at + 0.8]
            if named and seconds - items[named[-1]]["at"] > 1.2:
                fig["close"] = {"at": round(items[named[-1]]["at"] + 0.15, 2), "item": named[-1]}
        if kind == "card" and f["stamp"]:
            hit = moment(f["stamp_words"], timed) if f["stamp_words"] else None
            fig["stamp"] = {"text": " ".join(f["stamp"].split()[:2]).lower(), "at": round(min(seconds - 0.4, max(at + 0.5, hit[0] if hit else seconds * 0.7)), 2)}  # fmt: skip
        if kind == "many":
            if items and (away := moment(f["leave_words"], timed) if f["leave_words"] else None):
                fig["away"] = round(max(at + 0.8, away[0]), 2)
            if len(items) == 2 and items[1].get("amount", 1) >= items[0].get("amount", 10):
                items[1]["amount"] = 1.0
        if kind == "bubble" and f["thinks"]:
            fig["thinks"] = True
        if kind == "ring" and items and not 0 < items[0].get("amount", 0) <= 100:
            continue
        if len(items) < few:
            if not items or kind in ("bars", "cycle") and not all("icon" in it for it in items):
                continue
            fig["kind"] = "card" if kind in ("timeline", "steps") and not all("icon" in it for it in items) else "icons"
            for it in items if fig["kind"] == "icons" and kind in ("timeline", "steps") else []:
                # One moment on its own is the thing, by its name: a sheet that says "0s" says nothing.
                text = it.pop("text", "")
                it.setdefault("label", text)
            if fig["kind"] == "icons" and not all("icon" in it for it in items):
                continue
        if kind == "bars":
            _known(fig, said)
        elif not _known({**fig, "items": [_done(q) for q in items]}, said):
            continue
        first = min((it["at"] for it in items), default=at)
        # A sheet with nothing on it yet is as empty.
        empty = kind == "card" and bool(items) and first > at + 0.9
        if (kind in _BARE or empty) and not stays and first > at + 0.4:
            # Nothing of it is there yet: REEL_0084 showed a few small words on black for four seconds.
            if out or before:
                fig["at"] = round(first - 0.1, 2)  # what was drawn last stays until then
            else:
                items[0]["at"] = round(at + 0.1, 2)
        if out:
            out[-1]["out"] = fig["at"]
            if stays:
                out[-1]["holds"] = True
        fig["out"] = seconds
        out.append(fig)
    return out


def _nearest(spec: dict[str, Any], fitting: Fitting | None = None) -> list[dict[str, Any]]:
    """A drawing for a scene that came without: the plain things its own line names, or none.

    Only everyday names known to be a thing: a keyboard key for "show up" is worse than words alone."""

    found: list[str] = []
    for w in re.findall(r"[a-z]{3,}", str(spec.get("said") or "").lower()):
        if w not in ("lost", "wave", "waves", "location", "pin", "point", "word", "words") and (name := _CALLED.get(w) or _CALLED.get(_single(w))) and (name := _fits(name, fitting)) and name not in found:
            found.append(name)
    if not found:
        return []
    return [Figure(from_words="", kind="icons", items=[Item(icon=n) for n in found[:2]]).model_dump()]


# ---- from the form to scenes -------------------------------------------------------------------------

TOP, LOW = 215, 1490


def _place(pages_: list[dict[str, Any]], figs: list[dict[str, Any]], *, under: bool, keep: float | None, hook: bool = False) -> None:  # fmt: skip
    """Words over the drawing, or under it; and alone in the middle where nothing is drawn."""

    if hook and pages_:
        grow = max(1.0, min(HOOK, 560 / pages_[0]["high"]))
        pages_[0]["high"] *= grow
    seen = [p for p in pages_ if any(f["at"] < p["out"] - 0.3 and f["out"] > p["at"] + 0.3 for f in figs)]
    tall = max((p["high"] for p in seen), default=0)
    if under and tall:
        y, h = 230, min(640, LOW - 230 - tall - 70)
        words = y + h + 70
    else:
        words = TOP
        # A drawing that goes on keeps its place.
        y = keep if keep is not None else max(600, TOP + tall + 50)
        h = min(780, LOW - y)
    for f in figs:
        f |= {"y": round(y), "h": round(h)}
    for p in pages_:
        high = p.pop("high")
        if p in seen:
            # Tall pages under a drawing that was placed for shorter ones get smaller.
            room = (y - TOP - 30) if not under else LOW + 60 - words
            p |= {"y": round(words), "scale": round(min(1.0, room / max(1, high)), 3)}
        else:
            p |= {"y": 800, "mid": True, "scale": 1.0 if high > 520 else 1.22}
        if hook and p is pages_[0]:
            p["scale"] = round(p["scale"] * grow, 3)


def to_document(filled: dict[str, Any], scenes: list[dict[str, Any]], icons: dict[str, dict[str, Any]], look: dict[str, Any] | None = None, fitting: Fitting | None = None) -> dict[str, Any]:  # fmt: skip
    """The form as scenes, one per beat of the script, whatever was left out of it. ``look``: None is
    Glowing lines."""

    if look is None:
        return _laid_out(filled, scenes, icons, "always", "mix", fitting)
    sizes = {k: (v["size"], round(v["size"] * v["high"]), v["wide"]) for k, v in linelook.types(look).items()}
    token = _SIZES.set(sizes)
    try:
        return _laid_out(filled, scenes, icons, look["drawings"], look["words"], fitting) | {"look": look}
    finally:
        _SIZES.reset(token)


def _laid_out(filled: dict[str, Any], scenes: list[dict[str, Any]], icons: dict[str, dict[str, Any]], drawings: str, words_at: str, fitting: Fitting | None = None) -> dict[str, Any]:  # fmt: skip
    by_beat = {sc["beat"]: sc for sc in reversed(filled.get("scenes") or [])}
    said = " ".join(str(s.get("said") or "") for s in scenes)
    out = []
    before: dict[str, Any] | None = None
    drawn = 0
    sheet: dict[str, Any] = {"titles": set()}
    for i, spec in enumerate(scenes):
        sc = by_beat.get(i) or {}
        timed = list(spec.get("timed") or [])
        if not timed:
            words = " ".join(spec.get("lines") or []).split()
            timed = [(w, 0.15 + n * 0.32) for n, w in enumerate(words)]
            spec = {**spec, "timed": timed}
        asked = counted(sc.get("figures") or [], str(spec.get("said") or ""), sheet)
        figs = figures(spec, asked, icons, before, said) if drawings != "never" else []
        if not figs and not sc.get("figures") and drawings == "always":
            plain = _nearest(spec, fitting)
            figs = figures(spec, plain, {it["icon"]: _bare(it["icon"]) for f in plain for it in f["items"]}, None, said)  # fmt: skip
        if drawings == "always" and before is not None and (not figs or figs[0]["at"] > 0.8):
            # Never an empty screen while somebody talks: the last drawing waits for the next one.
            until = figs[0]["at"] if figs else float(spec["seconds"])
            stale = until + _still_for(before) > STILL
            if stale:
                # It has said what it had to say. Something the narrator names now, or the words alone, large.
                near = _nearest({**spec, "said": " ".join(w for w, at in timed if at < until - 0.8)}, fitting)
                near = [f for f in near if {it["icon"] for it in f["items"]}.isdisjoint(it.get("name") for it in before["items"])]
                new = figures({**spec, "seconds": until}, near, {it["icon"]: _bare(it["icon"]) for f in near for it in f["items"]}, before, said) if until > 1.2 else []  # fmt: skip
                if new:
                    new[-1]["out"] = until
                    figs = new + figs
                    until = new[0]["at"]
            if not stale or (figs and 0.05 < until < 0.8):
                figs.insert(0, _waits(before, until))
        marks = sc.get("marks") or _own_marks(timed)
        if i == 0:
            marks = _hook_marks(timed, marks)
        written = pages(timed, marks, float(spec["seconds"]), last=i == len(scenes) - 1)
        goes_on = bool(figs and figs[0].get("held") and before is not None)
        if goes_on:
            before["holds"] = True
        # Now and then the drawing is on top: always the same half of the screen gets dull.
        under = not goes_on and bool(figs) and drawn % 4 == 2 and all(f["kind"] in ("number", "card", "bubble", "icons", "flow", "versus") for f in figs)  # fmt: skip
        if words_at != "mix" and not goes_on:
            under = bool(figs) and words_at == "bottom"
        if goes_on and before["y"] < 400:
            under = True
        _place(written, figs, under=under, keep=before["y"] if goes_on and not under else None, hook=i == 0)
        drawn += bool(figs)
        if i == len(scenes) - 1 and figs:
            figs[-1]["holds"] = True  # it ends on its picture, not on black
        if i == 0:
            _open(written, figs)
        out.append({"beat": i, "seconds": float(spec["seconds"]), "layers": [{"kind": "neon", "index": i, "pages": written, "figures": figs}]})  # fmt: skip
        before = figs[-1] if figs else None
    return {"neon": True, "direction": {**(filled.get("direction") or {"name": "Lines on black", "why": ""})}, "scenes": out}  # fmt: skip


def _waits(before: dict[str, Any], until: float) -> dict[str, Any]:
    """The last scene's drawing, still there and finished, until ``until``."""

    fig = {k: v for k, v in before.items() if k not in ("holds", "close")}
    fig |= {k: _BEFORE for k in ("reds", "other_at", "away") if k in fig}
    if "stamp" in fig:
        fig["stamp"] = {**fig["stamp"], "at": _BEFORE}
    fig["items"] = [{**it, "at": _BEFORE} | {k: _BEFORE for k in ("crossed", "ticked", "quiets") if k in it} for it in map(_done, before["items"])]  # fmt: skip
    return fig | {"at": 0.0, "out": until, "held": True, "still": _still_for(before), "age": round(before.get("age", 0.0) + before["out"] - before["at"], 2)}  # fmt: skip


#: How long a drawing may stand there with nothing new in it, once it is taken into the next scene.
STILL = 5.0


def _still_for(fig: dict[str, Any]) -> float:
    """How long nothing has changed in a drawing by the time its scene ends."""

    moments = [fig["at"], fig.get("reds", _BEFORE), fig.get("other_at", _BEFORE), fig.get("away", _BEFORE), (fig.get("stamp") or {}).get("at", _BEFORE)]  # fmt: skip
    for it in fig["items"]:
        moments += [it["at"], it.get("crossed", _BEFORE), it.get("ticked", _BEFORE), (it.get("then") or {}).get("at", _BEFORE)]
    fresh = max(m for m in moments if m is not None)
    carried = fig.get("still", 0.0) if fig.get("held") and fresh <= fig["at"] else 0.0
    return round(carried + fig["out"] - max(fresh, 0.0), 2)


#: The first page of words, against the size words have later on.
HOOK = 1.42


def _hook_marks(timed: list[tuple[str, float]], marks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The first few words have one that stands out, whatever the planner left small."""

    first = _phrases(_marked(timed, marks))[:1]
    if not first or any(w["look"] != "plain" for w in first[0][:7]):
        return marks
    own = _own_marks([(w["t"], w["at"]) for w in first[0][:7]])
    return [{**m, "look": "big"} for m in own[:1]] + marks


def _open(written: list[dict[str, Any]], figs: list[dict[str, Any]]) -> None:
    """Frame one is what people see in the feed: the claim stands there, large, and the drawing is under way."""

    if written:
        first = written[0]
        first["at"], first["hook"] = -1.0, True
        words = [w for line in first["lines"] for w in line["words"]]
        words[0]["t"] = words[0]["t"][:1].upper() + words[0]["t"][1:]
        # Up to and with the first word that stands out, if that comes soon. It is the one that stops people.
        strong = next((n for n, w in enumerate(words) if w["look"] != "plain"), len(words))
        while strong + 1 < len(words) and words[strong + 1]["look"] != "plain":
            strong += 1
        there = strong + 1 if strong < 8 else 2
        for n, w in enumerate(words):
            if n < there or w["at"] < 0.3:
                w["at"] = round(min(w["at"], -0.6), 2)
    if figs and figs[0]["at"] <= 0.3:
        first = figs[0]
        first["hook"] = True
        # Half drawn at the first frame, so that it is seen being drawn.
        shift = first["at"] + 0.45
        for it in first["items"]:
            if it["at"] <= 0.45:
                it["at"] = round(it["at"] - shift, 2)
        first["at"] = round(first["at"] - shift, 2)


def told(look: dict[str, Any] | None, notes: str = "") -> str:
    """SYSTEM for a reel in another look than Glowing lines."""

    if look is None:
        return SYSTEM
    text = SYSTEM.replace(
        "On black, every word appears big as it is said, and under the words one glowing white line drawing at a time"
        " draws itself, with a touch of red.",
        f"Every word appears big as it is said, and with the words one line drawing at a time draws itself: {linelook.in_words(look)}.",
    ).replace("It looks like the best explainer videos: calm, exact, always moving. ", "")
    text += (
        "\n- `red` means the accent colour, whatever that is in this look."
        + (f"\n\nTHIS STYLE. How its drawings are used: {notes}" if notes else "")
    )
    if look["drawings"] == "some":
        text += "\nIn this style some scenes are words alone: give those no figures. Never the first one."
    if look["drawings"] == "never":
        text += "\nThis style has words only: leave `figures` empty everywhere, and choose the marks with twice the care."
    return text


def names(filled: dict[str, Any]) -> list[str]:
    return [it["icon"] for sc in filled.get("scenes") or [] for f in sc.get("figures") or [] for it in f["items"] if it["icon"]]  # fmt: skip


def plain(scenes: list[dict[str, Any]], look: dict[str, Any] | None = None, fitting: Fitting | None = None) -> dict[str, Any]:
    """The reel in this style with no planner to ask: its words, and the plain things they name."""

    return to_document({}, scenes, {}, look, fitting)


def police(document: dict[str, Any], scenes: list[dict[str, Any]]) -> dict[str, Any]:
    """The finished design. `cuts` are the moments something new is drawn, for whoever checks it."""

    look = document.get("look")
    palette = [look["back"], look["back2"], look["ink"], look["accent"], linelook.for_drawing(look)["quiet"], look["ink"]] if look else PALETTE  # fmt: skip
    out = []
    for sc, spec in zip(document["scenes"], scenes, strict=True):
        seconds = round(float(spec["seconds"]), 3)
        layer = sc["layers"][0]
        for f in layer["figures"]:
            f.pop("still", None)
            for it in f["items"]:
                it.pop("name", None)
        cuts: list[float] = []
        for at in sorted([f["at"] for f in layer["figures"]] + [p["at"] for p in layer["pages"]]):
            if at > 0.8 and at < seconds - 0.8 and (not cuts or at - cuts[-1] > 0.8):
                cuts.append(at)
        out.append({"seconds": seconds, "background": {"kind": "gradient", "colors": palette[:2]}, "atmosphere": [], "layers": [layer], "transition": "cut", "camera": "none", "cuts": cuts})  # fmt: skip
    asked = document.get("direction") or {}
    direction = {"name": str(asked.get("name") or "Lines on black")[:80], "why": str(asked.get("why") or "")[:240], "palette": list(palette), "texture": "none", "furniture": "none"}  # fmt: skip
    if look:
        direction["look"] = linelook.for_drawing(look)
    return {"direction": direction, "scenes": out}


def is_one(design: dict[str, Any]) -> bool:
    return any(la.get("kind") == "neon" for sc in design.get("scenes") or [] for la in sc.get("layers") or [])


def cover_at(design: dict[str, Any]) -> float:
    """A moment that shows the first words and the first drawing whole."""

    sc = design["scenes"][0]
    page = sc["layers"][0]["pages"][:1]
    said = max((w["at"] for p in page for line in p["lines"] for w in line["words"]), default=1.0)
    return round(max(0.6, min(said + 0.5, page[0]["out"] - 0.3 if page else 9.0, sc["seconds"] - 0.3)), 2)


def calm(design: dict[str, Any]) -> list[float]:
    """The seconds of the reel at which a page of words is all there and nothing leaves yet."""

    out, start = [], 0.0
    for sc in design["scenes"] if is_one(design) else []:
        for la in sc["layers"]:
            for p in la.get("pages") or []:
                said = max(w["at"] for line in p["lines"] for w in line["words"])
                if p["out"] - said > 0.8:
                    out.append(round(start + min(said + 0.5, p["out"] - 0.35), 2))
        start += sc["seconds"]
    return out


#: What is heard at each kind of moment, unless the reel's style has sounds of its own.
HEARD = {"word": "", "drawing": "", "point": "pop", "cross": "marker", "stamp": "thud"}
_LOUD = {"word": 0.5, "drawing": 0.4, "point": 0.45, "cross": 0.6, "stamp": 0.8}


def cues(design: dict[str, Any], heard_at: dict[str, str] | None = None) -> list[list[dict[str, Any]]]:
    """The few things you hear: a stamp, a cross, a point landing. Short and quiet, under the voice."""

    use = HEARD if heard_at is None else heard_at
    out = []
    for sc in design["scenes"]:
        heard: list[dict[str, Any]] = []
        for la in sc["layers"]:
            at: list[tuple[str, float]] = [
                ("word", w["at"])
                for p in la.get("pages") or []
                for line in p["lines"]
                for n, w in enumerate(line["words"])
                # A marked phrase is one hit, not one for each of its words.
                if w["look"] != "plain" and (n == 0 or line["words"][n - 1]["look"] != w["look"])
            ]
            for f in la.get("figures") or []:
                if f.get("stamp"):
                    at.append(("stamp", f["stamp"]["at"] + 0.12))
                if not f.get("held"):
                    at.append(("drawing", f["at"] + 0.05))
                at += [("cross", it["crossed"]) for it in f["items"] if "crossed" in it]
                at += [("point", it["at"]) for it in f["items"] if f["kind"] == "chart" and it["at"] > 0]
            heard += [{"at": when, "what": use[k], "loud": _LOUD[k]} for k, when in at if use.get(k) and when >= 0]  # fmt: skip
        out.append(sorted(heard, key=lambda c: c["at"]))
    return out
