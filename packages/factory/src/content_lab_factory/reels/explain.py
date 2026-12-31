"""Pictures for a narrator who explains something.

form.py asks who stands where and does what, which is right for people in a scene and wrong for
"honey never goes off because it has almost no water in it". Here the planner says, phrase by phrase,
which things we look at and how they belong together. Everything about where they go, how big they are
and when they come in is worked out: by this module from the voice, and by Explain.tsx.
"""

from __future__ import annotations

import copy
import re
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from typing import Any, ClassVar

from pydantic import ConfigDict, Field

from content_lab_factory.reels import (
    casting,
    colour,
    faith,
    fandom,
    form,
    places,
    propmaker,
    sheet,
    staging,
    stock,
)
from content_lab_factory.reels.form import Text, _Box, _one_of

HOWS = ["one", "together", "side-by-side", "leads-to", "inside", "parts", "steps", "bars", "many"]
KINDS = ["thing", "animal", "person", "number", "words"]
#: What a thing can do on its own, by the names Explain.tsx and toon/Happen.tsx know.
DOES = ["", "grow", "shrink", "shake", "spin", "bounce", "fall", "fly", "drive", "open", "close", "on", "off", "appear", "vanish", "crumble", "explode", "burn", "smoke", "steam", "leak", "ring", "sparkle", "splash"]  # fmt: skip
HAPPENS = {"burn", "smoke", "steam", "leak", "ring", "sparkle", "splash", "explode"}
#: A house painted sliding into the sea was tipped over as well, and nobody knew what it was.
PAINTED = HAPPENS | {"fall", "crumble"}
#: What one of two can do to the other, by the names contact.ts knows, and how a narrator says it.
CONTACTS = {
    "hit": r"punch(?:es|ed|ing)?|hits?|hitting|slap(?:s|ped|ping)?|smack(?:s|ed|ing)?|whack(?:s|ed|ing)?",
    "kick": r"kick(?:s|ed|ing)?",
    "push": r"push(?:es|ed|ing)?|shov(?:es?|ed|ing)",
    "grab": r"grab(?:s|bed|bing)?|seiz(?:es?|ed|ing)",
    "grab-by-leg": r"dangl(?:es?|ed|ing)",
    "lift": r"lift(?:s|ed|ing)?|hoist(?:s|ed|ing)?|pick(?:s|ed|ing)?",
    "carry": r"carr(?:y|ies|ied|ying)",
    "catch": r"catch(?:es|ing)?|caught",
    "throw": r"throw(?:s|n|ing)?|threw|toss(?:es|ed|ing)?|hurl(?:s|ed|ing)?|chuck(?:s|ed|ing)?|fling(?:s|ing)?|flung",
    "slam": r"slam(?:s|med|ming)?|smash(?:es|ed|ing)?",
    "drag": r"drag(?:s|ged|ging)?",
    "hug": r"hug(?:s|ged|ging)?",
}  # fmt: skip
MOST_ITEMS = 5
#: A picture up for less than this is a flash, not something seen.
SHORTEST = 0.7
#: It is there just before its word is.
EARLY = 0.12


def _how(value: Any) -> str | None:
    k = staging.key(value)
    if re.search(r"togeth|act|fight|meet|scene", k):
        return "together"
    if re.search(r"compar|versus|\bvs\b|beside|next", k):
        return "side-by-side"
    if re.search(r"cause|lead|arrow|become|turn|then", k):
        return "leads-to"
    return "inside" if re.search(r"in|zoom", k) else None


def _does(value: Any) -> str | None:
    k = staging.key(value)
    return next((d for d in DOES if d and d in k), None)


def _contact_name(value: Any) -> str | None:
    said = str(value).lower().replace("-", " ").replace("_", " ")
    if re.search(r"\b(?:leg|ankle|foot|feet|upside)\b", said) and re.search(r"grab|hold|hang|dangl|lift", said):
        return "grab-by-leg"
    return next((k for k, rx in CONTACTS.items() if re.search(rf"\b(?:{rx})\b", said)), None)


How = _one_of(HOWS, "one", _how)
Touch = _one_of(["", *CONTACTS], "", _contact_name)
Kind = _one_of(KINDS, "thing")
ThingDoes = _one_of(DOES, "", _does)
Act = _one_of(["", *staging.ACTIONS], "", staging.action_name)


#: How far down the main picture a named part is.
WHERE = {"top": 0.06, "upper": 0.28, "middle": 0.5, "lower": 0.7, "bottom": 0.93}


#: How big it is beside the others in its picture.
SIZES = {"tiny": 0.3, "small": 0.65, "normal": 1.0, "big": 1.4, "giant": 1.8}
_SIZED = [
    ("tiny", r"\b(?:tiny|miniature|minuscule|microscopic)\b"),
    ("giant", r"\b(?:giant|gigantic|enormous|colossal|huge|(?:twice|two times|three times|double) (?:as|the))\b"),
    ("big", r"\b(?:big|bigger|bulkier|taller|larger|massive|hulking)\b"),
    ("small", r"\b(?:small|smaller|little)\b"),
]


def _size(value: Any) -> str | None:
    said = str(value).lower()
    return next((name for name, rx in _SIZED if re.search(rx, said)), None)


class Item(_Box):
    # Only what every item has is asked for: a dozen empty boxes for each were most of the answer, and
    # its price is what kept the better planner out of the reel.
    model_config = ConfigDict(
        extra="ignore", json_schema_extra=lambda s: s.update(required=["kind", "name", "looks", "size"])
    )
    kind: Kind = "thing"  # type: ignore[valid-type]
    name: Text = Field(description="thing, animal: its plain name, 'clay pot'. person: their name in `cast`. number, words: exactly what to read, '6,000 years'")  # fmt: skip
    looks: Text = Field(default="", description="what a painter must know if it is not an ordinary one: 'cut in half, white pips showing'. Words or figures on it are given exactly ('reads TOTAL £18.50'), true to the script, never as 'a poor rate' or 'a big total'. '' = ordinary")  # fmt: skip
    size: _one_of(list(SIZES), "normal", _size) = Field(default="normal", description="how big it really is beside the others in this picture: a grape beside a melon is tiny, a bus beside a man is giant")  # type: ignore[valid-type]  # fmt: skip
    label: Text = Field(default="", description="1-3 words under it, when its name or meaning isn't plain to see. '' = none")  # fmt: skip
    from_words: Text = Field(default="", description="only if it comes in later than its picture: the first 2-4 words of the line said then, copied exactly")  # fmt: skip
    does: ThingDoes = Field(default="", description="what a thing does by itself while we look, '' = nothing")  # type: ignore[valid-type]  # fmt: skip
    act: Act = Field(default="", description="what a person or animal is doing: eat, sleep, point... '' = nothing")  # type: ignore[valid-type]  # fmt: skip
    close: form.Yes = Field(default=False, description="true: only a person's head and shoulders, filling the picture: for what a face shows, or a helmet or mask")  # type: ignore[valid-type]  # fmt: skip
    holding: Text = Field(default="", description="the one thing in a person's hand, '' = nothing")
    feeling: form.Feeling = "neutral"  # type: ignore[valid-type]
    where: _one_of(["", *WHERE], "") = Field(default="", description="parts only: how far down the first item this part is")  # type: ignore[valid-type]  # fmt: skip
    amount: float = Field(default=0, description="bars: how much it is. Else how many of them stand there, when it is more than one: a queue of 6")  # fmt: skip


class Picture(_Box):
    from_words: Text = Field(description="the first 2-4 words of the line we see it at, copied exactly. '' = as the scene starts")  # fmt: skip
    how: How = Field(default="one", description="how its items belong together")  # type: ignore[valid-type]  # fmt: skip
    contact: Touch = Field(default="", description="together, exactly two items: what the first does to the second with its own hands or feet. '' = nothing")  # type: ignore[valid-type]  # fmt: skip
    items: list[Item] = Field(default_factory=list)


class ExplainScene(_Box):
    beat: int = Field(description="Which script beat this scene shows (0-based)")
    place: Text = Field(default="", description="only when the place itself matters: 'desert', 'kitchen'. '' = a plain bold colour, which reads best")  # fmt: skip
    time: form.Time = "day"  # type: ignore[valid-type]
    pictures: list[Picture] = Field(default_factory=list)


class Explained(_Box):
    BY_TOOL: ClassVar[bool] = True
    BRIEFLY: ClassVar[bool] = True
    direction: form.FormDirection
    cast: list[form.Member] = Field(default_factory=list, description="only the people we see, usually none")  # fmt: skip
    title: Text = Field(default="", description="2-6 words on the first frame: what the reel answers or shows")  # fmt: skip
    scenes: list[ExplainScene]


#: The room a planner is given, most first. Without the empty boxes an answer is 1,500 to 2,500 tokens.
ROOMS = (4500, 3400, 2800, 2500, 2200)
#: What an answer usually comes to (1,300 to 1,700 so far). The sheet of drawings is paid for afterwards, so
#: the strong planner is asked when this much fits beside it, not only when the most it could write does.
USUAL = 1700
#: Tokens really counted for each one expected (REEL_0068: 10,974 for 22,000 characters).
COUNTED = 1.95

SYSTEM = """You choose the pictures for a short vertical video in which a narrator tells us something. You get \
the finished script (never rewrite it) and fill in a form that says what is on screen at every phrase. A drawing \
engine draws exactly that, big and centred, and places everything itself.

For each scene:
1. Read what the narrator says and "what happens (draw it)", the writer's own shots: keep each of them, with who is \
in it and what they do, unless something shows the words better. Whenever what is talked about changes, the picture \
changes: about every one to three seconds, one to four pictures a scene. No picture stays up for more than about 8 \
spoken words: go closer, show what it did, show who it happened to.
2. For each picture ask: what would make a stranger understand this phrase with the sound off? Show the thing \
itself, not a symbol for it (no light bulbs, question marks or gears), and nothing that isn't being talked about.
3. Pick how its items belong together:
- one: a single thing, animal or person, or one big number or a few words. No items at all shows the place.
- together: two or three people, animals or things in one scene: one does `give` and the other `take`; someone \
`kneel` by a dog. When one does something to the other's body, say it in `contact`, whoever does it first in `items`: \
it is drawn as it happens, hands on them, and whoever is hit or thrown really goes down. The other one's `act` is '' \
unless they stand it: `laugh`, `crossed-arms`.
- side-by-side: two or three to compare. The difference is plain in how they look, or labelled.
- leads-to: the first causes or becomes the next, with an arrow. Two or three.
- inside: the first is the whole, the others are what is in it, seen through a lens.
- parts: the first in the middle, the others name its parts or what it does, up to four, with a line to each: \
say `where` on the first it is.
- steps: two to four in order, each with a label. Each comes in at its own words.
- bars: two to four amounts. `amount` is the number, `label` says what it is. Only amounts the script gives.
- many: the first item with `amount` 10 is ten of them; a second with `amount` 3 and a label picks out three.
4. If things in one picture are named one after another, give each its `from_words`, so it comes in when it is said.

Rules:
- Leave out every box that has nothing in it. `from_words` is copied from that scene's narration, word for word, in order.
- A thing keeps its name and its `looks` all through the reel, unless it changes; then the later one has the new look.
- People, animals and the everyday objects under READY DRAWN are drawn already, and people and animals move. \
Everything with `looks` is illustrated for this reel by a good artist who gets only those words. Ask of every phrase who \
does it, and show them doing it (`act`, `feeling`, `close`), or which thing it is about, as it is at that moment. At \
most 10 different illustrations in a reel; one that comes back has the very same name and `looks` and costs nothing.
- A small part blown up is a riddle: a split hair as big as the screen was a tree branch. Show the part on what it \
belongs to, with enough of that around it to know it by.
- `looks` when the point turns on how it looks (burnt, cut open, twice as big, empty): everything there is to \
see, whole and concrete. One thing in one state; what it does or what is done to it is a state too: 'pan with its lid \
lifted, steam pouring out'. What is written on it goes in: 'sign reading 60%'. A sign, note or screen always says something.
- Somebody acting on somebody is two people `together` with a `contact`, never a painting of a fist or a hand, and \
never only what it leaves behind: a cracked floor or a hole in a wall doesn't say who did it to whom. What \
hands do to a thing is one illustration of the thing, seen close: 'two hands wiping a black frying pan with a sheet of \
kitchen roll'. So are objects that touch: 'wooden spoon scraping the crust in a pan'.
- Somebody going into something, inside it or coming out of it (down a well, out of a tent, under a car) is that \
person alone with `looks` that say it whole: 'climbing down inside a round stone well, only head and arms above the \
rim'. Standing beside it doesn't say it.
- An animal does what is said of it (`act`: drink, eat, dig, sleep), never `idle` while the words say more.
- What happens to a body or a head is shown on the person: thrown back is `fall`, dazed is `close` with a \
`feeling`, pain is `hands-on-head`. `close` shows a face, so whoever is `close` isn't falling or lying down.
- How big somebody or something is only shows beside something of ordinary size: a giant stands `together` with an \
ordinary person, a car or a house, never alone.
- Who a person is goes in `cast`, once, their `look` starting with man, woman, boy or girl, with their build (skinny, \
muscled, giant), any mask or hood they are known for, and 'shirtless' for a bare chest. Their `looks` stays empty; what \
makes them who they are (a shield, a wand) is what they are `holding`.
- Somebody in a costume, armour or a uniform is a `person` whose `look` says it all, also when \
the script only names the suit: 'man, bulky red and gold armour, closed helmet'. Two suits are two people in `cast`. Only a \
suit that is broken, open or empty on a stand is a thing.
- A character the script names keeps that name in `cast`, exactly, as fans know them at a glance: hair, build, clothes, \
colours and their thing in hand, whatever the script says about a plain figure. Never a look-alike. No logos, no real people's faces.
- Several of one thing is `many`, not a `looks`; so is a crowd, of a person. A queue is one person with \
`amount` 6: six of them in a row. Two queues, short and long, are two such items `side-by-side`; somebody at the front \
is an item of their own beside it, `together`. Never the empty place they would be in.
- `place` is a kind of place, never a famous one by name (what comes out is an ordinary room), and only if every picture of the scene is there: pictures that go from place to place need none.
- Labels are rare and short: for what can't be told from the drawing, never what the captions say.
- A thing moves (`does`) only when that is what is being said. A person is always doing something plain.
- Numbers on screen are the ones the narrator says, written as people read them: '£2.92', '3,000 years'.
- Something that surprises us is not on screen before its words. Two things compared keep their sides and looks.
- The first picture is the subject itself, recognisable in half a second, and the reel's own place or thing is seen in \
it as itself. The last leads back to it if it can.
- Variety: don't use the same `how` for three pictures running if another fits as well.
- `title` is what a viewer would want to know, as somebody would ask it. It never gives the answer away.
- A web line, rope, lead, chain or string between two people is an item of its own, named just that, between the \
two in `together`: it is drawn from one to the other. Never paint people, wrists or ankles into its `looks`."""

EXAMPLE = """One scene filled in (from another reel; never copy it). The narrator says: "The Eiffel Tower was \
only meant to stay for 20 years. Then somebody stuck a radio aerial on top, and the army wouldn't let it go."
{"beat": 1, "place": "", "time": "day", "pictures": [
 {"from_words": "", "how": "one", "items": [{"kind": "thing", "name": "eiffel tower", "looks": "", "size": "normal", "label": "20 years"}]},
 {"from_words": "Then somebody stuck", "how": "inside", "items": [{"kind": "thing", "name": "eiffel tower", "looks": "", "size": "normal"},
  {"kind": "thing", "name": "radio aerial", "looks": "tall thin metal mast with short crossbars, on top of an iron platform", "size": "normal", "label": "aerial"}]},
 {"from_words": "and the army", "how": "together", "items": [{"kind": "person", "name": "engineer", "looks": "", "size": "normal", "act": "pull", "feeling": "worried"}, {"kind": "person", "name": "soldier", "looks": "", "size": "normal", "act": "crossed-arms", "feeling": "angry"}]}]}"""

GUIDE = """Pictures for a narrator. The viewer hears every word and reads it as captions in the lower \
third, so the pictures show what words are bad at: what it looks like, how big, what happens, what is inside, \
what turns into what."""


# ---- when ---------------------------------------------------------------------------------------


def _said(text: str) -> list[str]:
    return [w for w in (re.sub(r"[^\w£$%.]|\.$", "", w.lower()) for w in text.split()) if w]


def moment(words: str, timed: list[tuple[str, float]], after: int = 0) -> tuple[float, int] | None:
    """When these words are said, and which word of the scene that is. The nearest run of them after
    the last one found: a planner copies "a tiny switch" and leaves out half of it."""

    want = _said(words)[:5]
    heard = [(q[0] if (q := _said(w)) else "") for w, _ in timed]
    for n in range(len(want), 0, -1):
        for start in range(after, len(heard) - n + 1):
            if heard[start : start + n] == want[:n] and (n > 1 or len(want[0]) > 3 or len(want) == 1):
                return timed[start][1], start
    return None


#: In one reel, and in one answer: a long one gets careless towards the end.
MOST_DRAWN = 28
AT_A_TIME = 9
PAINTER = """You illustrate a short narrated video in a hand-drawn cartoon style. For every name you are given, \
draw one illustration that fills a phone screen and makes its description plain at a glance, to somebody who can't \
read the description.

- One <svg viewBox='0 0 W H'>, its attributes in single quotes, closed with </svg>, with only path, rect, circle, \
ellipse, line and polygon inside. No groups, transforms, gradients, styles, ids, animation, shadows or lettering.
- 12 to 40 shapes, back to front. First the thing the way everybody draws it, big, from the side or angle that \
shows most; then what the description says is special about it, larger and plainer than in real life. Curves where \
the real thing curves.
- Everything the description names is there and in the right place: what is inside is inside the outline, what is \
under it is under it, a lid sits on its pan, a flame touches the base.
- A part or a layer of something is drawn in place: enough of what it belongs to around it (the pan's rim, sides and \
handle) that nobody has to ask what it is.
- Cut open: the outside is a thick band in its own colour, the inside a paler or stronger colour with what is in it \
drawn as separate shapes.
- Many small things (grains, cells, bubbles) are ten or more shapes of their own, overlapping, in two or three shades.
- Flat hex fills in the colours the real thing has, each with a darker partner for its shaded side. Main shapes get \
stroke="ink" stroke-width="6"; small details none.
- A person has a big head with two dot eyes, brows and a mouth, hair, a neck, body, two arms with hands and two \
legs with shoes, about 420 by 800, doing what the description says with their whole body.
- Names that differ only by -2 or -3 are the same thing in another state: the same drawing, size and colours, with \
only that difference, which must be impossible to miss.
- W and H are between 300 and 800 and follow the thing's own shape. It fills the box edge to edge, with no \
background, floor or frame.
- `face`: x, y and width of its plainest big area. `words`: x, y, w, h where writing on it would go, if anywhere.
- `cm`: how long its longest side is in real life. `sits`: stand, wall or float.
No brands, logos or real people."""


# ---- from the form to scenes -----------------------------------------------------------------------


def catalogue(hair: list[str], outfits: list[str]) -> str:
    """What form.catalogue() tells a director of scenes, as far as pictures need it."""

    return (
        "A `place` is a room, building or landscape by its plain name (kitchen, supermarket, street, beach), or a name"
        " and what it is made of: 'courtroom: indoors, panelled walls, arched windows'.\n"
        f"`cast`: hair {' '.join(hair)}; outfit {' '.join(outfits)}. People in one reel look clearly different from"
        " each other: hair, skin and the colour of their clothes."
    )


def ready(scenes: list[dict[str, Any]], *also: str) -> str:
    """The hand-drawn things this script could use, so that they aren't painted again, worse."""

    said = " ".join([*also, *(f"{s.get('said') or ''} {s.get('action') or ''}" for s in scenes)]).lower()
    words = {w for w in re.findall(r"[a-z]{3,}", said)}
    words |= {w[:-1] for w in words if w.endswith("s")}
    every = {*staging.THINGS, *stock.names()}
    fits = [t for t in every if words & {p for p in t.split("-") if len(p) > 2}]
    stars = fandom.told_of(said)
    dressed = f"READY DRESSED in their own costume, use exactly these names in `cast`: {', '.join(stars)}.\n" if stars else ""  # fmt: skip
    return dressed + "READY DRAWN and close to this script (leave `looks` empty for them): " + (", ".join(sorted(fits)[:90]) or "none") + f". There are {len(every)} in all, most objects found in a home, a street, an office or a kitchen among them."  # fmt: skip


def _colours(looks: str) -> list[str]:
    said = re.findall(r"[a-z]+", looks.lower())
    return [casting.COLOURS[w] for w in said if w in casting.COLOURS][:1]


def _person(name: str, cast: dict[str, dict[str, Any]], reel_id: str) -> dict[str, Any]:
    who = cast.get(staging.key(name)) or casting.dress({"id": staging.key(name)}, name, reel_id=reel_id)
    keep = ("skin", "hair", "hair_color", "top_color", "bottom_color", "outfit", "accessory", "accent", "beard", "age", "build", "eye_color", "lashes", "shoe_color", "glove", "gloves", "cape", "badge", "tights")  # fmt: skip
    return {k: who[k] for k in keep if who.get(k) is not None}


#: Asleep or gone they lie down: REEL_0072 mourned somebody who stood there snoring.
_FLAT_OUT = {"sleep", "lie", "collapse", "faint"}
#: Whoever does this is seen whole: a face alone does not show it.
_DOWN = {"collapse", "fall", "faint", "lie", "sleep", "slip", "trip", "crawl", "push-up", "swim", "fly", "float", "backflip", "bow", "climb", "sit", "kneel", "squat", "roll", "work-out", "meditate"}  # fmt: skip


def _written(thing: str) -> tuple[str, str]:
    """ "sign reading 60%": the sign, and what is on it."""

    m = re.match(r"(.+?),? (?:reading|saying|that (?:says|reads)|with the words?):? (.+)", thing.strip())
    if m:
        return m[1], " ".join(m[2].strip(" \"'“”‘’").split()[:6])
    # "armour plates flying toward Pepper" were a pepper.
    return re.split(r" (?:flying|falling|pointing|toward|towards|onto|at) ", thing.strip())[0], ""


def _held_looks(thing: str) -> str:
    """What the library's plain sign or bag can't show: "sign with a house on it", "bin bag"."""

    what, says = _written(thing)
    if what.lower() == "leather slipper":
        return faith.SLIPPER  # ours are pink and fluffy
    if says or not (form._BAGS.search(what.lower()) or re.search(r"\bwith an? |: |, ", what) or len(what.split()) > 3):  # fmt: skip
        return ""
    return what


#: An animal pulling a face is still that animal: "mouth open panting" gave REEL_0100 a second dog.
_FACE = re.compile(
    r"\b(?:(?:mouth|jaws?|eyes?|tongue|ears?)\s+(?:wide\s+|half\s+)?(?:open|closed|shut|out|hanging out)|"
    r"(?:with\s+)?(?:an?\s+)?(?:wide[- ])?(?:open|closed|shut)[- ](?:mouth|jaws?|eyes?))\b",
    re.IGNORECASE,
)
#: What an animal is said to be doing while its picture says it only stands there.
_BEAST_AT_IT = (
    ("drink", re.compile(r"\b(?:drink(?:s|ing)?|drank|lick(?:s|ed|ing)?|lap(?:s|ped|ping))\b")),
    ("eat", re.compile(r"\b(?:eat(?:s|ing)?|ate|chew(?:s|ed|ing)?|nibbl(?:es|ed|ing))\b")),
)


_NOT_AT_IT = re.compile(r"(?:\b(?:not|never|cannot|nothing|without|nor|nobody|unable|too \w+)|n['’]t)\b(?:\s+\w+){0,3}\s*$")


def _at_it(items: list[dict[str, Any]], heard: list[tuple[str, float]]) -> None:
    """A lone animal does what the words say of it: REEL_0100's stood there while it "licked mud"."""

    if any(it["is"] == "person" for it in items) or len(beasts := [it for it in items if it["is"] == "animal"]) != 1:
        return
    said = " ".join(w for w, _ in heard).lower()
    if beasts[0]["acts"][0]["action"] == "idle" and (act := next((a for a, rx in _BEAST_AT_IT for m in rx.finditer(said) if not _NOT_AT_IT.search(said[: m.start()])), "")):
        beasts[0]["acts"][0]["action"] = act


def _an_item(
    it: dict[str, Any], at: float, cast: dict[str, dict[str, Any]], reel_id: str
) -> dict[str, Any] | None:
    name, kind = it["name"].strip(), it["kind"]
    # A planner writes "twice as wide" in the looks and forgets the box.
    size = it.get("size") or "normal"
    out: dict[str, Any] = {"at": round(at, 2), "size": size if size != "normal" else _size(it["looks"]) or "normal"}  # fmt: skip
    if it["label"] and staging.key(it["label"]) not in ("none", "n-a"):
        out["label"] = " ".join(it["label"].split()[:5])
    if it["amount"] and it["amount"] > 0:
        out["amount"] = float(it["amount"])
    if it.get("where"):
        out["spot"] = WHERE[it["where"]]
    if not name:
        return None
    if kind == "number" and "label" in out and not out.get("amount") and re.fullmatch(r"[\d.,]+", name):
        name = f"{name} {out.pop('label')}"  # "10" and, under it, "minutes" is one thing to read
    if kind in ("number", "words"):
        return {**out, "is": kind, "text": " ".join(name.split()[:9])}
    known = staging.key(name)
    broken = kind == "thing" and _BROKEN.search(it["looks"].lower())  # a wreck, not its owner
    if kind == "person" or (known in cast and not broken and not staging.creature_name(name)):
        act = it["act"] if it["act"] not in ("", "talk", "shout", "whisper") else "idle"
        flat = act in _FLAT_OUT
        acts = [{"at": 0, "action": "lie" if flat else act, "expression": "asleep" if flat and act != "lie" else it["feeling"]}]  # fmt: skip
        if out["size"] == "normal":
            out["size"] = cast.get(known, {}).get("size", "normal")
        out |= {"is": "person", "who": {**_person(name, cast, reel_id), "actions": acts, "facing": "right"}}
        if flat:
            out["who"]["perch"] = {"ground": True}
        if it.get("close") and act not in _DOWN:
            out["close"] = True  # what they do is lost on a face (REEL_0072: an empty circle for 5 s)
        if it["holding"] and staging.key(it["holding"]) not in ("none", "nothing"):
            thing, says = _written(it["holding"])
            out["holds"] = {"is": "thing", "at": 0, "thing": staging.key(thing), "name": staging.key(thing)}  # fmt: skip
            if says:
                out["holds"]["says"] = says
        return out
    species = staging.creature_name(name)
    if species and (kind == "animal" or not staging.thing_name(name)) and not propmaker.changed(_FACE.sub(" ", it["looks"])):  # fmt: skip
        act = staging.action_name(it["act"], animal=True) if it["act"] else None
        return {**out, "is": "animal", "species": species, "acts": [{"at": 0, "action": act or "idle"}], "colors": _colours(it["looks"])}  # fmt: skip
    out |= {"is": "thing", "thing": it.get("key") or known, "name": known, "colors": it.get("tint") or _colours(it["looks"])}
    if it.get("says"):
        out["says"] = it["says"]
    # What burns, leaks or steams in a painted picture is painted there already.
    if it["does"] and not (it["looks"].strip() and it["does"] in PAINTED):
        out["does"] = [{"at": round(at + (0.05 if it["does"] == "appear" else 0.55), 2), "do": it["does"]}]  # fmt: skip
    return out


def _alike(a: str, b: str, much: float, *, part: bool = False) -> bool:
    """The same look in other words. ``part``: the first is only a piece of the second."""

    x, y = ({w for w in re.findall(r"[a-z]+", q.lower()) if len(w) > 2} for q in (a, b))
    return a == b or bool(x and y) and len(x & y) / len(x if part else x | y) >= much


_COLOUR = re.compile(r"\b(?:" + "|".join(casting.COLOURS) + r")\b")
_WORN = re.compile(r"\b(?:suit|armou?r|costume)$")
_WRECK = re.compile(r"\b(?:broken?|smash\w*|crush\w*|shatter\w*|split|torn|ripp\w*|wreck\w*|pieces|bits|scraps|half|halves|burn\w*|melt\w*)\b")
_BROKEN = re.compile(r"\b(?:broken?|breaking|dent\w*|crack\w*|torn|tear\w*|wreck\w*|damaged|smash\w*|crushed|pieces|bits|scraps|missing|open|empty|cut|half|burn\w*|melt\w*|hang\w*|display|frame|layers?|inside|flying|falling|ripp\w*|chunks?|holes?)\b")


def _worn(document: dict[str, Any]) -> None:
    """A suit of armour standing there is drawn as somebody in it, who has a body and can move: painted,
    REEL_0066's were four boxes and a ball. A broken one is still painted, as that state."""

    cast = document.setdefault("cast", [])
    masked = [m["name"] for m in cast if re.search(r"helmet|mask", m["look"].lower())]
    for sc in document.get("scenes") or []:
        for p in sc.get("pictures") or []:
            for it in p.get("items") or []:
                name, looks = it["name"].strip().lower(), it["looks"].lower()
                if it["kind"] == "thing" and re.search(r"\b(?:helmet|mask|face ?plate|cowl)$", name) and not _WRECK.search(f"{name} {looks}"):  # fmt: skip
                    # The helmet somebody in this reel wears is theirs, seen close.
                    whose = [m for m in masked if m.lower() in f"{name} {looks}"] or (masked if len(masked) == 1 else [])  # fmt: skip
                    if not whose and masked and (two := set(_COLOUR.findall(looks))):
                        whose = [m["name"] for m in cast if m["name"] in masked and two <= set(_COLOUR.findall(m["look"].lower()))]  # fmt: skip
                    if whose:
                        it.update(kind="person", name=whose[0], looks="", close=True)
                        continue
                if it["kind"] != "thing" or not _WORN.search(name) or _BROKEN.search(f"{name} {looks}"):
                    continue
                if not (re.search(r"armou?r|metal|plates|mech", f"{name} {looks}") and _colours(looks)):
                    continue  # a dinner suit on a hanger, a wetsuit
                it["kind"] = "person"
                known = {staging.key(m["name"]) for m in cast}
                if staging.key(it["name"]) not in known:
                    blank = {k: "" for k in form.Member.model_fields}
                    cast.append({**blank, "name": it["name"], "look": f"man, {it['looks']}, armour, closed helmet"})
                it["looks"] = ""


def _same_things(document: dict[str, Any]) -> None:
    """ "tin", once the biscuit tin has been described, is that tin: from the library it was tuna."""

    items = [it for sc in document.get("scenes") or [] for p in sc.get("pictures") or [] for it in p.get("items") or []]  # fmt: skip
    told: dict[str, dict[str, Any]] = {}
    for it in items:
        # Only what came before: a pan isn't empty until the story empties it.
        same = told.get(it["name"].strip().lower())
        if it["kind"] == "thing" and not it["looks"].strip() and same:
            it.update(name=same["name"], looks=same["looks"])
        if it["kind"] == "person" and (same := told.get(it["holding"].strip().lower())):
            it["holding"] = same["name"]
        head = re.split(r" (?:with|of|full|on|in|from) ", it["name"].strip().lower())[0].split()
        if it["kind"] == "thing" and it["looks"].strip() and head and not _WRECK.search(f"{it['name']} {it['looks']}".lower()):  # fmt: skip
            told.setdefault(head[-1], it)


_SALON = re.compile(r"\b(?:salon|barber(?:'?s)?|hairdress\w*(?:'s)?|haircut|cutting|styling) (?:cape|cloak)\b", re.IGNORECASE)

#: Costumes.tsx draws a robe with this belt without the stars.
PLAIN_BELT = "#7a5a3a"


def _bodies(who: dict[str, Any], look: str) -> None:
    """What the wardrobe can't tell from a list of clothes: a bare chest, a build, a closed helmet."""

    look = look.lower()
    if who.get("outfit") == "robe" and not re.search(r"wizard|witch|magic|star|sorcer|dressing|bath", look):
        # Ours was drawn for a wizard: gold stars and trainers on a man in a desert.
        who |= {"accent": PLAIN_BELT, "bottom_color": who.get("top_color"), "shoe_color": "#6b4a2e"}
    legs = re.search(r"(\w+) (?:\w+ )?(?:shorts|trousers|pants|trunks)\b", look)
    top = re.search(r"\b(?:shirt|t-?shirt|tee|top|vest|jacket|hoodie|jumper|sweater|coat|armou?r|suit)\b", look)
    if re.search(r"shirtless|bare[- ]chest|topless", look) or (legs and not top and re.search(r"giant|muscl|hulking|monster|ogre", look)):  # fmt: skip
        told = next((casting.COLOURS[w] for w in reversed(look[: legs.end()].split()) if w in casting.COLOURS), None) if legs else None  # fmt: skip
        who |= {"outfit": "shorts", "top_color": who["skin"], "bottom_color": told or who.get("bottom_color"), "shoe_color": who["skin"]}
    # All armour is bulky: only a big suit of it is built like a bull.
    plated = who.get("outfit") == "armour"
    if re.search(r"muscl|hulking|beefy|massive", look) or (_size(look) in ("big", "giant") if plated else "bulky" in look):  # fmt: skip
        who["build"] = "mighty"
    # A cape or a cowl over a "grey suit" is a hero's, not an office worker's.
    if re.search(r"\bcowl\b|\bemblem\b", look) or ("cape" in look and "suit" in look):
        who["outfit"] = "superhero"
        who["cape"] = bool(re.search(r"\b(?:cape|cloak)", look))
        if hero := re.search(r"(\w+) (?:body ?)?suit\b", look):
            who["top_color"] = casting.COLOURS.get(hero[1]) or who["top_color"]
        who["bottom_color"] = who["top_color"]
    if re.search(r"\bcowl\b|mask (?:with|and) pointed ears", look):
        who["hair"] = "bald"  # under the hood, or it sticks out round it
        hood = re.search(r"(\w+) (?:pointed |bat |leather )?(?:cowl|mask)\b", look)
        who |= {"accessory": "cowl", "accent": casting.COLOURS.get(hood[1] if hood else "") or who.get("accent") or who["top_color"]}
        who["glove"] = who["accent"]
    if who.get("outfit") == "armour" and re.search(r"closed|mask down|face ?plate down|glowing eye|full helmet|visor", look):  # fmt: skip
        who |= {"accessory": "closed-helmet", "hair": "bald", "beard": None}
        who["glove"] = who.get("accent") or who["top_color"]


_HEADWEAR = re.compile(r",?\s*(?:(?:an?|with|and|white|plain|loose|simple|wrapped) )*(?:head ?(?:cloth|scarf|wrap|dress)|turban|keffiyeh|ghutra)\b", re.IGNORECASE)


def _as_acted(member: dict[str, Any], reel_id: str) -> str:
    """Somebody for the painter, as our own actor plays them in the pictures round it. Told only "man, head
    cloth", it painted a bearded man of fifty between two pictures of a boy (REEL_0101)."""

    look = str(member.get("look") or "")
    who = _bodily(member, reel_id)
    _bodies(who, look)
    bare = _HEADWEAR.sub("", look) if who.get("hair") not in ("hijab", "cap", "beanie") else look
    traits = [
        f"skin exactly {who['skin']}" if who.get("skin") else "",
        f"{who.get('hair') or 'short'} hair {who.get('hair_color') or ''}".strip(),
        "short beard" if who.get("beard") else "no beard" if casting.a_man(look) else "",
        "nothing on the head" if bare != look else "",
        f"{who.get('outfit') or 'clothes'} in {who['top_color']}" if who.get("top_color") else "",
    ]
    return ", ".join(q for q in (bare.strip(" ,"), "" if re.search(r"\bold\b|elder|grey|gray|aged|boy|girl|kid|child", look) else "young", "big round head, dot eyes", *traits) if q)


def _bodily(member: dict[str, Any], reel_id: str) -> dict[str, Any]:
    """The actor who plays them. What nobody said is picked by the reel's own id, so it must be given."""

    person = {k: v for k, v in member.items() if v and k not in ("name", "back", "animal", "thing")}
    for field in ("hair_color", "top_color"):  # "dark red" isn't a colour the renderer knows
        if colour.lum(person.get(field) or "") is None:
            person[field] = next(iter(_colours(member.get(field) or "")), "")
    person = {k: v for k, v in person.items() if v}
    if "hospital gown" in str(member.get("look") or "").lower():
        person["outfit"] = "pyjamas"  # not a ball gown
    return casting.dress({**person, "id": staging.key(member["name"])}, reel_id=reel_id)


#: "thin dog licking wet mud on the ground": what it does, and what to, are not what it looks like.
_BEAST_DOING = re.compile(
    r",?\s*\b(licking|lapping|drinking|eating|chewing|sniffing|lying|sitting|standing|sleeping|resting|walking|running|looking|waiting)\b"
    r"(?:\s+(?:up|at|from|on|out of|in|by|beside|of)\b)?\s*(.*)$",
    re.IGNORECASE,
)


#: "lying dead on the ground" is a state, not something it is doing: only a painting shows it.
_BEAST_STATE = re.compile(r"\b(?:dead|dying|lifeless|injured|hurt|wounded|bleeding|bandaged|trapped|stuck|tied|chained|caged)\b", re.IGNORECASE)
_BEAST_ACTS = {
    "licking": "drink", "lapping": "drink", "drinking": "drink", "eating": "eat", "chewing": "eat",
    "sleeping": "sleep", "resting": "lie", "lying": "lie", "sitting": "sit", "walking": "walk", "running": "run",
}  # fmt: skip


def _one_beast(p: dict[str, Any]) -> None:
    """An animal we draw ourselves stays that animal, and what it licks lies there as a thing of its own."""

    for it in list(p["items"]):
        if it["kind"] != "animal" or not staging.creature_name(it["name"]) or not (m := _BEAST_DOING.search(it["looks"])):
            continue
        if _BEAST_STATE.search(m[0]):
            continue
        it["looks"] = it["looks"][: m.start()].strip(" ,")
        if it["act"] in ("", "idle"):
            it["act"] = _BEAST_ACTS.get(m[1].lower(), it["act"])
        what = re.sub(r"\s+(?:on|from|off|in) the (?:ground|floor|sand|road)$|^(?:an?|the|some) ", "", m[2].strip(" .,"))
        here = " ".join(f"{q['name']} {q['looks']} {q['holding']}" for q in p["items"] if q is not it).lower()
        fed = m[1].lower() in ("licking", "lapping", "drinking", "eating", "chewing") and len(p["items"]) < MOST_ITEMS
        if fed and re.search(r"mud|puddle|bone|grass|bowl", what.lower()) and what.split()[-1].lower() not in here:
            p["items"].append(Item(kind="thing", name=what, looks=f"low flat patch of {what}" if "mud" in what.lower() else "", size="small").model_dump())
            p["how"] = "together"


def settle_looks(document: dict[str, Any], *, reel_id: str = "") -> dict[str, Any]:
    """The same thing in another state is another drawing: the pan full, then dry, then burnt.

    Each state gets a name of its own (`key`), so that none is drawn as the one before it."""

    if not all("key" in it for sc in document.get("scenes") or [] for p in sc.get("pictures") or [] for it in p.get("items") or []):  # fmt: skip
        for p in [p for sc in document.get("scenes") or [] for p in sc.get("pictures") or []]:
            _one_beast(p)
        _same_things(document)
        _worn(document)
    states: dict[str, list[str]] = {}
    latest: dict[str, str] = {}
    people = {staging.key(m["name"]): str(m.get("look") or "") for m in document.get("cast") or []}
    acted = {staging.key(m["name"]): m for m in document.get("cast") or []}
    items = [it for sc in document.get("scenes") or [] for p in sc.get("pictures") or [] for it in p.get("items") or []]  # fmt: skip
    if all("key" in it for it in items):
        return document
    for sc in document.get("scenes") or []:
        for p in sc.get("pictures") or []:
            for it in p.get("items") or []:
                if it["kind"] == "thing" and not it["looks"].strip() and form._BAGS.search(it["name"].lower()):  # fmt: skip
                    it["looks"] = it["name"]  # else a bin bag is a pink shopping bag
                if it["kind"] == "thing" and it["looks"].strip() and staging.key(it["name"]) in staging.THINGS and not propmaker.changed(it["looks"]):  # fmt: skip
                    # "stopwatch, round and silver" is the one already drawn by hand,
                    # in the colour asked for: a red apple and a green one are two apples.
                    # What is written on it is part of it: REEL_0087 held up an empty sign for 7 s.
                    it["tint"], it["says"] = _colours(it["looks"]), _written(it["looks"])[1]
                    it["looks"] = ""
                if it["kind"] == "animal" and staging.creature_name(it["name"]) and not propmaker.changed(_FACE.sub(" ", it["looks"])):  # fmt: skip
                    it["looks"] = re.sub(r"(?:\s*,\s*)+", ", ", _FACE.sub(" ", it["looks"])).strip(" ,")
                looks = it["looks"].strip()
                if it["kind"] == "person" and _alike(looks, people.get(staging.key(it["name"]), ""), 0.4, part=True):  # fmt: skip
                    looks = it["looks"] = ""  # who they are again, which the cast says
                if it["kind"] == "person" and looks:
                    # Only the painter can show "a lid being lowered onto the pan".
                    who = people.get(staging.key(it["name"]), "")
                    if who and not fandom.costume(it["name"], who, heroes=True):
                        who = _as_acted(acted[staging.key(it["name"])], reel_id)
                    held = it["holding"] if staging.key(it["holding"]) not in ("", "none", "nothing") else ""  # fmt: skip
                    looks = ", ".join(q for q in (f"a whole cartoon person: {who or it['name']}", looks, held and f"holding {held}") if q)  # fmt: skip
                    it.update(kind="thing", name=f"{it['name']} at work", looks=looks, does="")
                base = staging.key(it["name"])[:36].strip("-")
                it["key"] = base
                if it["kind"] not in ("thing", "animal"):
                    # In the hand it is as we last saw it, not as it was at the start.
                    it["holding"] = latest.get(staging.key(it["holding"])[:36].strip("-"), it["holding"])
                    continue
                known = states.setdefault(base, [])
                n = next((i for i, k in enumerate(known) if looks == k or (looks and k and _alike(looks, k, 0.7))), None)
                if n is None:
                    known.append(looks)
                    n = len(known) - 1
                it["looks"] = known[n]
                if n:
                    it["key"] = f"{base}-{n + 1}"
                if len(known) > 1:
                    latest[base] = it["key"]
    return document


#: Somebody described as our actor plays them, and what they are doing, takes some room.
LOOKS_CHARS = 480


def _ours_already(it: dict[str, Any]) -> bool:
    """An animal the engine draws and moves by itself, so a painting of it would never be used."""

    return bool(staging.creature_name(it["name"])) and not propmaker.changed(_FACE.sub(" ", it["looks"]))


def special(document: dict[str, Any]) -> dict[str, str]:
    """What has to be painted for this reel, by name: propmaker.described()."""

    items = [it for sc in document.get("scenes") or [] for p in sc.get("pictures") or [] for it in p.get("items") or []]  # fmt: skip
    held = {staging.key(_written(it["holding"])[0]): _held_looks(it["holding"])[:LOOKS_CHARS] for it in items if it["kind"] == "person" and it["holding"]}  # fmt: skip
    return {k: v for k, v in held.items() if v} | {
        it["key"]: it["looks"][:LOOKS_CHARS]
        for it in items
        if it["looks"].strip() and (it["kind"] == "thing" or it["kind"] == "animal" and not _ours_already(it))
    }


def _tones(palette: list[str]) -> list[str]:
    """Plain backgrounds that change with the picture and are clearly one reel's."""

    known = [c for c in palette if colour.lum(c) is not None]
    base = known[:6] or colour.theme_palette("newsprint")
    out: list[str] = []
    for c in [base[0], *base[3:5], *base[1:2]]:
        if c not in out:
            out.append(c)
    return out


def to_document(
    filled: dict[str, Any], scenes: list[dict[str, Any]], *, reel_id: str = "", about: str = ""
) -> dict[str, Any]:
    """The scene document the renderer draws (schema.ts, ExplainLayer).

    ``about``: what was asked for, which may name in full whom the script calls by a first name."""

    settle_looks(filled, reel_id=reel_id)
    cast: dict[str, dict[str, Any]] = {}
    holds: dict[str, str] = {}
    told = " ".join([about, *(m["name"] for m in filled.get("cast") or []), *(str(s.get("said") or "") for s in scenes)])
    heroes = bool(fandom.told_of(told))
    members = list(filled.get("cast") or [])
    listed = {staging.key(m["name"]) for m in members}
    for it in [q for sc in filled.get("scenes") or [] for p in sc["pictures"] for q in p["items"]]:
        # Giant-Man, in one picture of REEL_0097 and not in its cast, was a man in a white top.
        if it["kind"] == "person" and staging.key(it["name"]) not in listed and fandom.costume(it["name"], it["looks"], heroes=heroes, told=told):  # fmt: skip
            listed.add(staging.key(it["name"]))
            members.append({"name": it["name"], "look": it["looks"], "hair_color": "", "top_color": ""})
    for m in members:
        # The sheet round a customer's neck was a superhero's red cape (REEL_0086).
        m = m | {"look": _SALON.sub("apron", m.get("look") or "")}
        cast[staging.key(m["name"])] = _bodily(m, reel_id)
        if casting.a_man(m["look"]) or casting.a_woman(m["look"]):
            cast[staging.key(m["name"])]["lashes"] = casting.a_woman(m["look"])
        hat = cast[staging.key(m["name"])].get("accessory") in ("chef-hat", "sun-hat", "hard-hat")
        if hat and casting.a_woman(m["look"]) and not re.search(r"\b(?:hat|cap|helmet|toque)\b", m["look"].lower()):  # fmt: skip
            # The hat of the job hid the hair, and a woman who bakes was taken for a man.
            cast[staging.key(m["name"])].pop("accessory")
        # The wardrobe's one hero costume put Superman's cape and badge on Wolverine.
        if staging.key(m.get("outfit") or "") == "superhero" and m.get("look") and not re.search(r"\b(cape|cloak)", m["look"].lower()):  # fmt: skip
            cast[staging.key(m["name"])]["cape"] = False
        _bodies(cast[staging.key(m["name"])], m["look"])
        two = re.search(r"(\w+) and (\w+) (?:suit|costume|outfit|armou?r)", (m.get("look") or "").lower())  # fmt: skip
        if two and two[2] in casting.COLOURS:
            cast[staging.key(m["name"])]["accent"] = casting.COLOURS[two[2]]
            if not m.get("top_color") and two[1] in casting.COLOURS:
                cast[staging.key(m["name"])]["top_color"] = casting.COLOURS[two[1]]
        if size := _size(m["look"]):
            cast[staging.key(m["name"])]["size"] = size
        if known := fandom.costume(m["name"], m["look"], heroes=heroes, told=told):
            holds.update({staging.key(m["name"]): known.pop("holds")} if "holds" in known else {})
            cast[staging.key(m["name"])] |= known
    palette = list((filled.get("direction") or {}).get("palette") or [])
    tones = _tones(palette)
    by_beat = {}
    for sc in filled.get("scenes") or []:
        by_beat.setdefault(int(sc["beat"]), sc)
    met: set[str] = set()
    pair: list[dict[str, Any]] = []
    out, turn = [], 0
    for i, spec in enumerate(scenes):
        seconds = float(spec["seconds"])
        sc = by_beat.get(i) or {"place": "", "time": "day", "pictures": []}
        timed = [(str(w), float(t)) for w, t in spec.get("timed") or []]
        real = sc["place"] and staging.key(sc["place"]) not in ("plain", "none") and not _FAMOUS.search(sc["place"].partition(":")[2])  # fmt: skip
        place, made = places.where(sc["place"]) if real else (None, None)
        place = place or (places.NAME if made else None)
        pictures: list[dict[str, Any]] = []
        last = 0
        asked = sc["pictures"][:6]
        for n, p in enumerate(asked):
            if len(whom := [q for q in p["items"] if q["kind"] in ("person", "animal")]) == 2:
                pair = whom
            elif again := _left_behind(p, pair, _heard(asked, n, timed)):
                p = again
            elif {q["name"] for q in whom} - {q["name"] for q in pair}:
                pair = []  # somebody else is in it now: "him" is no longer one of those two
            p = _no_ornaments(p)
            found = moment(p["from_words"], timed, last) if p["from_words"] else None
            at = max(0.0, found[0] - EARLY) if found else None
            if not n:
                at = 0.0
            elif at is None:
                # Not said that way: evenly over what is left.
                before = pictures[-1]["at"] if pictures else 0.0
                at = before + (seconds - before) / (len(sc["pictures"]) - n + 1)
            if found:
                last = found[1]
            before = pictures[-1]["at"] if pictures else -9.0
            at = max(at, before + SHORTEST)
            if n and at > seconds - SHORTEST:
                continue
            items = []
            step = last
            for it in p["items"][:MOST_ITEMS]:
                if staging.key(it["name"]) == "question-mark" and len(p["items"]) > 1:
                    continue  # a sign for wondering, beside what we wonder about
                own = moment(it["from_words"], timed, step) if it["from_words"] else None
                if own:
                    step = own[1]
                when = max(at, own[0] - EARLY) if own else at
                theirs = holds.get(staging.key(it["name"])) if it["kind"] == "person" and not it["holding"] else ""
                if theirs and not any(theirs.split("-")[-1] in q["name"].lower() for q in p["items"]):
                    it = {**it, "holding": theirs}
                item = _an_item(it, when, cast, reel_id)
                if item and it["kind"] == "person" and it["name"] not in met:
                    # Somebody the narrator names has their name up the first time we see them.
                    met.add(it["name"])
                    if it["name"][:1].isupper() and re.search(rf"\b{re.escape(it['name'])}\b", str(spec.get("said") or ""), re.IGNORECASE):  # fmt: skip
                        item.setdefault("label", it["name"])
                if item:
                    _in_a_row(item, it["name"], p["how"])
                    items.append(item)
            _sizes(items)
            _at_it(items, _heard(asked, n, timed))
            touch = _touch(p, items, _heard(asked, n, timed), str(spec.get("said") or ""), at)
            if touch:
                items = [q for q in items if not _GROUND.search(str(q.get("name") or "").replace("-", " "))]
                p = {**p, "how": "together"}
            items, line = _tied(items, p["items"], at) if p["how"] == "together" else (items, None)
            if line or len(items) != 2:
                touch = None
            if p["how"] == "many" and items and items[0]["is"] == "person" and not fandom.costume(p["items"][0]["name"], heroes=True):  # fmt: skip
                items[0]["others"] = _others(items[0]["who"], p["items"][0]["name"])
            if p["how"] == "together" and len(items) > 1:
                _facing(items)
            coming = min((it["at"] for it in items[1:]), default=at)
            # Its words may only be said once the next picture is up; that one still comes in on time.
            nexts = [m[0] - EARLY for q in sc["pictures"][n + 1 : 6] if q["from_words"] and (m := moment(q["from_words"], timed, last))]
            room = min(nexts, default=seconds) - coming >= SHORTEST
            if p["how"] in ("together", "side-by-side") and items and not line and items[0]["at"] < at + 0.5 and coming - at >= ALONE and room:  # fmt: skip
                # Until the other one is there it is a picture of one, not somebody reaching at nothing
                # or half a screen with nothing on it (REEL_0086, five seconds).
                pictures.append({"at": round(at, 2), "how": "one", "items": [copy.deepcopy(items[0]) | {"at": round(at, 2)}]} | ({"host": p["host"]} if p.get("host") else {}))  # fmt: skip
                at = coming
                items = [it | {"at": max(it["at"], at)} for it in items]
            picture = {"at": round(at, 2), "how": p["how"], "items": items} | ({"host": p["host"]} if p.get("host") else {})  # fmt: skip
            pictures.append(picture | ({"line": line} if line else {}) | ({"contact": touch} if touch else {}))
        pictures = _go_closer(_sound_pictures(pictures, seconds, bool(place), spec), seconds, timed)
        for was, p in zip([None, *pictures], pictures, strict=False):
            if place:
                continue
            if was and _same_thing(was, p):
                p["tone"], p["same"] = was["tone"], True  # it changes before our eyes
                continue
            p["tone"] = tones[turn % len(tones)]
            turn += 1
        layer: dict[str, Any] = {"kind": "explain", "pictures": pictures}
        if palette[4:5] and colour.lum(palette[4]) is not None:
            layer["accent"] = palette[4]
        if not out:
            layer["opening"] = True
            if filled.get("title"):
                layer["title"] = " ".join(filled["title"].split()[:12]).upper()
        bg: dict[str, Any] = {"kind": "solid", "colors": [tones[(turn - 1) % len(tones)]]}
        if place:
            bg = {"kind": "world", "world": place, "time": sc["time"]}
            if made:
                made.pop("undrawn", None)
                bg["made"] = places.police(made)
        for q in (q for p in layer["pictures"] for it in p["items"] for q in (it, it.get("holds"))):
            if q and q.get("is") == "thing" and q["thing"] in holds.values():
                q["theirs"] = True  # the hero's own, for `furnish`
        out.append({"beat": i, "background": bg, "layers": [layer]})
    return {"direction": dict(filled.get("direction") or {}), "scenes": out, "explain": True}


#: "Stark Tower" in what a room is made of: we would draw anybody's living room (REEL_0093).
_FAMOUS = re.compile(r"\b[A-Z][a-z]+ [A-Z][a-z]+")
_GROUND = re.compile(r"\b(?:floor|ground|wall|crater|pavement|tiles|concrete)\b")
_ORNAMENT = re.compile(r"^(?:cartoon |little |dizzy |spinning )*(?:stars?|sparkles?|birds?|swirls?)$")
#: What may follow "him" when he is who it is done to: "grabs him by", not "throws him a party".
_THEN = r"(?=\s*(?:$|[.,;:!?…-]|(?:by|up|down|left|right|and|into|onto|to|off|out|so|then|across|through|over|around|against|like|on|in|again|back|away|from|until|straight|hard|as|with)\b))"


def _heard(pictures: list[dict[str, Any]], n: int, timed: list[tuple[str, float]]) -> list[tuple[str, float]]:  # fmt: skip
    """The words said while a picture is up."""

    marks = [moment(q["from_words"], timed)[1] if q["from_words"] and moment(q["from_words"], timed) else None for q in pictures]  # type: ignore[index]  # fmt: skip
    start = marks[n] if n and marks[n] is not None else 0 if not n else None
    if start is None:
        return []
    end = next((m for m in marks[n + 1 :] if m is not None and m > start), len(timed))
    return timed[start:end]


def _done_to(words: list[tuple[str, float]], names: list[str]) -> tuple[str, float, str] | None:
    """What somebody is said to do to somebody, when, and to whom: "then slams him left and right"."""

    said = " ".join(w for w, _ in words).lower()
    whom = "|".join(["him", "her", "them", *(re.escape(n.lower()) for n in names if n)])
    first = None
    for kind, rx in CONTACTS.items():
        if (m := re.search(rf"\b(?:{rx})\s+(?:up\s+)?({whom})\b{_THEN}", said)) and (first is None or m.start() < first[1].start()):  # fmt: skip
            first = (kind, m)
    if not first:
        return None
    kind, m = first
    if re.search(r"\b(?:never|not|almost|nearly|\w+n['’]t)(?:\s+\w+)?\s*$", said[: m.start()]):
        return None
    if kind == "grab" and re.match(r"\s*by (?:the|his|her|their|one) (?:leg|ankle|foot|feet)", said[m.end() :]):
        kind = "grab-by-leg"
    return kind, words[min(said[: m.start()].count(" "), len(words) - 1)][1], m[1]


#: Whoever does this while they are hit is not going down.
_STANDS_IT = {"laugh", "crossed-arms", "hands-on-hips", "shrug", "yawn", "flex", "eat", "drink", "read", "scroll", "check-watch"}  # fmt: skip
#: What a planner that forgot `contact` says instead: one does this while the other falls or hangs there.
_BY_ACT = {"punch": "hit", "kick": "kick", "push": "push", "lift": "lift", "carry": "carry", "throw": "throw", "catch": "catch", "pull": "drag"}  # fmt: skip


def _touch(p: dict[str, Any], items: list[dict[str, Any]], heard: list[tuple[str, float]], scene: str, at: float) -> dict[str, Any] | None:  # fmt: skip
    """Who in a picture of two does what to whom. "Hulk slams him" was somebody lifting nothing
    beside somebody falling over (REEL_0093)."""

    if p["how"] not in ("one", "together") or len(items) != len(p["items"]):
        return None
    two = [(q, it) for q, it in zip(p["items"], items, strict=True) if not _GROUND.search(q["name"].lower())]
    if len(two) != 2 or any(it["is"] in ("number", "words") or it.get("row") for _, it in two):
        return None
    alive = [it["is"] in ("person", "animal") for _, it in two]
    names = [q["name"] for q, _ in two]
    told = _done_to(heard, names) if all(alive) else None
    kind, who = p.get("contact") or "", 0
    if told and (not kind or CONTACTS_SAID.get(kind, kind) == CONTACTS_SAID.get(told[0], told[0])):
        if not kind:
            named = next((i for i, n in enumerate(names) if n.lower() == told[2]), None)
            if named is None:
                # "him" is not whoever was named last: that is who does it.
                before = scene.lower()
                cut = before.find(" ".join(w for w, _ in heard).lower()[:40])
                verb = re.search(rf"\b(?:{CONTACTS[told[0]]})\b", before[max(cut, 0) :])
                before = before[: max(cut, 0) + (verb.start() if verb else 0)]
                last = [before.rfind(n.lower()) for n in names]
                named = 1 - last.index(max(last)) if max(last) >= 0 else 1
            who = 1 - named
        kind = kind or told[0]
    acts = [(it.get("who") or {}).get("actions", [{}])[0].get("action", "") for _, it in two]
    if not kind and all(alive):
        who = next((i for i in (0, 1) if acts[i] in _BY_ACT and acts[1 - i] in ("fall", "float", "fly", "lie", "trip")), 0)  # fmt: skip
        kind = _BY_ACT.get(acts[who], "") if acts[1 - who] in ("fall", "float", "fly", "lie", "trip") else ""
    if not kind or two[who][1]["is"] != "person" or two[1 - who][1].get("close"):
        return None
    for _, it in two:
        (it.get("who") or {}).pop("perch", None)
    start = max(at, *(it["at"] for _, it in two)) + 0.2
    out = {"at": round(max(start, told[1] - EARLY) if told else start, 2), "from": who, "to": 1 - who, "what": kind}
    return out | ({"stays": True} if kind in ("hit", "kick", "push") and acts[1 - who] in _STANDS_IT else {})


#: Words for one and the same thing: "grabs him by the leg" may be planned as either.
CONTACTS_SAID = {"grab-by-leg": "grab", "carry": "lift", "slam": "throw"}


def _left_behind(p: dict[str, Any], pair: list[dict[str, Any]], heard: list[tuple[str, float]]) -> dict[str, Any] | None:  # fmt: skip
    """The dent in the floor, while we hear somebody being slammed into it: the two of them instead."""

    if len(pair) != 2 or not p["items"] or not all(it["kind"] == "thing" and (_GROUND.search(it["name"].lower()) or _BROKEN.search(f"{it['name']} {it['looks']}".lower())) for it in p["items"]):  # fmt: skip
        return None
    if not _done_to(heard, [q["name"] for q in pair]):
        return None
    return {**p, "how": "together", "items": [{**q, "from_words": "", "act": ""} for q in pair]}


def _no_ornaments(p: dict[str, Any]) -> dict[str, Any]:
    """Stars round somebody's head came out as big as they were, over their face (REEL_0093)."""

    if not any(it["kind"] == "person" for it in p["items"]):
        return p
    kept = [it for it in p["items"] if it["kind"] != "thing" or it["looks"].strip() or not _ORNAMENT.match(it["name"].strip().lower())]  # fmt: skip
    return {**p, "items": kept}


_LINE = re.compile(r"\b(?:web(?:bing)?(?: line| strand)?|rope|lead|leash|chain|string|cord|cable|tether|thread|ribbon)s?$")


def _tied(items: list[dict[str, Any]], asked: list[dict[str, Any]], at: float) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:  # fmt: skip
    """The web line or rope between two people goes from one to the other. Painted as a thing beside
    them, REEL_0072's was a third person holding a string."""

    lines = [it for it in items if it["is"] == "thing" and _LINE.search(it["name"].replace("-", " "))]
    people = [n for n, it in enumerate(q for q in items if q not in lines) if it["is"] in ("person", "animal")]
    if not lines or not people:
        return items, None
    rest = [q for q in items if q not in lines]
    if len(people) < 2:
        return rest, None
    looks = " ".join(f"{q['name']} {q['looks']}" for q in asked if _LINE.search(q["name"].strip().lower())).lower()
    held = [q for q in rest if q["is"] in ("person", "animal")][1]
    # Somebody falling is caught, not handed the end of it.
    caught = held["is"] == "person" and held["who"]["actions"][0]["action"] in ("fall", "float", "fly", "lie")
    on = "feet" if re.search(r"ankle|leg|foot|feet", looks) else "waist" if caught or re.search(r"waist|neck|round|around|tied", looks) else "hand"  # fmt: skip
    what = "web" if "web" in looks else "chain" if "chain" in looks else "rope"
    line = {"at": round(max(at, lines[0]["at"]), 2), "from": people[0], "to": people[1], "on": on, "what": what}
    return rest, line | ({"color": c[0]} if what != "web" and (c := _colours(looks)) else {})


def _facing(items: list[dict[str, Any]]) -> None:
    """Whoever is in one scene looks at the others."""

    for n, it in enumerate(items):
        it.pop("close", None)
        way = "left" if n and n >= len(items) / 2 else "right"
        if it["is"] == "person":
            it["who"]["facing"] = way


#: A picture up for longer than this has been seen. REEL_0071 ended on one for seven seconds.
LONGEST = 5.0

#: Somebody alone in a picture of two for this long gets a picture of their own first.
ALONE = 1.2


def _go_closer(pictures: list[dict[str, Any]], seconds: float, timed: list[tuple[str, float]]) -> list[dict[str, Any]]:  # fmt: skip
    """Halfway through a picture that stays too long we see the face of whoever is in it, or the thing from nearer by."""

    out = []
    for p, end in zip(pictures, [*(q["at"] for q in pictures[1:]), seconds], strict=True):
        out.append(p)
        whole = [it for it in p["items"] if it["is"] == "person" and not it.get("close") and not it["who"].get("perch")
                 and it["who"]["actions"][0]["action"] not in _DOWN]  # fmt: skip
        if end - p["at"] <= LONGEST or p["how"] not in ("one", "together") or not whole:
            if end - p["at"] > LONGEST and (near := _nearer(p, end, timed)):
                out.append(near)
            continue
        middle = (p["at"] + end) / 2
        # Whatever comes in later has been seen by then too.
        since = max([p["at"], (p.get("line") or {}).get("at", 0), *(it["at"] for it in p["items"])])
        if p.get("contact"):
            since = max(since, p["contact"]["at"] + 0.8)  # and what one does to the other is seen to the end
        word = min((t for _, t in timed if since + 1.5 < t < end - 1.5), key=lambda t: abs(t - middle), default=None)
        if word is None:
            continue
        # Whoever feels something, not the one who only stands there.
        it = max(whole, key=lambda q: q["who"]["actions"][0]["expression"] != "neutral")
        face = {k: v for k, v in it.items() if k in ("is", "who")} | {"at": round(word - EARLY, 2), "close": True}
        out.append({"at": round(word - EARLY, 2), "how": "one", "items": [face]})
    return out


def _nearer(p: dict[str, Any], end: float, timed: list[tuple[str, float]]) -> dict[str, Any] | None:
    """The same thing closer up, or the one of two that is being talked about by then: an offer sign stood
    there for seven seconds (REEL_0087), two tubs side by side for as long (REEL_0081)."""

    drawn = [it for it in p["items"] if it["is"] in ("thing", "animal", "person") and not it.get("close")
             and not any(m["do"] in _GOES for m in it.get("does") or [])]  # fmt: skip
    if p.get("contact") or p.get("line") or not drawn or p["how"] not in ("one", "together", "side-by-side", "leads-to"):
        return None
    if len(p["items"]) == 1 and drawn[0]["is"] == "person":
        return None  # lying down, from nearer by, loses a hand
    since = max([p["at"], *(it["at"] for it in p["items"]), *(m["at"] for it in p["items"] for m in it.get("does") or [])])
    middle = (p["at"] + end) / 2
    word = min((t for _, t in timed if since + 1.5 < t < end - 1.2), key=lambda t: abs(t - middle), default=None)
    if word is None:
        return None
    at = round(word - EARLY, 2)
    told = " ".join(w for w, t in timed if t >= word - 0.6).lower()
    named = [it for it in drawn if any(re.search(rf"\b{re.escape(w)}", told) for w in re.findall(r"[a-z]{4,}", f"{it.get('label') or ''} {it.get('name') or ''}".lower()))]  # fmt: skip
    it = copy.deepcopy((named or drawn)[-1]) | {"at": at}
    for k in ("scale", "row", "others"):  # what it did stays done: an opened door is still open
        it.pop(k, None)
    if len(p["items"]) > 1:
        return {"at": at, "how": "one", "items": [it]}
    it.pop("label", None)  # it would slide down into the words
    return {"at": at, "how": "one", "items": [it], "zoom": 1.15}


def _others(who: dict[str, Any], name: str) -> list[dict[str, Any]]:
    """The rest of a crowd. REEL_0071's plane was full of the same man."""

    same = {"uniform", "armour", "spacesuit", "football-kit", "superhero", "scrubs", "chef", "suit", "robe", "hi-vis"}
    out = []
    for n in range(1, 7):
        sex = "woman" if n % 2 else "man"
        p = casting.dress({"id": f"{staging.key(name)}-{n}"}, sex, reel_id=str(n))
        keep = ("skin", "hair", "hair_color") + (() if who.get("outfit") in same else ("top_color", "bottom_color", "outfit"))  # fmt: skip
        out.append({k: p[k] for k in keep if p.get(k)} | {"lashes": sex == "woman"})
    return out


#: More than this in one row are too small to tell apart.
MOST_IN_A_ROW = 8


def _in_a_row(item: dict[str, Any], name: str, how: str) -> None:
    """Two of them next to six of them: REEL_0074's plan said so and one woman stood on each side."""

    if how in ("many", "bars", "parts", "steps", "inside") or item["is"] not in ("person", "animal", "thing"):
        return
    n = round(item.pop("amount", 0) or 0)
    if n < 2 or n > 99 or item.get("close"):
        return
    item["row"] = min(n, MOST_IN_A_ROW)
    if item["is"] == "person" and not fandom.costume(name, heroes=True):
        item["others"] = _others(item["who"], name)


def _sizes(items: list[dict[str, Any]]) -> None:
    """How big each is beside the biggest, where they differ: the bulky suit was the smaller one."""

    sizes = [SIZES[it.pop("size", "normal")] for it in items]
    drawn = [it["is"] not in ("number", "words") for it in items]
    if sum(drawn) < 2 or len({s for s, d in zip(sizes, drawn, strict=True) if d}) < 2:
        return
    people = [d and it["is"] == "person" for it, d in zip(items, drawn, strict=True)]
    if sum(people) > 1 and max(s for s, q in zip(sizes, people, strict=True) if q) > 1:
        # "Small" beside a giant is an ordinary person, not a doll.
        sizes = [max(s, 1.0) if q and s != SIZES["tiny"] else s for s, q in zip(sizes, people, strict=True)]  # fmt: skip
    most = max(s for s, d in zip(sizes, drawn, strict=True) if d)
    for it, s, d in zip(items, sizes, drawn, strict=True):
        if d:
            it["scale"] = round(s / most, 3)


def _same_thing(was: dict[str, Any], now: dict[str, Any]) -> bool:
    a, b = (p["items"][0] if p["how"] == "one" and p["items"] else {} for p in (was, now))
    return bool(a.get("name")) and a.get("name") == b.get("name")


#: What leaves nothing behind it.
_GOES = {"vanish", "crumble", "explode", "fly", "drive", "slide"}


def _sound_pictures(
    pictures: list[dict[str, Any]], seconds: float, place: bool, spec: dict[str, Any]
) -> list[dict[str, Any]]:
    """Every scene has something to look at, and nothing arrives after its picture has gone."""

    ends = [p["at"] for p in pictures[1:]] + [seconds]
    out = []
    for p, end in zip(pictures, ends, strict=False):
        if p.get("contact"):
            # Time enough to see it land.
            p["contact"]["at"] = round(max(p["at"], min(p["contact"]["at"], end - 1.1)), 2)
        for it in [*p["items"], *([p["line"]] if p.get("line") else [])]:
            it["at"] = round(max(p["at"], min(it["at"], end - 0.45)), 2)
            for m in it.get("does") or []:
                m["at"] = round(max(p["at"], min(m["at"], end - 0.4)), 2)
        gone = [m for it in p["items"] for m in it.get("does") or [] if m["do"] in _GOES]
        if gone and len(gone) >= len(p["items"]):
            for m in gone:  # an empty picture says nothing: it goes as the next one comes
                m["at"] = round(max(m["at"], end - 0.7), 2)
        if p["how"] == "bars":
            if sum(1 for it in p["items"] if it.get("amount")) < 2:
                p["how"] = "side-by-side"
            _one_measure(p["items"])
            for it in p["items"]:
                if it.pop("told", False):
                    it.pop("text", None)  # its label says how much it is
                elif it.get("amount"):
                    it.setdefault("text", _read(it["amount"], str(spec.get("said") or "")))
        if p["how"] in ("inside", "parts", "steps", "leads-to", "side-by-side", "together") and len(p["items"]) < 2:
            p["how"] = "one"
        if p["how"] == "one" and len(p["items"]) > 1:
            p["how"] = "side-by-side"
        if p["how"] == "steps":
            for it in p["items"]:
                it.setdefault("label", it.get("text") or it.get("name", "").replace("-", " "))
        if p["how"] in ("side-by-side", "leads-to", "together"):
            p["items"] = p["items"][:4 if p["how"] == "side-by-side" else 3]
        if p["items"] or place:
            out.append(p)
        elif out:
            continue  # the last picture stays up instead of an empty one
    if not out:
        words = " ".join(str(spec.get("said") or " ".join(spec.get("lines") or []) or "").split()[:5])
        out = [{"at": 0.0, "how": "one", "items": [{"is": "words", "at": 0.0, "text": words}] if words else []}]  # fmt: skip
    out[0]["at"] = 0.0
    return out


_MEASURES = (
    {"second": 1, "sec": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600, "day": 86400, "night": 86400, "week": 604800, "month": 2629800, "year": 31557600, "decade": 315576000, "century": 3155760000, "centurie": 3155760000},
    {"mm": 0.1, "cm": 1, "inch": 2.54, "inche": 2.54, "feet": 30.48, "foot": 30.48, "ft": 30.48, "m": 100, "metre": 100, "meter": 100, "km": 100000, "mile": 160934},
    {"mg": 0.001, "g": 1, "gram": 1, "oz": 28.35, "ounce": 28.35, "lb": 453.6, "pound": 453.6, "kg": 1000, "kilo": 1000, "tonne": 1000000, "ton": 1000000},
    {"ml": 1, "cl": 10, "l": 1000, "litre": 1000, "liter": 1000},
)  # fmt: skip


def _one_measure(items: list[dict[str, Any]]) -> None:
    """Bars of six weeks and eight months stood nearly as high as each other (REEL_0086: 6 and 8)."""

    found = []
    for it in items:
        m = re.fullmatch(r"(?:about |around |over |under )?(\d[\d,]*(?:\.\d+)?) ?([a-z]+?)s?", str(it.get("label") or "").strip().lower())  # fmt: skip
        if not m or not it.get("amount") or float(m[1].replace(",", "")) != it["amount"]:
            return
        found.append((it, m[2]))
    sizes = next((q for q in _MEASURES if all(unit in q for _, unit in found)), None)
    for it, unit in found if sizes else ():
        it["amount"] = it["amount"] * sizes[unit] / min(sizes[u] for _, u in found)
        it["told"] = True


def _read(amount: float, said: str) -> str:
    """An amount as the narrator says it: 80 is "80%" when that is what we hear."""

    plain = f"{amount:,.2f}".rstrip("0").rstrip(".")
    for m in re.finditer(r"[£$€]?\d[\d,]*(?:\.\d+)?\s?(?:%|kg|g|ml|l|km|cm|m|mph|°C)?(?![\w])", said):
        if re.sub(r"[^\d.]", "", m[0]).rstrip(".") == plain.replace(",", ""):
            return m[0].strip()
    return plain


def _everyday(name: str) -> str:
    return f"an ordinary {name.replace('-', ' ')}, the everyday kind"


def _plain(items: list[dict[str, Any]], looks: dict[str, str]) -> list[str]:
    """The library's things that this reel shows just as they are, most seen first."""

    seen: dict[str, int] = {}
    kept_as_is: set[str] = set()
    for it in items:
        n = it["thing"]
        if it.get("markup") or n in looks or not staging.thing_name(n):
            continue
        seen[n] = seen.get(n, 0) + 1
        # Something written on it, moving in it or coloured for this reel is what the library can do.
        # And what a famous character is known by isn't an everyday one: Captain America got a wooden shield.
        if it.get("says") or it.get("does") or it.get("colors") or it.get("theirs"):
            kept_as_is.add(n)
    return sorted((n for n in seen if n not in kept_as_is), key=lambda n: -seen[n])


def _only_ours(it: dict[str, Any]) -> bool:
    """Written on, switched on or coloured for this reel, or a famous character's own: not an everyday one."""

    return bool(it.get("says") or it.get("colors") or it.get("theirs")) or any(m["do"] in ("on", "off", "open", "close") for m in it.get("does") or [])  # fmt: skip


def _better_drawn(items: list[dict[str, Any]], looks: dict[str, str], shelf: Any) -> dict[str, str]:
    """Those that an earlier reel's sheet drew already."""

    plain = {n: _everyday(n) for n in _plain(items, looks)}
    return {
        n: what
        for n, what in plain.items()
        if (art := shelf.get(propmaker._shelf_name(n, plain))) and sheet.MARK in str(art)
    }


def furnish(document: dict[str, Any], *, looks: dict[str, str], shelf: Any, writer: Any, reel_id: str, look: str) -> list[str]:  # fmt: skip
    """A drawing for everything nobody has drawn, through the same shelf as the acted reels."""

    items = [
        q
        for sc in document["scenes"]
        for la in sc["layers"]
        for p in la.get("pictures") or []
        for it in p["items"]
        for q in (it, it.get("holds"))
        if q and q.get("is") == "thing"
    ]
    for it in items:
        it["id"] = it["thing"]

    def paint(some: list[dict[str, Any]]) -> list[str]:
        return propmaker.furnish({"scenes": [{"layers": some}]}, special=looks, shelf=shelf, writer=writer, reel_id=reel_id, look=look, system=PAINTER, most=AT_A_TIME, as_described=True)  # fmt: skip

    def undrawn() -> list[str]:
        left = [it["thing"] for it in items if not it.get("markup")]
        return [n for n in dict.fromkeys(left) if n in looks or not staging.thing_name(n)]

    for it in items:
        # An everyday thing, shown as it is: the ready drawing is right every time and costs nothing.
        plain = it["thing"] not in looks or stock.says_no_more(it["name"], looks[it["thing"]])
        if plain and not _only_ours(it) and (art := stock.drawing(it["name"])):
            it |= art
    looks = {**looks, **_better_drawn(items, looks, shelf)}
    # A few at a time, side by side, and whatever came back broken once more.
    names = undrawn()[:MOST_DRAWN]
    # One hand draws a thing in all its states, or the pan changes shape between two pictures.
    base = {it["thing"]: it["name"] for it in reversed(items)}
    order = list(dict.fromkeys(base[n] for n in names))
    names.sort(key=lambda n: order.index(base[n]))
    drawn: list[str] = []
    new = [n for n in names if shelf.get(propmaker._shelf_name(n, looks)) is None and not (n in looks and shelf.like(n, looks[n]))]  # fmt: skip
    # A sheet costs the same for two drawings as for twelve, so the library's own plain ones join in.
    spare = [n for n in _plain(items, looks) if shelf.painter][: max(0, sheet.MOST - len(new))]
    both = {**looks, **{n: _everyday(n) for n in spare}}
    came = propmaker.paint_sheet([*new, *spare], both, shelf)
    drawn += [n for n in came if n in new]
    looks |= (more := {n: both[n] for n in spare if n in came})
    names += list(more)
    base |= {n: n for n in more}
    for it in items:
        # The sheet didn't come: the right thing, plainly, before shapes typed out by a text model.
        if not it.get("markup") and it["thing"] in new and it["thing"] not in came and (art := stock.drawing(it["name"], looks.get(it["thing"], ""))):  # fmt: skip
            it |= art
    names = [n for n in names if any(it["thing"] == n and not it.get("markup") for it in items)]
    for again in (False, True):
        names = names if not again else [n for n in undrawn() if n in names]
        parts: list[list[str]] = []
        for _, same in groupby(names, key=base.__getitem__):
            states = list(same)
            if not parts or len(parts[-1]) + len(states) > AT_A_TIME:
                parts.append([])
            for n in states:
                if len(parts[-1]) == AT_A_TIME:
                    parts.append([])
                parts[-1].append(n)
        groups = [[it for it in items if it["thing"] in part and not it.get("markup")] for part in parts]  # fmt: skip
        if groups:
            with ThreadPoolExecutor(max_workers=len(groups)) as pool:
                for got in pool.map(paint, groups):
                    drawn += got
    for it in items:
        it.pop("id", None)
        it.pop("theirs", None)
        if it.get("markup"):
            it.pop("colors", None)  # painted as described
            continue
        # Never drawn: the same thing in another state, else the library's.
        twin = next((q for q in items if q["name"] == it["name"] and q.get("markup")), None)
        if twin:
            it |= {k: twin[k] for k in ("markup", "w", "h", "words_at", "sits") if k in twin}
        # By the library's own name: "bare bone skeleton with claws" left Magneto lifting nothing.
        it["thing"] = it["name"] if it.get("markup") else staging.thing_name(it["name"]) or it["name"]  # fmt: skip
    _without_blanks(document)
    return drawn


def _things(design: dict[str, Any]) -> list[tuple[float, float, dict[str, Any]]]:
    """Every drawn thing with the seconds of the reel its picture is up."""

    out = []
    start = 0.0
    for sc in design.get("scenes") or []:
        seconds = float(sc.get("seconds") or 0)
        for la in sc.get("layers") or []:
            pictures = la.get("pictures") or []
            if not pictures:
                continue  # the words on screen are a layer too, and hold no pictures
            for p, end in zip(pictures, [*(q["at"] for q in pictures[1:]), seconds], strict=True):
                out += [(start + p["at"], start + end, q) for it in p["items"] for q in (it, it.get("holds")) if q and q.get("markup")]  # fmt: skip
        start += seconds
    return out


def painted_at(design: dict[str, Any], painted: dict[str, str], times: list[float]) -> dict[int, list[str]]:
    """Which painted things each checked picture (from 1) shows."""

    out: dict[int, list[str]] = {}
    for n, t in enumerate(times, start=1):
        shown = [q["thing"] for a, b, q in _things(design) if a <= t < b and q.get("thing") in painted]
        if shown:
            out[n] = list(dict.fromkeys(shown))
    return out


#: The strong painter's share of what is left: this much stays for the last checks and the caption.
KEPT_GBP = 0.003
MOST_REPAINTED = 4


def repaint(
    design: dict[str, Any],
    painted: dict[str, str],
    wrong: dict[str, str],
    *,
    shelf: Any,
    writer: Any,
    model: str,
    budget: float,
    reel_id: str,
    look: str,
    cheap: str = "",
) -> list[str]:
    """What a first-time viewer took for something else, drawn again by the stronger model.

    REEL_0070's drawer of rubber bands was a fried egg on a tray, and stayed that. ``wrong``: name to
    what it was taken for, worst first. As many as the reel can still pay for; ``cheap`` has another go
    at the others for next to nothing, told what went wrong."""

    def room(n: int) -> int:
        return 400 + 800 * n

    left = [n for n in wrong if painted.get(n)]
    if again := propmaker.paint_sheet(left, painted, shelf, wrong):
        for n in again:
            _put_in(design, n, shelf.get(propmaker._shelf_name(n, painted)))
        return again
    # Shapes typed out by a text model would be a step down from what the image model drew.
    sheet_drawn = {q["thing"] for _, _, q in _things(design) if sheet.MARK in q["markup"] or stock.MARK in q["markup"]}
    left = [n for n in left if n not in sheet_drawn]
    names = left[:MOST_REPAINTED]
    while names and writer.estimate_gbp(input_tokens=1300, output_tokens=room(len(names)), model=model) > budget - KEPT_GBP:  # fmt: skip
        names.pop()
    done: list[str] = []
    for who, ask in ((model, names), (cheap, [n for n in left if n not in names][:MOST_REPAINTED])):
        if not who or not ask:
            continue
        orders = "\n".join(f"- {n}: {painted[n]} (the last painter's was taken for: {wrong[n][:140]})" for n in ask)  # fmt: skip
        got = writer.structured(
            purpose="draw_props",
            system=PAINTER,
            prompt=f"Draw these, using each name exactly as written:\n{orders}\n\nWhoever sees one alone must be"
            " able to say what it is. Start from the outline everybody knows it by, and show enough of what it"
            f" belongs to.\n\n{f'The cartoon they are for looks like this: {look}' if look else ''}",
            output=propmaker.Drawings,
            subject=reel_id,
            model=who,
            max_tokens=room(len(ask)),
            effort="low",
            estimate_input_tokens=1300,
        )
        done += _swap(design, painted, got.drawings, ask, shelf)
    return done


def _swap(design: dict[str, Any], painted: dict[str, str], drawings: list[Any], names: list[str], shelf: Any) -> list[str]:  # fmt: skip
    """The new drawing wherever the old one was, unless it is no drawing."""

    from content_lab_factory.reels.design import sanitize_svg

    done = []
    for art in drawings:
        name = next((n for n in names if staging.key(art.name) == n), None)
        art.svg = propmaker.mended(art.svg)
        if not name or not propmaker.sound(art) or not sanitize_svg(art.svg):
            continue
        shelf.put(propmaker._shelf_name(name, painted), art.model_dump(exclude={"name"}))
        _put_in(design, name, art.model_dump())
        done.append(name)
    return done


def _put_in(design: dict[str, Any], name: str, art: dict[str, Any]) -> None:
    from content_lab_factory.reels.design import sanitize_svg

    fresh = propmaker._drawn(art, name)
    for _, _, q in _things(design):
        if q.get("thing") == name:
            for k in ("words_at", "sits"):
                q.pop(k, None)
            q |= fresh | {"markup": sanitize_svg(fresh["markup"]) or q["markup"]}


def _without_blanks(document: dict[str, Any]) -> None:
    """What nobody could draw is left out. Its name in big letters tells a viewer nothing."""

    def blank(it: dict[str, Any]) -> bool:
        return it.get("is") == "thing" and not it.get("markup") and not staging.thing_name(it["thing"])  # fmt: skip

    for sc in document["scenes"]:
        for la in sc["layers"]:
            kept: list[dict[str, Any]] = []
            for p in la.get("pictures") or []:
                items = []
                for it in p["items"]:
                    if (it.get("holds") or {}) and blank(it["holds"]):
                        it.pop("holds")
                    if not blank(it):
                        items.append(it)
                    elif p["how"] in ("parts", "steps") and items:
                        text = it.get("label") or it["name"].replace("-", " ")
                        items.append({"is": "words", "at": it["at"], "text": text, "label": text})
                if items or not p["items"]:
                    how = "one" if len(items) == 1 and p["how"] != "many" else p["how"]
                    kept.append({**p, "items": items, "how": how})
            if kept:
                kept[0]["at"] = 0.0
                kept[0].pop("same", None)
                la["pictures"] = kept
            else:
                for p in la.get("pictures") or []:
                    for it in p["items"]:
                        if blank(it):
                            it |= {"is": "words", "text": it["name"].replace("-", " ")}


def police(
    document: dict[str, Any], scenes: list[dict[str, Any]], direction: dict[str, Any]
) -> dict[str, Any]:
    """The finished design: lengths from the voice, a cut at every new picture, safe drawings."""

    from content_lab_factory.reels.design import sanitize_svg

    out = []
    for sc, spec in zip(document["scenes"], scenes, strict=True):
        layers = sc["layers"]
        for la in layers:
            for p in la["pictures"]:
                for it in p["items"]:
                    for q in (it, it.get("holds") or {}):
                        q.pop("looks", None)
                        q.pop("name", None)
                        if q.get("markup"):
                            safe = sanitize_svg(q["markup"])
                            if safe:
                                q["markup"] = safe
                            else:
                                q.pop("markup")
        out.append(
            {
                "seconds": round(float(spec["seconds"]), 3),
                "background": sc["background"],
                "atmosphere": [],
                "layers": layers,
                "transition": "cut",
                "camera": "none",
                "cuts": [p["at"] for la in layers for p in la["pictures"] if p["at"] > 0],
            }
        )
    return {"direction": direction, "scenes": out}
