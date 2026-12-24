"""The storyboard: how an animation reel is written down before it is drawn.

The art director used to place every figure by hand in pixels, scene by scene, and Mahi saw
the result: people pointing at blank squares, the same person in the same room, faces under
words. Here it says what a director says. Who is in this reel (once), and for every scene:
where, who, which things, who does what to what and when, and what the camera is on. The
renderer (packages/reel-templates/src/designed/toon) does the rest: puts things on tables,
walks people to them, moves the hands, and frames the shot clear of the words.

``compile_board`` turns a storyboard into the scene document every other step already reads.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, WithJsonSchema
from pydantic.json_schema import SkipJsonSchema

from content_lab_factory.reels import casting, colour, shorthand, staging

SHOT_SIZES = ["wide", "full", "medium", "close", "extreme"]
SHOT_MOVES = ["still", "drift", "push", "pull", "follow", "handheld", "shake", "rise", "sink", "tilt", "pan"]  # fmt: skip
SHOT_ENTERS = ["cut", "glide", "snap", "whip"]
THING_MOVES = ["on", "off", "open", "close", "slide", "fly", "fall", "shake", "bounce", "spin", "grow", "shrink", "vanish", "appear", "land", "arrive", "drive", "roll"]  # fmt: skip
AGES = ["kid", "adult", "old"]
BEARDS = ["none", "stubble", "beard", "moustache", "goatee"]
SPOTS = {"far-left": 150, "left": 320, "centre": 540, "center": 540, "middle": 540, "right": 760, "far-right": 930}  # fmt: skip


class _Loose(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class Person(_Loose):
    """Someone in this reel. Written once, so they look the same in every scene."""

    id: str = Field(description="short name used everywhere else, e.g. 'mum'")
    look: SkipJsonSchema[str | None] = None  # "old, grey bun, mustard cardigan" (casting.py)
    back: SkipJsonSchema[str | None] = None  # somebody this page drew before (ensemble.py)
    age: str | None = Field(default=None, description="kid | adult | old")
    build: str | None = None
    skin: str | None = Field(default=None, description="hex skin tone")
    hair: str | None = None
    hair_color: str | None = None
    top_color: str | None = None
    bottom_color: str | None = None
    shoe_color: str | None = None
    outfit: str | None = None
    accessory: str | None = None
    beard: str | None = None
    species: str | None = Field(
        default=None, description="for an animal or creature in the cast: cat, owl, robot..."
    )
    color: str | None = Field(default=None, description="an animal's main colour")
    accent: str | None = Field(default=None, description="an animal's second colour")
    thing: str | None = Field(
        default=None, description="for a thing that is somebody (a shelf, a mug): what it is"
    )
    svg: str | None = Field(default=None, description="your own drawing of it, inside a w by h box")
    w: float | None = None
    h: float | None = None
    face: list[float] | None = Field(
        default=None, description="with svg: x, y and width of the plain spot its face goes on"
    )
    colors: list[str] | None = None
    says: str | None = Field(default=None, description="words written on the thing")
    size: float | None = None


class Present(_Loose):
    id: str
    where: str | None = Field(
        default=None, description="for a living thing: floor | wall | id of what it stands on"
    )
    at: str | float | None = Field(default=None, description="far-left..far-right, or x in px")
    facing: str | None = None
    holding: str | None = Field(default=None, description="a thing in their hand from the start")


class Act(_Loose):
    at: float = 0
    who: str | None = None
    do: str = "idle"
    feeling: str | None = None
    target: str | None = Field(default=None, description="id of the thing or person it is done to")
    to: str | float | None = Field(default=None, description="walk/run: where to")


class ThingMove(_Loose):
    at: float = 0
    do: str = "shake"
    x: float | None = None
    y: float | None = None
    seconds: float | None = None


class Thing(_Loose):
    id: str | None = None
    thing: str = Field(description="what it is; any name when `svg` draws it")
    where: str | None = Field(
        default=None, description="floor | wall | air | front | hand of <person> | id of a thing"
    )
    at: str | float | None = None
    size: float | None = Field(default=None, description="1 = natural size beside a person")
    colors: list[str] | None = None
    says: str | None = Field(
        default=None, description="words written on it; with `many`, one for each, split by |"
    )
    many: int | None = Field(default=None, description="this many of it: a wall or a pile of them")
    on: bool | None = None
    moves: list[ThingMove] | None = None
    svg: str | None = Field(default=None, description="your own drawing, inside a w by h box")
    w: float | None = None
    h: float | None = None


class Animal(_Loose):
    id: str | None = None
    species: str | None = Field(default=None, description="cat, owl, robot... (not needed for one in `cast`)")  # fmt: skip
    where: str | None = Field(
        default=None,
        description="floor | air | id of a thing it is on | in <thing> | arms of <person>",
    )
    at: str | float | None = None
    size: float | None = None
    holding: str | None = Field(default=None, description="a thing in its mouth or arms from the start")  # fmt: skip
    color: str | None = None
    accent: str | None = None
    facing: str | None = None
    feeling: str | None = None


class Shot(_Loose):
    at: float = 0
    size: str | None = None
    on: str | None = Field(
        default=None, description="id of a person, animal or thing, 'both' or 'all'"
    )
    move: str | None = None
    enter: str | None = None


class Weather(_Loose):
    kind: str
    intensity: float | None = None
    color: str | None = None


class Here(_Loose):
    """Anyone or anything in a scene, from one line (shorthand.py) or an old-style object."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)
    id: str | None = None
    name: str | None = None


def _lines(read: Any) -> BeforeValidator:
    """A list of the director's lines, read one by one; a line nobody can read is left out."""

    def parse(value: Any) -> list[Any]:
        found: list[Any] = []
        for line in value if isinstance(value, list) else [value] if value else []:
            got = read(line) if isinstance(line, str | dict) else None
            found += got if isinstance(got, list) else [got] if got else []
        return found

    return BeforeValidator(parse)


_TEXTS = {"type": "array", "items": {"type": "string"}}
HereLines = Annotated[list[Here], _lines(shorthand.there), WithJsonSchema(_TEXTS)]
ActLines = Annotated[list[Act], _lines(shorthand.act), WithJsonSchema(_TEXTS)]
ShotLines = Annotated[
    list[Shot],
    _lines(lambda line: shorthand.shot(line, SHOT_SIZES, SHOT_MOVES, SHOT_ENTERS)),
    WithJsonSchema(_TEXTS),
]
AirLines = Annotated[list[Weather], _lines(shorthand.air), WithJsonSchema(_TEXTS)]


# ---- what the director is told -----------------------------------------------------------

SYSTEM = """You direct short vertical cartoons (1080x1920) that stop a thumb. You get a \
finished script (never rewrite it) and stage it: who is there, where, which things, who does \
what to what, and what the camera is on. A drawing engine performs your storyboard with \
fully jointed characters, real hands, faces that act, 80 animals and creatures, 40 places and \
any object you can name, so think like the director of a sharp animated short, not like a \
slide designer.

What makes a scene work:
- DRAW WHAT IS SAID. Every object, action and result the line depends on is on screen while \
it is said. If she peels a note off the wall, there is a note on the wall that says its words, \
she does `peel > note`, and it is gone from the wall afterwards. If the point hinges on what a \
phone, note, sign or list says, it `says` those words.
- ACTING. Something happens every second or so, 3 to 6 acts in a scene: somebody does \
something, somebody reacts. Give the act a target (`> mug`) so hands touch the real thing; people \
walk there by themselves. Everyone in the scene has something to do. A person standing in a room \
is not a scene.
- ANYTHING CAN BE SOMEBODY. When a thing tells the story or the story is about it (a shelf, a \
sock, a receipt), put it in `cast` with `thing`: it gets a face, arms and legs and acts like \
anyone else, next to people and animals. It wants something, does things and is surprised; it \
does not only talk.
- THINGS COME AND GO WHEN THE WORDS SAY SO. "Then a spider" means no spider before that word: \
`2.7 spider arrive`, `1.5 paint land`, `3 mum leave`. What happened stays happened: a scene in the \
same place is `same`, and starts how the last one ended.
- WHO SPEAKS. The voice is a narrator over the picture, so nobody's lips move unless they \
`talk`, `shout` or `whisper`; then the mouth says the words being heard. Use it when the \
words are theirs. If the script is one person telling us something ("I", "you"), they can say \
it to us: `talk > camera`, mixed with things they do and pick up while talking.
- CAMERA. A new shot every 1.2 to 2.2 seconds, cut on what happens: wide or full to see \
where we are and the whole body, medium for hands at work, close or extreme for a face or a \
small thing. Never the same size twice running. Leave `shots` out and it is cut for you.
- THE FIRST FRAME is the thumbnail: the subject itself, big, already mid-action at 0 \
seconds, with something slightly wrong or surprising to look at. The first act at 0 is the thing \
being done, never `idle` or waiting, and it changes something we can see within a second (it slips, \
opens, falls, gets a reaction). An object that leads the reel moves too, or somebody is at it.
- THE LAST FRAME flows back into the first: something is still happening in it when it ends (a \
look, a hand on its way, a thing still rolling), never an empty room or somebody standing still.
- RANGE. Let the script pick the place, hour, weather and people, and move somewhere new when it \
does: a lone person in a dim room is one choice out of thousands. Use cartoon licence: \
things grow, fly, drive, talk back, pile up to the ceiling; imagined scenes on the moon or \
under the sea; crowds of three; a cat as the lead; an object as the hero.
- WORDS. What the narrator says appears by itself as captions low on the screen. Add your \
own words (`layers`) only when they earn their place: a short title, a price, a label, a \
timestamp. They live in the top third.
- Original drawings only: no brands, logos, real people or existing characters."""


def _names(names: list[str]) -> str:
    return ", ".join(names)


def catalogue(*, atmospheres: list[str], hair: list[str], outfits: list[str], accessories: list[str], builds: list[str],
              transitions: list[str]) -> str:  # fmt: skip
    surfaces = [t for t in staging.THINGS if staging.THINGS[t].get("holds") and t != "empty-shelf"]
    return "\n".join(
        [
            (
                "HOW YOU WRITE A SCENE: one short line for each thing.\n"
                "`here`, who and what is in it: `[id: ]name [on|in where] [@spot] [holding thing] "
                "[says 'words'] [#hex colours] [x1.4 size] [*40 of them]`. Where: floor, wall, air, front "
                "(the desk in front), hand of <person>, arms of <person>, or whatever it is on or in. Spots: "
                "far-left, left, centre, right, far-right. With *40, `says 'one | two | three'` gives each its words.\n"
                "`acts`, who does what, when: `seconds who does [> target] [to spot] (feeling)`. Two at once: "
                "`2 ada+ben high-five`.\n"
                "`shots`: `seconds size on-whom [move] [enter]`; on = an id, both, all or place.\n"
                "`same: true` = the scene before, a moment later: everyone and everything is where they were "
                "left. Then list in `here` only what is new or different, and in `gone` what has gone."
            ),
            f"PLACES (`place`; each has its own furniture): {_names(staging.PLACES)}",
            f"`time`: {_names(list(staging.TIMES))} (windows, sky and light follow it)",
            (
                "THINGS: any object by its plain name, from a stapler, a spirit level or a croissant to a "
                "lighthouse or a volcano. Never leave one out because it might not exist. When one must look a "
                "particular way, name it in `draw` ('potato trophy: a gold cup shaped like a potato'). "
                f"Things can stand on: {_names(surfaces)}, and on any thing in the cast that is flat on top."
            ),
            f"What a thing can do by itself, in `acts`: {_names(THING_MOVES)}.",
            f"What people, and things in the cast, can do: {_names(staging.ACTIONS)}, arrive, leave.",
            (
                "With a target: pick-up, take, peel, press, open, knock, push, pull, put-down (> "
                "where), throw (> at what), give (> person), read, write, point, stir, "
                "chop, sit, carry. Without: walk/run go `to` a spot. press on a lamp turns it off (or on) "
                "and the room goes dark."
            ),
            f"FEELINGS: {_names(staging.FEELINGS)}.",
            (
                f"PEOPLE in `cast`: hair {_names(hair)}; outfit {_names(outfits)}; accessory {_names(accessories)}; "
                f"build {_names(builds)}; age {_names(AGES)}; beard {_names(BEARDS)}; skin = a hex skin tone; or all in words: "
                "`look`: 'old, grey bun, mustard cardigan, glasses'. "
                "A thing in `cast` has `thing` and `colors`, and `accessory` if it wears one."
            ),
            (
                f"ANIMALS and creatures: {_names(list(staging.CREATURES))}; other breeds and "
                "kinds become the nearest one. One that leads goes in `cast` with `species`, `color` and "
                f"`accent`. They can: {_names(staging.CREATURE_ACTIONS)}; with a target they go to it (push a "
                "mug off the table, jump on the sofa, take the sandwich, fetch the ball and bring it back, drop it, chase "
                "someone, stare at someone). People can pet, hug, pick up, "
                "feed and give things to them."
            ),
            f"SHOTS: size {_names(SHOT_SIZES)}; move {_names(SHOT_MOVES)}; enter {_names(SHOT_ENTERS)}.",
            f"WEATHER and air (`weather`, e.g. 'rain 0.6'): {_names(atmospheres)}.",
            f"TRANSITIONS into a scene: {_names(transitions)} (mostly cut).",
            "`front`: desk, table or counter in front of someone who sits behind it.",
        ]
    )


EXAMPLE = """How two scenes read (another reel, never copy it):
"cast": [{"id": "sock", "thing": "sock", "colors": ["#e4572e"]},
         {"id": "nan", "age": "old", "hair": "bun", "hair_color": "#d5cfe0", "skin": "#e8b48c", "outfit": "sweater", "top_color": "#5cb8b0"}],
"scenes": [
 {"beat": 0, "place": "bathroom", "time": "night",
  "here": ["washing machine on floor @right", "sock on washing machine", "basket: laundry basket on floor @left"],
  "acts": ["0 sock look-around (worried)", "1.0 sock talk > camera (sad)", "2.2 sock point > basket", "2.9 basket shake", "3.1 sock shock (surprised)"],
  "shots": ["0 close sock push", "1.0 medium sock", "2.2 full all", "3.1 extreme sock snap"]},
 {"beat": 1, "same": true, "time": "dawn",
  "here": ["nan @left", "poster: note on wall says 'MISSING: one sock'"],
  "acts": ["0 nan arrive (tired)", "1.4 nan pick-up > basket", "1.6 sock wave > nan (excited)", "2.8 nan leave", "3.0 sock collapse (sad)"],
  "shots": ["0 full all", "1.4 medium nan", "2.0 close sock", "2.8 wide place"]}]"""


# ---- from a storyboard to a scene document -----------------------------------------------


def _x(at: Any, fallback: float) -> float:
    if isinstance(at, int | float) and not isinstance(at, bool):
        return float(at) if abs(at) > 1 else float(at) * 1080
    name = staging.key(at)
    if name in SPOTS:
        return float(SPOTS[name])
    m = re.search(r"-?\d+(?:\.\d+)?", str(at or ""))
    return float(m.group()) if m else fallback


def _spread(n: int) -> list[float]:
    return {1: [430.0], 2: [310.0, 770.0], 3: [220.0, 540.0, 860.0]}.get(
        n, [120 + 840 * i / max(1, n - 1) for i in range(n)]
    )


def compile_board(board: dict[str, Any], *, reel_id: str = "") -> dict[str, Any]:
    """The scene document (design.py's ReelDesign shape) a storyboard describes.

    ``reel_id`` makes somebody nobody described look different from one reel to the next."""

    cast = {}
    for p in board.get("cast") or []:
        if p.get("id"):
            p = dict(p)
            if not staging.creature_name(p.get("species")):
                kind = p.pop("species", None)
                if kind and not p.get("thing") and staging.thing_name(kind):
                    p["thing"] = kind
            cast[staging.key(p["id"])] = casting.dress(p, reel_id=reel_id)
    out = []
    told = [_gather(sc) for sc in board.get("scenes") or [] if isinstance(sc, dict)]
    for name in _strangers(told):
        cast.setdefault(name, casting.dress({"id": name}, reel_id=reel_id))
    for i, sc in enumerate(shorthand.carry_over(told)):
        out.append(_scene(_sort_out(sc, cast, reel_id), i, cast))
    return {"direction": dict(board.get("direction") or {}), "scenes": out}


_PEOPLE = {
    "man", "woman", "boy", "girl", "kid", "child", "baby", "toddler", "teenager", "mum", "mom", "dad", "gran", "grandma",
    "grandad", "grandpa", "sister", "brother", "friend", "boss", "colleague", "customer", "neighbour", "neighbor",
    "stranger", "guy", "lady", "person", "somebody", "someone", "waiter", "waitress", "chef", "cook", "teacher", "student",
    "doctor", "nurse", "dentist", "postman", "driver", "builder", "plumber", "barber", "farmer", "pirate", "wizard", "witch",
    "king", "queen", "knight", "astronaut", "detective", "judge", "soldier", "singer", "dancer", "runner", "athlete", "coach",
    "manager", "founder", "investor", "intern", "clerk", "cashier", "shopkeeper", "bride", "groom", "husband", "wife",
} | casting.PEOPLE  # fmt: skip


def _known(name: Any) -> bool:
    return bool(staging.thing_name(name) or staging.creature_name(name))


def _strangers(scenes: list[dict[str, Any]]) -> list[str]:
    """Names that are no thing and no animal, but do what people do: people, though nobody put
    them in the cast ("sam", "postie")."""

    found = []
    said_to_be = set()  # "fluffy: cat", "bert: kettle"
    for sc in scenes:
        for it in sc["here"]:
            kind = it.get("name") or it.get("species") or it.get("thing")
            if kind and _known(kind):
                said_to_be.add(staging.key(it.get("id")))
            if it.get("holding") and not it.get("_is"):
                found.append(staging.key(it.get("id")))
        for a in sc["acts"]:
            does = staging.key(a.get("do"))
            if a.get("who") and does not in THING_MOVES and staging.knows_action(does):
                found.append(staging.key(a["who"]))
    drawn = {staging.key(it.get("id")) for sc in scenes for it in sc["here"] if it.get("svg")}
    return [n for n in dict.fromkeys(found) if n and n not in drawn | said_to_be and not _known(n)]  # fmt: skip


def _gather(sc: dict[str, Any]) -> dict[str, Any]:
    """Everyone and everything of a scene in one list, whichever way it was written."""

    here = []
    for name in ("people", "animals", "things"):
        here += [{**it, "_is": name} for it in sc.get(name) or [] if isinstance(it, dict)]
    here += [dict(it) for it in sc.get("here") or [] if isinstance(it, dict)]
    return {k: v for k, v in sc.items() if k not in ("people", "animals", "things")} | {
        "here": here,
        "acts": [a for a in sc.get("acts") or [] if isinstance(a, dict)],
    }


def _sort_out(
    sc: dict[str, Any], cast: dict[str, dict[str, Any]], reel_id: str = ""
) -> dict[str, Any]:
    """The other way round: who in the scene is a person, what is an animal and what a thing."""

    lists: dict[str, list[dict[str, Any]]] = {"people": [], "animals": [], "things": []}
    for it in sc.get("here") or []:
        it = dict(it)
        kind, name = it.pop("_is", None), it.pop("name", None)
        words = staging.key(name or it.get("id"))
        who = next((c for c in (staging.key(it.get("id")), words) if c in cast), None)
        if kind:
            lists[kind].append(it)
        elif who:
            lists["people"].append({**it, "id": who})
        elif (words.split("-")[-1] in _PEOPLE and not staging.creature_name(words)) or (
            words in casting.NAMES and not _known(words)
        ):
            who = staging.key(it.get("id") or words)
            cast[who] = casting.dress({"id": who}, words.replace("-", " "), reel_id=reel_id)
            lists["people"].append({**it, "id": who})
        else:
            lists["things"].append({**it, "thing": it.get("thing") or name or it.get("id")})
    return sc | lists


def _swims(it: dict[str, Any], sc: dict[str, Any], acts: list[dict[str, Any]]) -> bool:
    """Is this fish somebody in the scene, or something on a plate?"""

    kind = staging.creature_name(it.get("species") or it.get("thing") or it.get("id"))
    if kind not in staging.CATCHES:
        return False
    names = {staging.key(it.get(k)) for k in ("id", "species", "thing") if it.get(k)}
    return (
        staging.place_name(sc.get("place")) == "underwater"
        or staging.key(it.get("where")) in ("air", "water", "in-water")
        or any(staging.key(a.get("who")) in names for a in acts)
    )


def _scene(sc: dict[str, Any], index: int, cast: dict[str, dict[str, Any]]) -> dict[str, Any]:
    layers: list[dict[str, Any]] = []
    acts = [a for a in sc.get("acts") or [] if isinstance(a, dict)]
    animals = [dict(a) for a in sc.get("animals") or [] if isinstance(a, dict)]
    present = [dict(p) for p in sc.get("people") or [] if isinstance(p, dict) and p.get("id")]
    things = [t for t in sc.get("things") or [] if isinstance(t, dict)]

    cast = _come_alive(cast, present, things, acts)

    def beastly(who: str) -> bool:
        known = cast.get(who)
        if known and known.get("thing"):
            return False
        return bool(known.get("species") if known else staging.creature_name(who))

    # An animal written down as a person or a thing is still an animal.
    animals += [p for p in present if beastly(staging.key(p["id"]))]
    present = [p for p in present if not beastly(staging.key(p["id"]))]
    for t in list(things):
        name = t.get("thing")
        if t.get("svg") or not staging.creature_name(name):
            continue
        if not staging.thing_name(name) or _swims(t, sc, acts):
            things.remove(t)
            animals.append(
                {**{k: t.get(k) for k in ("id", "where", "at", "size")}, "species": name}
            )
    for a in list(animals):
        kind = staging.creature_name(a.get("species") or a.get("id"))
        if kind in staging.CATCHES and not _swims(a, sc, acts):
            animals.remove(a)
            things.append({**{k: a.get(k) for k in ("id", "where", "at", "size")}, "thing": kind})
    beasts = {staging.key(a.get("id") or a.get("species")) for a in animals}
    for a in acts:
        who = staging.key(a.get("who"))
        if who and who not in beasts and cast.get(who, {}).get("species"):
            animals.append({"id": who})
            beasts.add(who)
    # Someone who acts is there, whether or not they were listed.
    listed = {staging.key(p["id"]) for p in present}
    for a in acts:
        who = staging.key(a.get("who"))
        if who and who in cast and who not in listed and who not in beasts:
            present.append({"id": who})
            listed.add(who)
    things += _under(sc, present, animals, things, cast)
    acts = _comings_and_goings(acts, present, animals, cast)
    holding = {
        staging.key(t.get("where")).removeprefix("hand-of-").removeprefix("hand-"): t
        for t in things
        if staging.key(t.get("where")).startswith("hand")
    }
    spots = _spread(len(present))
    for p in present:
        # On top of something: right above it, unless somebody said where.
        base = next((t for t in things if t.get("at") is not None and staging.key(p.get("where")) in (staging.key(t.get("id")), staging.key(t.get("thing")))), None)  # fmt: skip
        if base and p.get("at") is None:
            p["at"] = base["at"]
    xs = [_x(p.get("at"), spots[n]) for n, p in enumerate(present)]
    _make_room(things, [p.get("_spot", x) for p, x in zip(present, xs, strict=True)], present)
    layers += [_thing(t) for t in things]
    for n, p in enumerate(present):
        who = staging.key(p["id"])
        look = {k: v for k, v in (cast.get(who) or {}).items() if v is not None}
        mine = [
            a for a in acts if staging.key(a.get("who")) == who or (not a.get("who") and n == 0)
        ]
        others = [x for m, x in enumerate(xs) if m != n]
        facing = p.get("facing")
        if facing not in ("left", "right"):
            toward = (sum(others) / len(others)) if others else 540.0
            facing = "left" if xs[n] > toward + 30 else "right"
        layer: dict[str, Any] = {
            **look,
            "kind": "character",
            "id": who,
            "x": xs[n] - 210,
            "y": staging.FEET - 800,
            "w": 420,
            "h": 820,
            "facing": facing,
            "effect": "none",
            "actions": [_act(a) for a in mine] or [{"at": 0, "action": "idle"}],
        }
        if p.get("delay"):
            layer["delay"] = p["delay"]
        if look.get("thing"):
            layer = _living(layer, look, p)
        if p.get("holding") and who not in holding:
            layer["prop"] = p["holding"]
        layers.append(layer)
    for n, a in enumerate(animals):
        who = staging.key(a.get("id") or a.get("species"))
        a = {**cast.get(who, {}), **{k: v for k, v in a.items() if v is not None}}
        w = 380 * float(a.get("size") or 1)
        layers.append(
            {
                "kind": "animal",
                "id": who,
                "species": a.get("species") or who,
                "place": a.get("where"),
                "expression": staging.key(a.get("feeling")) or None,
                "x": _x(a.get("at"), 760.0 if present else 540.0 + 220 * n) - w / 2,
                "y": staging.FEET + 10 - w * 0.8,
                "w": w,
                "color": a.get("color"),
                "accent": a.get("accent"),
                "prop": a.get("holding"),
                "facing": a.get("facing") or ("left" if present else "right"),
                "comes": a.get("comes"),
                "actions": [_act(q) for q in acts if staging.key(q.get("who")) == who],
            }
        )
    layers += [la for la in sc.get("layers") or [] if isinstance(la, dict)]
    place = staging.place_name(sc.get("place"))
    back = sc.get("background") if isinstance(sc.get("background"), dict) else None
    if place:
        background: dict[str, Any] = {"kind": "world", "world": place}
        for name in ("time", "colors", "front"):
            if sc.get(name):
                background[name] = sc[name]
    elif back and back.get("kind"):
        background = dict(back)
    else:
        background = {"kind": "world", "world": "studio"} if present else {"kind": "gradient"}
        if sc.get("colors"):
            background["colors"] = sc["colors"]
    return {
        "beat": sc.get("beat", index),
        "background": background,
        "atmosphere": [w for w in sc.get("weather") or [] if isinstance(w, dict)],
        "layers": layers,
        "transition": sc.get("transition") or "cut",
        "camera": "none",
        "shots": [s for s in sc.get("shots") or [] if isinstance(s, dict)],
        **({"tint": sc["tint"]} if sc.get("tint") else {}),
    }


def _under(
    sc: dict[str, Any],
    present: list[dict[str, Any]],
    animals: list[dict[str, Any]],
    things: list[dict[str, Any]],
    cast: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """What the scene says something stands on, where it forgot to list it: a kettle on "the
    counter" needs a counter, right under it."""

    here = {staging.key(x.get(k)) for x in [*present, *things] for k in ("id", "thing") if x.get(k)}
    here |= {staging.thing_name(n) or n for n in here}
    here |= {staging.thing_name(cast.get(staging.key(p["id"]), {}).get("thing")) for p in present}
    more: list[dict[str, Any]] = []
    for it in [*present, *animals, *things]:
        on = staging.key(it.get("where")).removeprefix("on-").removeprefix("the-")
        name = staging.thing_name(on)
        if not name or on in here or name in here or staging.key(sc.get("front")) == on:
            continue
        if (staging.THINGS.get(name) or {}).get("holds"):
            more.append({"id": on, "thing": name, "where": "floor", "at": it.get("at")})
            here |= {on, name}
    return more


def _make_room(
    things: list[dict[str, Any]], people: list[float], figures: list[dict[str, Any]]
) -> None:
    """Where a thing goes when nobody said: on the side with the most room, above or below
    whatever it stands on. Everything used to go to the same spot on the right."""

    at = {staging.key(p.get("id")): x for p, x in zip(figures, people, strict=True)}
    floor, wall = list(people), list(people)
    for t in things:
        if t.get("at") is not None:
            x = _x(t["at"], 760.0)
            at[staging.key(t.get("id") or t.get("thing"))] = x
            (wall if staging.key(t.get("where")) == "wall" else floor).append(x)
    waiting = [t for t in things if t.get("at") is None]
    for t in sorted(
        waiting, key=lambda t: staging.key(t.get("where")) not in ("", "floor", "wall")
    ):
        name, where = staging.key(t.get("id") or t.get("thing")), staging.key(t.get("where"))
        base = where.removeprefix("in-").removeprefix("on-").removeprefix("the-")
        if where.startswith(("hand", "arms", "front", "air")):
            continue
        if base in at:
            t["at"] = at[base]
        else:
            taken = wall if where == "wall" else floor
            spots = (760.0, 320.0, 540.0, 900.0, 180.0) if taken else (640.0,)
            t["at"] = max(spots, key=lambda s: min([abs(s - x) for x in taken] or [0.0]))
            taken.append(t["at"])
        at[name] = t["at"]


_ARRIVES = {"arrive", "enter", "come-in", "walk-in", "land", "appear", "turn-up", "drop-in"}
_LEAVES = {"leave", "exit", "walk-off", "go-away", "walk-out"}


def _comings_and_goings(
    acts: list[dict[str, Any]],
    present: list[dict[str, Any]],
    animals: list[dict[str, Any]],
    cast: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """ "Then a spider" means there was no spider before: whoever arrives starts out of the
    picture and comes in when they are told to, and whoever leaves ends up out of it."""

    where = {staging.key(p.get("id") or p.get("species")): p for p in [*present, *animals]}
    beasts = {staging.key(p.get("id") or p.get("species")) for p in animals}
    out = []
    for a in acts:
        who, do = staging.key(a.get("who")), staging.key(a.get("do"))
        them = where.get(who)
        if them is None or do not in _ARRIVES | _LEAVES:
            out.append(a)
            continue
        spot = _x(them.get("at"), 760.0 if who in beasts else 540.0)
        side = -1 if spot < 540 else 1
        if do in _LEAVES:
            out.append(
                {
                    **a,
                    "do": "walk",
                    "to": staging.OFF_RIGHT if side > 0 else staging.OFF_LEFT,
                    "target": None,
                }
            )
            continue
        put = staging.key(them.get("where") or (cast.get(who) or {}).get("where"))
        if put in ("", "floor", "ground"):
            # On its own feet, from the nearer side, and it is where it belongs a moment later.
            them["at"] = staging.OFF_RIGHT if side > 0 else staging.OFF_LEFT
            them["_spot"] = spot
            if float(a.get("at") or 0) > 0:
                # The first thing somebody does starts with the scene, so waiting is the first.
                out.append({"at": 0, "who": a.get("who"), "do": "idle"})
            kind = staging.creature_name(
                them.get("species") or (cast.get(who) or {}).get("species")
            )
            quick = "fly" if kind and staging.CREATURES.get(kind, {}).get("floats") else "run"
            out.append({**a, "do": quick if who in beasts else "walk", "to": spot, "target": None})
        elif who in beasts:
            them["comes"] = float(a.get("at") or 0)
        else:
            them["delay"] = float(a.get("at") or 0)
    return out


def _come_alive(
    cast: dict[str, dict[str, Any]],
    present: list[dict[str, Any]],
    things: list[dict[str, Any]],
    acts: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """A thing that does something is somebody: it joins the cast, with a face and hands.
    What only happens to it (it falls, it opens) stays a move of the thing."""

    cast = dict(cast)
    here = {staging.key(p["id"]) for p in present}
    for t in list(things):
        name = staging.key(t.get("id") or t.get("thing"))
        mine = [a for a in acts if staging.key(a.get("who")) == name]
        if name in cast and cast[name].get("thing"):
            # The same thing listed twice, as itself and as furniture.
            things.remove(t)
            if name not in here:
                present.append({"id": name, "at": t.get("at"), "where": t.get("where")})
                here.add(name)
            continue
        if not mine or name in cast:
            continue
        kind = t.get("thing") or name
        if not t.get("svg") and staging.creature_name(kind) and not staging.thing_name(kind):
            continue  # an animal, whichever list it is in
        if all(staging.key(a.get("do")) in THING_MOVES for a in mine):
            t["moves"] = [*(t.get("moves") or []), *({"at": a.get("at") or 0, "do": staging.key(a.get("do"))} | ({"x": _x(a["to"], 540.0)} if a.get("to") is not None else {}) for a in mine)]  # fmt: skip
            for a in mine:
                acts.remove(a)
            continue
        things.remove(t)
        cast[name] = {k: t[k] for k in ("svg", "w", "h", "colors", "says", "size") if t.get(k) is not None} | {"id": name, "thing": t.get("thing")}  # fmt: skip
        present.append({"id": name, "at": t.get("at"), "where": t.get("where")})
        here.add(name)
    for a in acts:
        who = staging.key(a.get("who"))
        if who and who not in cast and who not in here and staging.thing_name(who) and not staging.creature_name(who):  # fmt: skip
            cast[who] = {"id": who, "thing": who}
    return cast


def _living(layer: dict[str, Any], look: dict[str, Any], here: dict[str, Any]) -> dict[str, Any]:
    """The layer of a thing that is somebody (toon/alive.ts)."""

    keep = ("kind", "id", "x", "y", "w", "h", "facing", "effect", "actions", "accessory", "accent", "shoe_color", "delay")  # fmt: skip
    out = {k: layer[k] for k in keep if k in layer}
    out["being"] = look["thing"]
    for name in ("colors", "says", "size"):
        if look.get(name) is not None:
            out[name] = look[name]
    if look.get("svg"):
        out["markup"] = look["svg"]
        out["mw"], out["mh"] = look.get("w") or 300, look.get("h") or 300
        if look.get("face"):
            out["face_at"] = look["face"]
    if here.get("where"):
        out["place"] = staging.key(here["where"])
    return out


def _thing(t: dict[str, Any]) -> dict[str, Any]:
    layer: dict[str, Any] = {
        "kind": "object",
        "id": staging.key(t.get("id") or t.get("thing")),
        "thing": t.get("thing"),
        "place": t.get("where"),
        "x": _x(t.get("at"), 760.0),
        "effect": "none",
    }
    for name in ("size", "colors", "says", "many", "on", "w", "h"):
        if t.get(name) is not None:
            layer[name] = t[name]
    if t.get("svg"):
        layer["markup"] = t["svg"]
    if t.get("moves"):
        layer["moves"] = t["moves"]
    return layer


def _act(a: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"at": a.get("at") or 0, "action": staging.key(a.get("do"))}
    if a.get("feeling"):
        out["expression"] = staging.key(a["feeling"])
    if a.get("target"):
        out["target"] = staging.key(a["target"])
    if a.get("to") is not None:
        to = a["to"]
        if isinstance(to, str) and staging.key(to) not in SPOTS and not re.search(r"\d", to):
            out.setdefault("target", staging.key(to))
        else:
            out["to"] = _x(to, 540.0)
    return out


# ---- without a designer ------------------------------------------------------------------


def improvise(
    scenes: list[dict[str, Any]],
    *,
    lead: dict[str, Any],
    palette: list[str],
    place_for: Any,
    subject: str = "",
) -> dict[str, Any]:
    """A storyboard straight from the script's own stage directions, when no designer answered.

    The things, the acts, the place and the hour a scene names are put in by staging.stage;
    this gives it people to act, somewhere to stand and something to feel."""

    out = []
    last = None
    for i, spec in enumerate(scenes):
        want = staging.wanted(spec)
        place = want["place"] or last or place_for([*scenes, {"lines": [subject]}])
        last = place
        rng = random.Random(int(hashlib.sha256(json.dumps(spec.get("lines")).encode()).hexdigest(), 16))  # fmt: skip
        words = " ".join([*spec.get("lines", []), str(spec.get("said") or "")]).lower()
        seconds = float(spec.get("seconds") or 3.0)
        if "?" in words or "why" in words or "how" in words:
            then, face = "think", "confused"
        elif re.search(r"\b(?:no|broke|fell|tipped|lost|never|wrong|worst)\b", words):
            then, face = "shock", "surprised"
        elif i == len(scenes) - 1:
            then, face = "nod", "proud"
        else:
            then, face = rng.choice([("point", "happy"), ("shrug", "confused"), ("laugh", "happy"), ("scratch-head", "worried"), ("hands-on-hips", "determined")])  # fmt: skip
        acts = [
            {"at": 0, "who": "lead", "do": "talk" if spec.get("said") else "idle", "feeling": "neutral"},
            {"at": round(seconds * 0.55, 2), "who": "lead", "do": then, "feeling": face},
        ]  # fmt: skip
        out.append(
            {
                "beat": i,
                "place": place,
                "time": want["time"],
                "colors": palette[1:5] or None,
                "people": [{"id": "lead", "at": ("left", "right", "centre")[i % 3]}],
                "acts": acts,
            }
        )
    return {"cast": [{**lead, "id": "lead"}], "scenes": out}


def palette_for(place: str, palette: list[str]) -> list[str]:
    """A place's own colours out of the reel's: a calm wall, never the darkest ink."""

    lums = [(c, colour.lum(c)) for c in palette]
    walls = [c for c, v in lums if v is not None and 0.12 < v < 0.85]
    return walls[:4]
