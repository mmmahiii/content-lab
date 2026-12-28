"""The scene plan as a form to fill in.

The art director used to write scenes in short free lines ("him in pyjamas on sofa @right,
asleep under duvet") that shorthand.py had to understand. The plan was usually right and the
reading of it was not: "hands of cook" became a second cook, "five tallies in marker" and
"asleep under duvet" were dropped without a word, and every new script found new ones. Here each
fact has its own box, and every scene says in full who is there and how, so nothing is guessed.

``to_board`` turns a filled-in form into the storyboard the rest of the app already draws.
"""

from __future__ import annotations

import copy
import re
from typing import Annotated, Any, ClassVar

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, WithJsonSchema

from content_lab_factory.reels import casting, places, propmaker, staging, styles

SPOTS = ["far-left", "left", "centre", "right", "far-right"]
POSES = ["standing", "sitting", "lying"]
STATES = ["", "smoking", "burning", "steaming", "leaking", "ringing", "sparkling"]
_STATE = {"smoking": "smoke", "burning": "burn", "steaming": "steam", "leaking": "leak", "ringing": "ring", "sparkling": "sparkle"}  # fmt: skip
#: What a thing does by itself while we watch.
THING_DOES = ["appear", "vanish", "fall", "slide", "roll", "open", "close", "on", "off", "smoke", "burn", "steam", "leak", "ring", "sparkle", "explode", "crumble", "shake", "bounce", "spin", "drive", "fly"]  # fmt: skip
DOES = [*staging.ACTIONS, "arrive", "leave", *[d for d in THING_DOES if d not in staging.ACTIONS]]
SIZES = ["full", "medium", "close"]
#: How big somebody is drawn, feet to hair. An ordinary grown-up is 820.
BUILDS = {"tiny": 215.0, "small": 430.0, "normal": 820.0, "giant": 1190.0}


def _one_of(names: list[str], fallback: str, read: Any = None) -> Any:
    """One of these names. Something else is the nearest of them, never a reason to fail."""

    def near(value: Any) -> str:
        k = staging.key(value)
        if k in names:
            return k
        got = read(value) if read and k else None
        return got if got in names else fallback

    return Annotated[str, BeforeValidator(near), WithJsonSchema({"type": "string", "enum": names})]


def _spot(value: Any) -> str:
    k = staging.key(value).replace("center", "centre").replace("middle", "centre")
    return next((s for s in ("far-left", "far-right", "left", "right", "centre") if s in k), "centre")  # fmt: skip


def _pose(value: Any) -> str:
    k = staging.key(value)
    return "sitting" if "sit" in k or "sat" in k else "lying" if re.search("ly|lie|sleep|curl", k) else "standing"  # fmt: skip


def _does(value: Any) -> str | None:
    if re.search(r"\b(?:to|into)-(?:dust|ash|ashes)$", staging.key(value)):
        return "crumble"  # "turns to dust" was a look over the shoulder
    return staging.action_name(value) or staging.happening(value, thing=True) or None


Spot = _one_of(SPOTS, "centre", _spot)
Pose = _one_of(POSES, "standing", _pose)
State = _one_of(STATES, "")
Feeling = _one_of(list(staging.FEELINGS), "neutral", staging.feeling)
Does = _one_of(DOES, "idle", _does)
Time = _one_of(list(staging.TIMES), "day")
Size = _one_of(SIZES, "medium", lambda v: {"wide": "full", "extreme": "close"}.get(staging.key(v)))
Yes = Annotated[bool, BeforeValidator(lambda v: v if isinstance(v, bool) else str(v).lower() in ("true", "yes", "1"))]  # fmt: skip
Text = Annotated[str, BeforeValidator(lambda v: "" if v is None else " ".join(str(v).split()))]


class _Box(BaseModel):
    # Every box is asked for, "" when there is nothing to say: a box that may be left out is one a
    # cheap model leaves out, and only a few optional ones are allowed in one form.
    model_config = ConfigDict(
        extra="ignore", json_schema_extra=lambda s: s.update(required=list(s.get("properties", {})))
    )


def _build(value: Any) -> str | None:
    k = staging.key(value)
    if not k:
        return None
    return "tiny" if _TINY.search(k.replace("-", " ")) else "giant" if re.search(r"giant|huge|enormous|towering", k) else "small" if "small" in k else "normal"  # fmt: skip


_ROOM = re.compile(r"(?:(?:bare|plain|grey|gray|white|stone|brick|concrete|back|empty|wooden)\s+)*(?:walls?|floor|ceiling)")
_DUST = re.compile(r"\b(?:dust|ash|ashes)-(?:cloud|clouds|pile|heap|swirl|puff|mound)s?$|-dust$|^(?:cloud|pile|heap)-of-(?:dust|ash|ashes)$")
_TINY = re.compile(r"\b(?:tiny|miniature|minuscule|shrunk(?:en)?|(?:ant|thumb|bug|insect|doll|mouse|toy|pocket|finger)[ -]?sized?|size of an? (?:ant|thumb|bug|coin|mouse|toy|doll|finger))\b", re.IGNORECASE)  # fmt: skip
Build = _one_of(list(BUILDS), "normal", _build)


class Somebody(_Box):
    name: Text = Field(description="who, exactly as in `cast`")
    size: Build = Field(default="normal", description="how big next to an ordinary person: tiny = fits in a hand, small = knee high, giant = half as tall again")  # type: ignore[valid-type]  # fmt: skip
    spot: Spot = "centre"  # type: ignore[valid-type]
    pose: Pose = "standing"  # type: ignore[valid-type]
    on: Text = Field(default="", description="what they sit, stand or lie on or are in: sofa, bed, bath, car. Somebody tiny can be on a person: 'joe's shoulder', 'joe's head', 'joe's hand'. '' = the floor")  # fmt: skip
    wrapped_in: Text = Field(default="", description="duvet, blanket or towel round or over them. '' = nothing")  # fmt: skip
    holding: Text = Field(default="", description="the one thing in their hand, by its name in `things` style. '' = empty hands")  # fmt: skip
    wearing: Text = Field(default="", description="only if not their usual clothes: 'pyjamas', 'wet hair, towel'")  # fmt: skip
    feeling: Feeling = "neutral"  # type: ignore[valid-type]
    asleep: Yes = False


class Something(_Box):
    name: Text = Field(description="plain name: 'frying pan'. The same name all through the reel")
    spot: Spot = "centre"  # type: ignore[valid-type]
    on: Text = Field(default="floor", description="floor, wall, or the thing it stands on: hob, table")  # fmt: skip
    says: Text = Field(default="", description="words, numbers or marks to read on it: 'MINE', 'IIII I'. '' = none")  # fmt: skip
    looks: Text = Field(default="", description="what a painter must know if it is not an ordinary one, whole: 'pan full of black burnt onions'. '' = ordinary")  # fmt: skip
    now: State = ""  # type: ignore[valid-type]


class Deed(_Box):
    at: float = 0
    who: Text = ""
    does: Does = "idle"  # type: ignore[valid-type]
    to: Text = Field(default="", description="the person or thing it is done to, or a spot to walk to. '' = nobody")  # fmt: skip
    feeling: Feeling = "neutral"  # type: ignore[valid-type]


class Look(_Box):
    at: float = 0
    size: Size = "medium"  # type: ignore[valid-type]
    on: Text = Field(default="all", description="a person, a thing, or all")


class FormScene(_Box):
    beat: int = Field(description="Which script beat this scene shows (0-based)")
    place: Text = ""
    time: Time = "day"  # type: ignore[valid-type]
    recording: Yes = Field(default=False, description="true: we are watching what a camera or phone recorded")  # fmt: skip
    turn: Text = Field(default="", description="what we SEE change in this scene, start to end: 'the chairs are there, then heaps of dust'. Then show it with `things` as they are at the start and the act that changes them. '' only if nothing does")  # fmt: skip
    people: list[Somebody] = Field(default_factory=list)
    things: list[Something] = Field(default_factory=list)
    acts: list[Deed] = Field(default_factory=list)
    shots: list[Look] = Field(default_factory=list)


class Member(_Box):
    name: Text = Field(description="what the script calls them")
    look: Text = Field(default="", description="in words: 'old, grey bun, mustard cardigan, glasses'")  # fmt: skip
    skin: Text = Field(default="", description="hex skin tone")
    hair: Text = ""
    hair_color: Text = ""
    outfit: Text = ""
    top_color: Text = ""
    animal: Text = Field(default="", description="cat, owl...: only for an animal")
    thing: Text = Field(default="", description="only for a thing that is a character: it talks or wants something")  # fmt: skip
    back: Text = Field(default="", description="only for somebody drawn on this page before: their name there")  # fmt: skip


class FormDirection(_Box):
    name: Text = Field(description="A short name for this reel's look")
    palette: list[str] = Field(description="six hex colours: background, surface, ink, two accents, a detail")  # fmt: skip
    texture: Text = "none"
    style: styles.DStyle | None = None


class Form(_Box):
    #: Asked for the way the old designs were, which is known to work. Its lists of names are longer
    #: than anything tried as a strict schema, and a refusal there would lose the whole drawing.
    BY_TOOL: ClassVar[bool] = True
    direction: FormDirection
    cast: list[Member] = Field(default_factory=list)
    title: Text = Field(default="", description="2-5 words on the first frame that say what this is about")  # fmt: skip
    scenes: list[FormScene]


SYSTEM = """You direct short vertical cartoons. You get a finished script (never rewrite it) and \
fill in a form that says, for every scene, who is there, what is there, who does what, and what \
the camera sees. A drawing engine draws exactly what the form says and nothing else: whatever you \
leave out is not on screen, and whatever you put in is.

Work through each scene like this:
1. Read "what happens (draw it)" and, where it is given, "in this order". That is often only how a scene ends up. Work out what a stranger has to SEE HAPPEN to get it, and the state it starts from.
2. PEOPLE: everybody in the scene, as it starts, and nobody else. Someone who is only talked about, or heard \
from another room, is not in it. For each: standing, sitting or lying? On what? Wrapped in \
something? What is in their hand (a gauntlet or a glove too)? Asleep? Tiny or giant, if the story says so? One person is one entry, never "hands of".
3. THINGS: only what the line needs, one to four, whatever people sit or lie on included. What \
somebody holds or is wrapped in goes in their own boxes, not here. If the story turns on how a \
thing looks (black, cracked, empty, full), say so in `looks`, whole and concrete; when it changes, \
the later scene gives the new look. If it turns on words, a number or marks, put exactly those in `says`.
4. ACTS: what moves. One to three a scene, that the script says or that go with the words (a point, a \
shrug, a shake of the head). What the scene turns on (a throw, a fall, a slap, somebody storming out) \
happens on screen, before the line that answers it, and then how it ends: thrown, hit, down. The next \
time it happens, we see it again. For a throw it starts in their hand. What is thrown at somebody \
comes back off a shield or a pan by itself, and otherwise drops at their feet. What the script says is \
destroyed, wiped out or gone must stand there whole first, one to three things or people in plain sight, \
and then have an act of their own: `who` is that thing or person, `does` is crumble (to dust), explode, \
fall or vanish. A room that empties needs something in it to lose. `to` is the person or thing it is done to. Being somewhere, sitting, \
lying, holding or being wrapped is not an act: it is already in the boxes above. No invented business.
5. SILENCES: where it says "nobody speaks", the script wants that moment watched. Know what it is for (a face taking it in, somebody quietly doing something, the thing itself), start that act or feeling as the silence starts, and have a shot of it begin there and stay. Don't cut inside it.
6. SHOTS: first one that shows who and what together; then, if the scene is over 2.5 seconds, a close \
one on the face or the thing that matters right then.

Rules:
- Every scene is filled in completely, also when it carries straight on from the one before: same \
place written the same way, same names, everybody and everything that is still there.
- Two people talking stand or sit apart, one `left` and one `right`, and keep their sides for the \
whole place. A thing they use is between them or beside its user.
- Mouths move by themselves on each one's own lines. Whoever listens reacts with their face.
- The thing the joke or the point depends on must be seen in the scene where it matters.
- Going somewhere: whoever drives or rides is in `people`, sitting `on` the car, bike or boat; that is \
in `things`; and the act is the driver's: `drive`. The place is the road or the water they are on, and it \
goes past them by itself. What they carry along is in `things`, `on` the car. Parked, or stuck: no `drive`.
- `now` is only for what we see coming off a thing at that moment: burning means flames, burnt food at most smokes.
- `title` says what the reel is about, as somebody would search for it. It never gives away the turn or the ending.
- We must tell at a glance who is who: people look like the voice they have (woman or man, age), with \
hair and clothes to match. `look` is what they look like, never how they sound.
- Somebody tiny is `tiny` in every scene they are tiny in, and `on` whatever carries them: a shoulder, a \
hand, a table. They stay there until the script moves them. Never list a shoulder or a hand as a thing.
- A thing has no face unless the script makes it a character; then it goes in `cast` with `thing`.
- If the script only speaks of hands or "the cook", it is one whole person: put them in `cast` and show them.
- The first scene opens on the subject itself, already happening.
- Seen on a phone or camera recording: `recording` true, and only who was filmed is in it.
- Original drawings only: no brands, logos, real people or existing characters."""


EXAMPLE = """One scene filled in (from another reel; never copy it). Script: "Nan sits on the stairs with a \
towel round her, holding a soggy letter, while Joe stares at the hole in the ceiling."
{"beat": 2, "place": "hallway", "time": "day", "recording": false,
 "turn": "water drips from the hole into Nan's lap",
 "people": [{"name": "nan", "spot": "left", "pose": "sitting", "on": "stairs", "wrapped_in": "towel", "holding": "letter", "wearing": "", "feeling": "tired", "asleep": false},
            {"name": "joe", "spot": "right", "pose": "standing", "on": "", "wrapped_in": "", "holding": "", "wearing": "", "feeling": "surprised", "asleep": false}],
 "things": [{"name": "stairs", "spot": "left", "on": "floor", "says": "", "looks": "", "now": ""},
            {"name": "ceiling hole", "spot": "right", "on": "wall", "says": "", "looks": "jagged round hole with water dripping out", "now": "leaking"}],
 "acts": [{"at": 0, "who": "joe", "does": "look-up", "to": "ceiling hole", "feeling": "surprised"}],
 "shots": [{"at": 0, "size": "full", "on": "all"}, {"at": 1.6, "size": "close", "on": "nan"}]}"""


def catalogue(*, hair: list[str], outfits: list[str]) -> str:
    return "\n".join(
        [
            (
                f"PLACES with furniture of their own: {', '.join(p for p in staging.PLACES if p != places.NAME)}. "
                "Use one of these names when the script's place is one of them. Anywhere else: name it and say what "
                "it is made of, 'courtroom: indoors, panelled walls, arched windows, wooden floor'."
            ),
            "THINGS: any object by its plain name; everything can be drawn.",
            (
                f"`cast`: hair {', '.join(hair)}; outfit {', '.join(outfits)}. People in one reel look clearly different "
                "from each other: hair, skin and the colour of their clothes."
            ),
        ]
    )


# ---- from the form to a storyboard -------------------------------------------------------

#: Stands on the floor however it was filled in: "fridge on wall" hung in the air.
_STANDS = re.compile(r"\b(?:fridge|freezer|cooker|oven|bed|sofa|armchair|chair|bath|bathtub|desk|table|counter|bin|wardrobe|stairs|door|washing machine|bookshelf|car)\b")  # fmt: skip
_COVERS = re.compile(r"\b(?:duvet|blanket|quilt|cover|covers|bedding|towel|throw|sheet|curtain|cloak)\b")  # fmt: skip
_COVER_COLOURS = {"towel": "#e9d9c6", "blanket": "#c98a5b", "throw": "#c98a5b"}
DUVET = "#f3eee2"
#: Being somewhere is in the boxes; written again as an act it had people sitting down twice.
#: How the script says an animal has nothing left, or pretends to.
_LIMP = re.compile(r"\b(?:limp(?:ly)?|flat(?:ter)?|flop(?:s|ped)?|collapse[sd]?|slump(?:s|ed)?|play(?:s|ing)? dead|faint(?:s|ed)?|sprawl(?:s|ed)?|lifeless(?:ly)?|weakly|exhausted|starving)\b")  # fmt: skip


def _limp(sc: dict[str, Any], row: dict[str, Any], before: set[str]) -> set[str]:
    """Who lies there with nothing left. The dog that pretended to starve for a sausage lay with its
    head up, smiling, and nobody saw what it was up to."""

    told = str(row.get("action") or "").lower()
    out = set()
    for p in sc["people"]:
        who, name = staging.key(p["name"]), re.escape(p["name"].lower())
        said = re.search(rf"\b{name}\b.{{0,40}}?{_LIMP.pattern}|{_LIMP.pattern}\s+(?:\w+\s+)?{name}\b", told)  # fmt: skip
        if p["pose"] == "lying" and not p["asleep"] and (said or who in before):
            out.add(who)
    return out


#: Whoever lies there says it lying down: their mouth moves by itself, and shouting sat them up.
_ALREADY = {"standing": {"idle"}, "sitting": {"sit", "idle"}, "lying": {"lie", "flop", "sleep", "idle", "talk", "shout", "whisper"}}  # fmt: skip
_BEDS = {"bed"}
_WORN = re.compile(r"\b(?:cape|cloak|scarf|crown|glasses|apron|helmet)\b")
_OFF = re.compile(r"\b(?:spare|second|another|extra|empty|fallen|dropped|discarded|lying|crumpled|folded)\b")  # fmt: skip
#: Another name for something the engine draws standing where it belongs: a "hob" lay on the floor.
_SAME_AS = {"hob": "cooker", "stove": "cooker", "stovetop": "cooker", "cooktop": "cooker", "oven": "cooker", "bathtub": "bath", "bubble-bath": "bath", "tub-of-water": "bath", "couch": "sofa", "mattress": "bed", "bare-bed": "bed"}  # fmt: skip
#: What `says` already says.
_MARKS = re.compile(r"\b(?:tall(?:y|ies)|marks?|written|writing|words?|label\w*|numbers?|reads|says|letters?|screen|blank|wiped)\b")  # fmt: skip
_PENS = re.compile(r"\b(?:marker|pen|pencil|chalk|crayon|felt tip|sharpie|paintbrush|brush)\b")
_IN_WATER = {"bath", "shower", "hot-tub", "paddling-pool"}
_ON_THE_MOVE = {"walk", "run", "sneak", "march", "walk-sad", "crawl"}
_HOLLOW = re.compile(r"\b(?:pan|pot|wok|bowl|tray|saucepan|mug|cup|basket)\b")
#: Out of the picture on either side.
_OUT = (-330.0, 1410.0)
_NOTHING = {"", "none", "nothing", "no", "n-a", "empty", "floor", "ground"}


def _word(value: str) -> str:
    return "" if staging.key(value) in _NOTHING else value


def _cover(value: str) -> str:
    m = _COVERS.search(value.lower())
    return _COVER_COLOURS.get(m[0], DUVET) if m else DUVET


def _belongs(who: str, scene: dict[str, Any], row: dict[str, Any]) -> bool:
    """Whether the script has them in this scene: named among its people, or in its words."""

    there = {staging.key(n) for n in row.get("who") or []}
    if not there or who in there:
        return True
    talks = {staging.key(t.get("who")) for t in row.get("talk") or [] if not t.get("how")}
    names = {staging.key(p["name"]) for p in scene["people"]}
    if who in talks or not names & there:
        return True
    told = str(row.get("action") or "").lower()
    pronoun = {"her": r"\bshe\b|\bher\b", "him": r"\bhe\b|\bhim\b"}.get(who, rf"\b{re.escape(who.replace('-', ' '))}\b")  # fmt: skip
    return bool(re.search(pronoun, told))


def _already_there(p: dict[str, Any], to: str, sc: dict[str, Any]) -> bool:
    spots = {t["spot"] for t in sc["things"] if staging.key(t["name"]) == to}
    return staging.key(p["on"]) == to or p["spot"] in spots


_PART = re.compile(r"^(?:on |in |the )*(?P<who>.+?)(?:['’]?s?['’]?)[ -](?:left |right |open |raised )?(?P<part>shoulders?|heads?|hat|hands?|palm|fingers?|fingertip|arms?|knees?|lap)$")  # fmt: skip
_WHERE_ON = {"head": "head", "hat": "head", "hand": "hand", "palm": "hand", "finger": "hand", "fingertip": "hand"}  # fmt: skip
_GLOVE = re.compile(r"\b(?:gauntlet|(?<!oven )(?<!boxing )gloves?)\b")


def _glove_colour(*said: str) -> str:
    """Of the glove that is on somebody's hand: a gauntlet drawn as a thing of its own was a vase
    with fingers that he held by the stem."""

    for text in said:
        # Only what is said of the glove itself: "purple skin, golden gauntlet" had a purple one.
        for bit in re.split(r"[,;.]| and | with ", text.lower()):
            if m := _GLOVE.search(bit):
                words = ["gold" if w == "golden" else w for w in re.findall(r"[a-z]+", bit[: m.start()])]  # fmt: skip
                if hue := next((casting.COLOURS[w] for w in reversed(words) if w in casting.COLOURS), None):  # fmt: skip
                    return hue
    return "#e0a83a" if any("gauntlet" in t.lower() for t in said) else "#f4f1ea"


def _somebody_s(text: str, people: list[str]) -> tuple[str, str]:
    """("titan", "shoulder") from "titan's left shoulder". ("", "") when it is nobody's."""

    said = " ".join(str(text or "").lower().replace("-", " ").split())
    m = _PART.match(said)
    whose = staging.key(m["who"] if m else said)
    # "thanos' shoulder": the s is his own.
    who = next((n for n in people if n and whose in (n, f"the-{n}", *([n[:-1], f"the-{n[:-1]}"] if m and n.endswith("s") else []))), "")  # fmt: skip
    return (who, _WHERE_ON.get(m["part"].rstrip("s"), "shoulder") if m else "shoulder") if who else ("", "")  # fmt: skip


_LABEL = re.compile(r"\b(?:sign|label|tag|caption|name ?plate)\b")
#: Long enough to have seen what is about to go.
_WHOLE = 1.2


def _seen_whole_first(acts: list[dict[str, Any]], seconds: float) -> None:
    """What turns to dust in the first moment was never there, as far as a viewer can tell."""

    first = min((a["at"] for a in acts if a["does"] in ("crumble", "explode", "vanish")), default=_WHOLE)  # fmt: skip
    late = _WHOLE - first
    if late > 0 and max(a["at"] for a in acts) + late < seconds - 0.6:
        for a in acts:
            a["at"] = round(a["at"] + late, 2)


def _who_is_on_whom(
    sc: dict[str, Any],
    known: dict[str, dict[str, Any]],
    before: dict[str, tuple[str, str]],
    gloves: dict[str, str],
) -> dict[str, tuple[str, str]]:
    """Tiny Scott sat "on" a thing called "titan's shoulder". Nothing is called that, so he was a
    man of ordinary size on a stool next to him, and the joke of REEL_0063 was gone."""

    names = [staging.key(p["name"]) for p in sc["people"]]
    aboard: dict[str, tuple[str, str]] = {}
    for p in sc["people"]:
        who = staging.key(p["name"])
        others = [n for n in names if n != who]
        if p.get("size", "normal") == "normal" and _TINY.search((known.get(who) or {}).get("look") or ""):  # fmt: skip
            p["size"] = "tiny"
        p.setdefault("size", "normal")
        host, part = _somebody_s(p["on"], others)
        if not host and staging.key(p["on"]) not in ("", "none"):
            before.pop(who, None)  # said to be on the floor, or on something else: they got off
        if not host and p["size"] == "tiny" and not _word(p["on"]) and (last := before.get(who)) and last[0] in others:  # fmt: skip
            host, part = last  # still there: only this scene forgot to say so
        if host:
            p["on"] = ""
            if p["size"] == "tiny":
                aboard[who] = (host, part)
                # Things come in one size: the sign in a tiny hand hid the giant and him.
                p["holding"] = ""
    for t in list(sc["things"]):
        if _PART.match(t["name"].lower().replace("-", " ")) and _somebody_s(t["name"], names)[0]:
            sc["things"].remove(t)  # a shoulder is part of somebody
            continue
        host, part = _somebody_s(t["on"], names)
        if _ROOM.fullmatch(t["name"].strip().lower()) and "indoors" in str(sc.get("place") or "").lower():  # fmt: skip
            key = staging.key(t["name"])
            if not any(staging.key(q) == key for q in [*(a["to"] for a in sc["acts"]), *(p["on"] for p in sc["people"])]):  # fmt: skip
                sc["things"].remove(t)  # the room has walls already: another one stood in it
            continue
        if _GLOVE.search(t["name"].lower()):
            wearer = host or next((n for n in names if _GLOVE.search((known.get(n) or {}).get("look") or "")), "")  # fmt: skip
            if wearer and staging.key(t["on"]) in ("", "floor", "none") or host:
                gloves[wearer] = _glove_colour(f"{t['looks']} {t['name']}")
                sc["things"].remove(t)
            continue
        if not host:
            continue
        p = next(p for p in sc["people"] if staging.key(p["name"]) == host)
        if part == "hand" and not _word(p["holding"]):
            p["holding"] = t["name"]
        elif not _WORN.search(t["name"].lower()):
            sc["things"].remove(t)  # a label on a shoulder lay on the floor
    for p in sc["people"]:
        who, look = staging.key(p["name"]), (known.get(staging.key(p["name"])) or {}).get("look") or ""  # fmt: skip
        if _GLOVE.search(p["holding"].lower()):
            listed = next((t for t in sc["things"] if staging.key(t["name"]) == staging.key(p["holding"])), None)  # fmt: skip
            gloves[who] = _glove_colour(f"{(listed or {}).get('looks', '')} {p['holding']}", look)
            p["holding"] = ""
            if listed:
                sc["things"].remove(listed)
        elif _GLOVE.search(look) and who not in gloves:
            gloves[who] = _glove_colour(look)
    return aboard


def _what_is_in_it(sc: dict[str, Any]) -> None:
    """Food "on" a pan is what the pan looks like. As things of their own a whole onion and a heap
    of garlic hung over the pan somebody carried."""

    held = {staging.key(p["holding"]) for p in sc["people"] if _word(p["holding"])}
    listed = {staging.key(t["name"]): t for t in sc["things"]}
    for t in list(sc["things"]):
        on = staging.key(t["on"])
        if (
            not on
            or on == staging.key(t["name"])
            or t["says"]
            or not (on in held or _HOLLOW.search(on))
        ):
            continue
        if any(staging.key(p["holding"]) == staging.key(t["name"]) for p in sc["people"]):
            continue
        pan = listed.get(on)
        if pan is None:
            if on not in held:
                continue
            pan = {**t, "name": t["on"], "on": "floor", "looks": "", "now": ""}
            listed[on] = pan
            sc["things"].append(pan)
        inside = _word(t["looks"]) or t["name"]
        pan["looks"] = f"{pan['looks']}, and {inside}" if "with " in pan["looks"] else f"{pan['looks'] or t['on']} with {inside}"  # fmt: skip
        pan["now"] = pan["now"] or t["now"]
        sc["things"].remove(t)
        for s in sc["shots"]:
            if staging.key(s["on"]) == staging.key(t["name"]):
                s["on"] = pan["name"]
        for a in sc["acts"]:
            if staging.key(a["to"]) == staging.key(t["name"]):
                a["to"] = pan["name"]


_OPEN_DOOR = re.compile(
    r"(?<!front )(?<!house )\bdoors? (?:is |swung |wide |hanging |left )*open\b|\bopen (?:car |back |passenger )?door\b"
)
_DRIVING = re.compile(
    r"\bdriv(?:es|ing)\b|\bmotorway\b|\btraffic\b|\bmoving (?:car|van|taxi)\b|\bon the road\b|\btaxi\b"
)
#: What comes in a bag, a box or a packet: written on it, or nobody knows what was handed over.
_CONTENTS = re.compile(
    r"\b(?:(?P<a>(?:\w+ )?(?:food|flour|rice|sugar|coffee|tea|compost|cement|sand|pasta|crisps|litter|seeds?|salt|biscuits|treats|cereal|vitamins|plasters)) (?:bag|sack|box|packet|tin)|(?:bag|sack|box|packet|tin) of (?P<b>[\w ]{3,18}))$"
)
_BAGS = re.compile(
    r"\b(?!(?:shopping|carrier|paper|gift|tote|hand|school|sleeping|punch|tea)\b)[a-z]+[ -]bag\b|\b(?:bag|sack|packet) of\b"
)
#: Hugging the bag they hold is holding it, and a hug is drawn with a laugh: "speechless" was not.
_HAS_IT = {"pick-up", "take", "reach", "point", "catch", "hug"}
_NEEDS_ONE = {"open", "close", "press", "pick-up", "take", "put-down"}
_CAR_PARTS = re.compile(r"\b(?:seats?|doors?|windows?|windscreen|dashboard|steering wheel|wheel|mirror|bonnet|boot|car|house)\b")  # fmt: skip


def _whoever_talks(sc: dict[str, Any], row: dict[str, Any]) -> None:
    """Somebody who says a line out loud is in the picture. "Why's my dog having a sausage?" came
    from nowhere while a man held one. Whoever is far off (`how`), or on the phone and so not among
    the scene's people, stays out of it."""

    there = {staging.key(n) for n in row.get("who") or []}
    here = {staging.key(p["name"]) for p in sc["people"]}
    for t in row.get("talk") or []:
        who = staging.key(t.get("who"))
        if who not in there or t.get("how") or who in here or not here:
            continue
        taken = {p["spot"] for p in sc["people"]}
        spot = next((s for s in ("left", "right", "far-left", "far-right", "centre") if s not in taken), "left")  # fmt: skip
        sc["people"].append({"name": t["who"], "spot": spot, "pose": "standing", "on": "", "wrapped_in": "", "holding": "", "wearing": "", "feeling": "neutral", "asleep": False})  # fmt: skip
        here.add(who)


def _say_what_is_in_it(sc: dict[str, Any]) -> None:
    """DOG FOOD on the bag of dog food. Without a word on it, it was "a yellow box"."""

    listed = {staging.key(t["name"]): t for t in sc["things"]}
    for name in [t["name"] for t in sc["things"]] + [p["holding"] for p in sc["people"]]:
        m = _CONTENTS.search(name.lower())
        if not m:
            continue
        t = listed.get(staging.key(name))
        if t is None:
            t = {"name": name, "spot": "centre", "on": "", "looks": "", "says": "", "now": ""}
            sc["things"].append(t)
            listed[staging.key(name)] = t
        t["says"] = t["says"] or (m["a"] or m["b"]).upper()


def _in_the_car(sc: dict[str, Any], row: dict[str, Any]) -> None:
    """The car is drawn with its seats, doors, windows and wheel. Listed as things as well, a house
    door stood beside the driver. The one at the wheel sits where the wheel is, a passenger beside
    them, and whoever stands is outside, at the window."""

    if staging.place_name(sc["place"].partition(":")[0]) not in (
        "car",
        "moving-car",
        "car-open-door",
    ):
        return
    told = f"{row.get('setting') or ''} {row.get('action') or ''}".lower()
    doors = [
        t for t in sc["things"] if "door" in t["name"].lower() and "front" not in t["name"].lower()
    ]
    if any("open" in f"{t['name']} {t['looks']} {t['now']}".lower() for t in doors) or _OPEN_DOOR.search(told):  # fmt: skip
        # Getting out is only seen when there is a way out.
        sc["place"] = "car-open-door"
    elif _DRIVING.search(told) and "parked" not in told:
        sc["place"] = "moving-car"
    inside = [p for p in sc["people"] if p["pose"] != "standing"]
    drives = next((p for p in inside if "driv" in f"{p['name']} {p['on']}".lower()), None) or next((p for p in inside if "front" in p["on"].lower()), None)  # fmt: skip
    drives = drives or next(iter(inside), None)
    for p in inside:
        p["spot"], p["on"], p["pose"] = "left" if p is drives else "710", "", "sitting"
    for p in sc["people"]:
        if p["pose"] == "standing":
            p["spot"], p["on"] = "1010", ""
    loose = [t for t in sc["things"] if not _CAR_PARTS.search(t["name"].lower())]
    held = {staging.key(p["holding"]) for p in sc["people"]}
    for t in loose:
        # A laptop "on the steering wheel" is on somebody's knees.
        by = next((p for p in inside if not _word(p["holding"])), None)
        if staging.key(t["name"]) not in held and by:
            by["holding"] = t["name"]
    sc["things"] = [t for t in loose if any(staging.key(p["holding"]) == staging.key(t["name"]) for p in sc["people"])]  # fmt: skip


_FOR_ONE = {"chair", "office-chair", "armchair", "stool", "car-seat"}


def _a_chair_each(sc: dict[str, Any]) -> None:
    """Two people across a table are both "on: chair". One chair was put there for the two of them,
    and they stood inside each other."""

    taken: dict[str, str] = {}
    for p in sc["people"]:
        seat = staging.key(p["on"])
        if staging.thing_name(seat) not in _FOR_ONE:
            continue
        if seat not in taken:
            taken[seat] = p["name"]
            continue
        first = next((t for t in sc["things"] if staging.key(t["name"]) == seat), None)
        n = sum(k.endswith(f"-{seat}") for k in taken)
        p["on"] = f"{('second', 'third', 'fourth')[min(n, 2)]}-{seat}"
        taken[p["on"]] = p["name"]
        listed = {staging.key(t["name"]) for t in sc["things"]}
        blank = {"name": "", "spot": "", "on": "floor", "says": "", "looks": "", "now": ""}
        if first is None:
            owner = next(q for q in sc["people"] if q["name"] == taken[seat])
            sc["things"].append(blank | {"name": seat, "spot": owner["spot"]})
        if p["on"] not in listed:
            sc["things"].append((first or blank) | {"name": p["on"], "spot": p["spot"]})


def _still_in_it(scenes: list[dict[str, Any]], script: list[dict[str, Any]]) -> None:
    """Whoever sits in a bath is in it for as long as we are in that room. Left out of the one
    scene that looks at somebody else, he was gone from it, and back in the next."""

    def key(sc: dict[str, Any]) -> tuple[str, str, bool]:
        return staging.key(sc["place"]), sc["time"], sc["recording"]

    for i, sc in enumerate(scenes):
        row = script[sc["beat"]] if 0 <= sc["beat"] < len(script) else {}
        taken = {staging.key(p["on"]) for p in sc["people"]}
        names = {staging.key(p["name"]) for p in sc["people"]}
        for near in [scenes[j] for j in (i - 1, i + 1) if 0 <= j < len(scenes)]:
            if key(near) != key(sc):
                continue
            for p in near["people"]:
                on, who = staging.key(p["on"]), staging.key(p["name"])
                if on not in _IN_WATER | _BEDS or on in taken or who in names:
                    continue
                if re.search(
                    r"\bempty\b|\bgone\b|\bleaves\b", str(row.get("action") or "").lower()
                ):
                    continue
                if not any(staging.key(t["name"]) == on for t in sc["things"]):
                    continue
                sc["people"].append({**p, "stays": True})
                taken.add(on)
                names.add(who)


def _still_on_them(scenes: list[dict[str, Any]], known: dict[str, dict[str, Any]]) -> None:
    """Tiny, and on somebody before and after this scene: they are on them now as well."""

    def riders(sc: dict[str, Any]) -> dict[str, tuple[dict[str, Any], str]]:
        names = [staging.key(p["name"]) for p in sc["people"]]
        out = {}
        for p in sc["people"]:
            who = staging.key(p["name"])
            tiny = p.get("size") == "tiny" or _TINY.search((known.get(who) or {}).get("look") or "")
            if tiny and (host := _somebody_s(p["on"], [n for n in names if n != who])[0]):
                out[who] = (p, host)
        return out

    for i in range(1, len(scenes) - 1):
        sc, last, then = scenes[i], riders(scenes[i - 1]), riders(scenes[i + 1])
        names = {staging.key(p["name"]) for p in sc["people"]}
        for who, (p, host) in last.items():
            if who in then and then[who][1] == host and host in names and who not in names:
                sc["people"].append({**p, "stays": True})


def _as_the_script_has_it(seen: list[str]) -> dict[str, str]:
    """{"shield": "round-shield"} from "round vibranium shield": the kind the script asks for, where
    the library has one of its own. The plan only says "shield", and got a knight's."""

    kinds = {}
    for words in (staging.key(text).split("-") for text in seen):
        for word in set(words[:-1]) - {"empty", "bare", "broken", "open"}:  # not from the start
            if (own := f"{word}-{words[-1]}") in staging.THINGS and words[-1] in staging.THINGS:
                kinds |= {words[-1]: own, "-".join(words): own}
    return kinds


def to_board(
    form: dict[str, Any],
    script: list[dict[str, Any]] | None = None,
    seen: list[str] | None = None,
) -> dict[str, Any]:
    """The storyboard (design.Board) a filled-in form describes. `seen` is what the script says
    a viewer must see to know the subject."""

    script = script or []
    kinds = _as_the_script_has_it(seen or [])
    cast = []
    for m in form.get("cast") or []:
        p = {"id": m["name"]} | {k: m[k] for k in ("look", "skin", "hair", "hair_color", "outfit", "top_color", "thing", "back") if _word(m.get(k) or "")}  # fmt: skip
        if _word(m.get("animal") or ""):
            p = {"id": m["name"], "species": m["animal"]} | (
                {"back": p["back"]} if "back" in p else {}
            )
        cast.append(p)
    known = {staging.key(p["id"]): p for p in cast}
    for p in (p for sc in form.get("scenes") or [] for p in sc["people"]):
        # Left off the cast list, "her" was drawn as an object of that name.
        if (k := staging.key(p["name"])) and k not in known:
            known[k] = {"id": p["name"]}
            cast.append(known[k])
    draw: dict[str, str] = {}
    looks: dict[tuple[str, str], str] = {}
    scenes: list[dict[str, Any]] = []
    before: dict[str, Any] | None = None

    def named(name: str, look: str) -> str:
        """The thing's own name for how it looks here: "pan", and "pan-2" once it is burnt."""
        base = staging.key(name)
        if _DUST.search(base):
            # Rising, hanging or settling, it is one heap that stays put. A "dust cloud" was a white
            # rain cloud, and then four different rocks.
            draw.setdefault("dust-pile", "a low, soft heap of dust with a flat bottom")
            return "dust-pile"
        if not look and _BAGS.search(name.lower()) and not any(b == base for b, _ in looks):
            # A bin bag and a bag of dog food were both a shopping bag.
            look = name
        if not look:
            # Ordinary again, or not said again: the way it looked last.
            # Never seen before, it is ordinary: a laptop that cracks later was cracked from the start.
            last = next((v for (b, _), v in reversed(looks.items()) if b == base), "")
            return last or looks.setdefault((base, ""), base)
        if (base, "") in looks and staging.thing_name(base) and not propmaker.changed(look):
            # The shield he held all along, put down: described afresh, it came back another colour.
            return looks[(base, "")]
        if (base, look.lower()) not in looks:
            n = sum(1 for b, _ in looks if b == base)
            looks[(base, look.lower())] = own = base if not n else f"{base}-{n + 1}"
            draw[own] = look if base.split("-")[-1] in look.lower() else f"{name}, {look}"
        return looks[(base, look.lower())]

    told = copy.deepcopy(form.get("scenes") or [])
    for sc in told if kinds else ():
        for row, at in [(t, k) for t in sc["things"] for k in ("name", "on")] + [
            (p, "holding") for p in sc["people"]
        ] + [(a, "to") for a in sc["acts"]]:  # fmt: skip
            row[at] = kinds.get(staging.key(row[at]), row[at])
    for sc in told:
        # "Lifts a corner of the duvet" he is wrapped in: it is his, not a sheet in her hand.
        if any(_word(p["wrapped_in"]) for p in sc["people"]):
            for p in sc["people"]:
                if _COVERS.search(p["holding"].lower()):
                    p["holding"] = ""
    for sc in told:
        for t in sc["things"]:
            t["name"] = _SAME_AS.get(staging.key(t["name"]), t["name"])
            t["on"] = _SAME_AS.get(staging.key(t["on"]), t["on"])
            plain = staging.thing_name(staging.key(t["name"])) or ""
            if plain in _IN_WATER | _BEDS or (t["says"] and _MARKS.search(t["looks"].lower())):
                # Somebody gets into it: drawn again from words, it had no room for them.
                t["looks"] = ""
        for p in sc["people"]:
            p["on"] = _SAME_AS.get(staging.key(p["on"]), p["on"])
        row = script[sc["beat"]] if 0 <= sc["beat"] < len(script) else {}
        _what_is_in_it(sc)
        _whoever_talks(sc, row)
        _in_the_car(sc, row)
        _say_what_is_in_it(sc)
        _a_chair_each(sc)
    _still_in_it(told, script)
    _still_on_them(told, known)
    carried: dict[str, tuple[str, str]] = {}
    gloves: dict[str, str] = {}  # once on, it stays on
    limp: set[str] = set()
    for i, sc in enumerate(told):
        row = script[sc["beat"]] if 0 <= sc.get("beat", i) < len(script) else {}
        limp = _limp(sc, row, limp)
        people = [p for p in sc["people"] if staging.key(p["name"]) and (p.get("stays") or _belongs(staging.key(p["name"]), sc, row))]  # fmt: skip
        aboard = _who_is_on_whom(sc | {"people": people}, known, carried, gloves)
        _seen_whole_first(sc["acts"], float(row.get("seconds") or 0))
        carried |= aboard
        crowd = {staging.key(p["name"]) for p in people}
        ids: dict[str, str] = {}
        here: list[dict[str, Any]] = []
        acts: list[dict[str, Any]] = []
        for t in sc["things"]:
            own = staging.key(t["name"])
            if not own or own in crowd or (own in known and own not in ids and not known[own].get("thing")):  # fmt: skip
                continue
            if _COVERS.search(t["name"].lower()) and any(p["wrapped_in"] for p in people):
                continue  # it is round somebody
            put = staging.key(t["on"])  # a helmet on a table is another helmet, or it's been taken off
            apart = put not in ("", "floor", *crowd) or _OFF.search(f"{t['name']} {t['looks']}".lower())
            if not apart and (worn := _WORN.search(t["name"].lower())) and any(
                worn[0] in (known.get(staging.key(p["name"]), {}).get("look") or "").lower()
                for p in people
            ):
                continue  # it is on their back, not a second one on the floor
            ids[own] = named(t["name"], _word(t["looks"]))
        for p in people:
            if _word(p["holding"]):
                ids.setdefault(staging.key(p["holding"]), named(p["holding"], ""))
        for t in sc["things"]:
            own = staging.key(t["name"])
            if own not in ids or any(staging.key(p["holding"]) == own for p in people):
                continue
            on = staging.key(t["on"])
            if not scenes and on == "wall" and t["says"] and _word(form.get("title") or "") and _LABEL.search(t["name"].lower()):  # fmt: skip
                continue  # it hung half behind the title
            if on in crowd or on in ("", "wall") and _STANDS.search(t["name"].lower()):
                on = "floor"
            it: dict[str, Any] = {"id": ids[own], "name": ids[own], "at": t["spot"], "where": ids.get(on, on) or "floor"}  # fmt: skip
            if t["says"]:
                it["says"] = t["says"]
            if on == "wall" and staging.thing_name(own) == "sign":
                it["thing"] = "poster"  # the other one stands on a post, which hung in mid-air
            if own in _BEDS or staging.thing_name(own) in _BEDS:
                covered = [p for p in people if staging.key(p["on"]) == own and p["wrapped_in"]]
                it |= (
                    {"colors": [_cover(covered[0]["wrapped_in"])]}
                    if covered
                    else {"name": "bare-bed", "thing": "bare-bed"}
                )
            here.append(it)
            if t["now"]:
                acts.append({"at": -1, "who": ids[own], "do": _STATE[t["now"]]})
        for p in people:
            who = staging.key(p["name"])
            it = {"id": p["name"], "name": p["name"], "at": p["spot"], "feeling": "asleep" if p["asleep"] else p["feeling"]}  # fmt: skip
            on = staging.key(_word(p["on"]))
            seat = ids.get(on) or next((ids[n] for n in ids if on and (n == on or on.endswith(f"-{n}") or n.endswith(f"-{on}"))), on)  # fmt: skip
            up = aboard.get(who)
            if up:
                it["aboard"] = {"on": next(q["name"] for q in people if staging.key(q["name"]) == up[0]), "part": up[1]}  # fmt: skip
            if who in gloves:
                it["glove"] = gloves[who]
            if p["size"] != "normal":
                it["tall"] = BUILDS[p["size"]]
            if on and seat == on and on not in ids and on not in ("stairs", "wall"):
                # Sat on something nobody listed.
                ids[on] = on
                here.append({"id": on, "name": on, "at": p["spot"], "where": "floor"})
            if p["size"] == "tiny" and seat and not up:
                it["aboard"], seat = {"on": seat}, ""  # on the table, not at it
            if seat:
                it["where"] = seat
            shared = seat and staging.thing_name(seat) not in _BEDS and sum(staging.key(q["on"]) == on for q in people) > 1  # fmt: skip
            # Two people do not lie along one sofa: they sit in it side by side, eyes shut or not.
            uncovered = shared or staging.thing_name(seat) in _BEDS and not _word(p["wrapped_in"])
            if staging.thing_name(seat) in _IN_WATER and not _word(p["wearing"]):
                it["bathing"] = True
            beast = staging.creature_name(known.get(who, {}).get("species")) is not None
            if beast and p["pose"] != "standing":
                # A dog flat out on the doormat was drawn on its feet.
                acts.append({"at": -1, "who": p["name"], "do": "sit" if p["pose"] == "sitting" else "sleep" if p["asleep"] else "flop" if who in limp else "lie", "feeling": it["feeling"]})  # fmt: skip
            elif p["pose"] != "standing":
                # Down beside the dog, with nothing to sit on: a stool was found for them.
                down = not seat and p["pose"] == "sitting" and any(staging.creature_name(known.get(staging.key(q["name"]), {}).get("species")) and q["pose"] != "standing" for q in people)  # fmt: skip
                acts.append({"at": -1, "who": p["name"], "do": "kneel" if down else "sit" if p["pose"] == "sitting" or uncovered else "sleep" if p["asleep"] else "lie", "feeling": it["feeling"]} | ({"target": seat} if seat else {}))  # fmt: skip
                if not seat and p["pose"] == "lying":
                    it["where"] = "floor"
            if _word(p["wrapped_in"]) and staging.thing_name(seat) not in _BEDS:
                it["wrap"] = _cover(p["wrapped_in"])
            writes = any(staging.key(a["who"]) == who and a["does"] in ("write", "paint") for a in sc["acts"])  # fmt: skip
            if _word(p["holding"]) and not (writes and _PENS.search(p["holding"].lower())):
                it["holding"] = ids[staging.key(p["holding"])]
                if t := next((t for t in sc["things"] if staging.key(t["name"]) == staging.key(p["holding"]) and t["says"]), None):  # fmt: skip
                    # What is written on it can only be seen on a thing of its own.
                    it.pop("holding")
                    here.append({"id": ids[staging.key(t["name"])], "name": ids[staging.key(t["name"])], "where": f"hand of {who}", "says": t["says"]})  # fmt: skip
            if _word(p["wearing"]) and not _COVERS.search(p["wearing"].lower()):
                it["wears"] = p["wearing"]
            here.append(it)
        shown = crowd | set(ids) | set(ids.values())
        for a in sc["acts"]:
            who, to = staging.key(a["who"]), staging.key(a["to"])
            p = next((p for p in people if staging.key(p["name"]) == who), None)
            if who not in shown or (p and (a["does"] in _ALREADY[p["pose"]])):
                continue
            has = staging.key(_word(p["holding"])) if p else ""
            if has and to == has and a["does"] in _HAS_IT or a["does"] in _NEEDS_ONE and not to:
                # Picking up what is already in their hand sent them across the room for it.
                continue
            out: dict[str, Any] = {"at": max(0.0, a["at"]), "who": a["who"] if p else ids.get(who, who), "do": a["does"]}  # fmt: skip
            out["feeling"] = "asleep" if p and p["asleep"] else a["feeling"]
            if to in SPOTS:
                out["to"] = to
            elif p and a["does"] in _ON_THE_MOVE and to in ids and _already_there(p, to, sc):
                # Up the stairs they stand on, through the door they are at: out of the picture.
                out["to"] = _OUT[0] if "left" in p["spot"] else _OUT[1]
            elif to and (to in shown or to == "camera"):
                out["target"] = next((q["name"] for q in people if staging.key(q["name"]) == to), ids.get(to, to))  # fmt: skip
            elif p and a["does"] in _ON_THE_MOVE:
                # Off to somewhere that is not in the picture: out of it.
                out["to"] = _OUT[0] if "left" in p["spot"] else _OUT[1]
            acts.append(out)
        shots = [{"at": s["at"], "size": s["size"], "on": ids.get(staging.key(s["on"]), staging.key(s["on"]) or "all")} for s in sc["shots"]]  # fmt: skip
        for a in acts:
            # Nobody looks away while somebody walks out: "he takes the duvet and goes" was a close-up
            # of her face.
            if a["do"] in _ON_THE_MOVE and a.get("to") in _OUT:
                for q in shots:
                    if a["at"] - 0.3 < q["at"] < a["at"] + 2.2 and q["on"] not in ("all", staging.key(a["who"])):  # fmt: skip
                        q["at"] = round(a["at"] + 2.2, 2)
            if a["do"] in ("crumble", "explode"):
                # Nor cuts to a face while the room turns to dust.
                for q in shots:
                    if a["at"] - 0.3 < q["at"] < a["at"] + 0.9 and q["size"] != "full":  # fmt: skip
                        q["at"] = round(a["at"] + 0.9, 2)
        place, _, _made = sc["place"].partition(":")
        board: dict[str, Any] = {"beat": sc["beat"], "place": sc["place"], "time": sc["time"], "footage": sc["recording"], "here": here, "acts": acts, "shots": shots}  # fmt: skip
        if (
            before is not None
            and (staging.key(place), sc["time"], sc["recording"]) == before["key"]
        ):
            # The same room a moment later, with everybody said again from scratch.
            board |= {"same": True, "gone": before["names"], "place": before["place"]}
        before = {
            "key": (staging.key(place), sc["time"], sc["recording"]),
            "names": [staging.key(it["id"]) for it in here],
            "place": board["place"],
        }
        scenes.append(board)
    if scenes and _word(form.get("title") or ""):
        scenes[0]["layers"] = [{"kind": "text", "text": form["title"].upper(), "font": "anton", "size": 120 if len(form["title"]) <= 22 else 92, "x": 80, "y": 250, "w": 850, "align": "center", "plate": "box", "effect": "none", "delay": 0}]  # fmt: skip
    return {"direction": form["direction"], "cast": cast, "draw": [f"{k}: {v}" for k, v in draw.items()], "scenes": scenes}  # fmt: skip
