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

from content_lab_factory.reels import (
    casting,
    colour,
    journeys,
    places,
    scriptwise,
    shorthand,
    staging,
)

SHOT_SIZES = ["wide", "full", "medium", "close", "extreme"]
SHOT_MOVES = ["still", "drift", "push", "pull", "follow", "handheld", "shake", "rise", "sink", "tilt", "pan"]  # fmt: skip
SHOT_ENTERS = ["cut", "glide", "snap", "whip"]
#: Other words for what happens to a thing.
_THING_DOES = {
    "shake": "rattle wobble judder tremble quiver tick rumble sizzle bubble whir crash hum throb",
    "on": "light-up lights-up turn-on switch-on come-on flash flicker ignite",
    "off": "turn-off switch-off go-out go-dark die power-down",
    "fall": "drop tumble topple tip tip-over fall-over fall-off smash shatter break crack collapse sink",
    "vanish": "disappear dissolve burst pop evaporate",
    "grow": "inflate expand swell multiply", "shrink": "deflate shrivel melt wilt",
    "fly": "float soar zoom whoosh blow-away launch take-off fly-away fly-off", "bounce": "hop jiggle bob jump",
    "spin": "rotate twirl turn whirl swirl", "close": "slam shut", "drive": "drive-off speed-off pull-away",
    "roll": "roll-away", "slide": "glide skid move", "land": "drop-in thud", "arrive": "turn-up pull-up",
}  # fmt: skip
THING_MOVES = ["on", "off", "open", "close", "slide", "fly", "fall", "shake", "bounce", "spin", "grow", "shrink", "vanish", "appear", "land", "arrive", "drive", "roll", *staging.HAPPENS]  # fmt: skip
#: What is lit by lighting it: these burn and glow by being on.
_LIT = {"candle", "campfire", "fireplace", "torch", "lantern", "match", "cooker", "lighter", "birthday-cake", "volcano"}  # fmt: skip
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
    words: SkipJsonSchema[str | None] = None  # who and what as written, until names are known
    using: SkipJsonSchema[str | None] = None  # "pour watering can > fern": what it is done with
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
- ONE CLEAR ACTION A SCENE. Pick the single thing the line is about and let us see all of it: \
the hand going to it, what it does, the face that reacts. That is two or three acts, each with a \
second or more to be seen (four in a scene over 5 seconds). Leave out business the line does not \
mention (checking a watch, scratching a head, a thing that shakes for no reason): a viewer takes every \
move for part of the story. Give the act a target (`> mug`) so hands touch the real thing; people walk there \
by themselves. Somebody is always doing something, but only what the words say.
- THINGS ARE THINGS. Chips, a laptop or a bed have no face and no feelings. Only when the script \
itself makes a thing a character (it talks, wants, is afraid) does it go in `cast` with \
`thing`: then it gets a face, arms and legs and acts like anyone else.
- WHO HAS WHAT. What is in a hand is written on the person: `mum holding comb @left`. What somebody wears is \
`mum in blue pyjamas`. Never hang a thing on a person as `towel on dad`. Things nobody uses any more go in `gone`.
- LOOKS THAT CHANGE. A thing changes how it looks between two scenes, not in the middle of one: put the old \
one in `gone` and the new one in `here`, in the same spot.
- THINGS COME AND GO WHEN THE WORDS SAY SO. "Then a spider" means no spider before that word: \
`2.7 spider arrive`, `1.5 paint land`, `3 mum leave`. What happened stays happened: a scene in the \
same place is `same`, and starts how the last one ended.
- WHO SPEAKS. A line with somebody's name is theirs: they are on screen saying it, near enough for us \
to see the face (unless it comes from another room), and their mouth moves by itself. Whoever it is said to \
is there and takes it: a look, a stare, a slow turn. Put the two of them \
where they face each other. `talk > camera` is for saying it to us. A voice over is nobody's lips. If the \
voice over is one person telling us something ("I", "you"), they can `talk > camera`, mixed with things \
they do.
- LET THEM ACT. When people talk, the talking is the scene: a face, a small gesture that goes with the \
line, and how the other one takes it. Don't invent business for their hands. Two people stand or sit a \
step apart, `@left` and `@right`, and only come closer to touch or hand something over. What they hold \
is held low, never up in front of a face. Nobody trips, falls or shakes unless the script says so.
- A SOUND IS NOT A THING. A crack, a bang or a ring is heard: show whoever hears it flinch, never a \
burst, lines or a symbol in the air.
- SEEN ON A RECORDING. When the script shows what a camera or a phone caught, the scene IS the recording: \
`footage: true` puts a camera's frame round it. Only whoever was there is in it; whoever watches it now is \
heard, not drawn. A picture inside a drawn phone is too small to see.
- ONE THING AT A TIME. A stranger, once, half listening, must be able to say what is happening. In \
a scene are only the one or two people the line is about (a third only if they do something to them) \
and the one to three things it needs; everyone else goes in `gone`. The thing the reel is about is \
large, close to whoever uses it and never behind anybody. What the place is made of (ground, sand, \
sea) comes with the place: never list it in `here`. Everybody is drawn at natural size, so when the \
script imagines something tiny or huge, stage it as ordinary people with an ordinary thing.
- PART OF A THING. A crack, stitches, a patch or a button sewn on belongs to the drawing of the \
thing it is on, never to `here`: say so in `draw` ("laptop: open, a jagged crack down the screen \
stitched with red thread"). If it changes on the way, the later one has its own name and its own \
`draw` line ("buttoned laptop"). When the story turns on how a thing looks, it must have a `draw` line.
- CAMERA. One or two shots a scene, three only when it is over 5 seconds, cut on what happens. The first \
shot of a scene shows who and what together (full or medium), so we know what we are looking at; \
then go close on the one thing or face that matters. A small thing seen alone, with nobody near it, says \
nothing. Never the same size twice running. Leave `shots` out and it is cut for you.
- THE FIRST FRAME is the thumbnail: the subject itself, big, already mid-action at 0 \
seconds, with something slightly wrong or surprising to look at. The first act at 0 is the thing \
being done, never `idle` or waiting, and it changes something we can see within a second (it slips, \
opens, falls, gets a reaction). An object that leads the reel moves too, or somebody is at it.
- THE LAST FRAME flows back into the first: something is still happening in it when it ends (a \
look, a hand on its way, a thing still rolling), never an empty room or somebody standing still.
- RANGE. Let the script pick the place, hour, weather and people, and move somewhere new when it \
does. Where the script is an ordinary room, it is that ordinary room; where it goes to the moon, \
grows a thing to the ceiling or has a cat for a lead, go all the way with it.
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
                "far-left, left, centre, right, far-right. Clothes for this scene only: `mum in blue pyjamas @left`. With *40, `says 'one | two | three'` gives each its words.\n"
                "`acts`, who does what, when: `seconds who does [> target] [to spot] (feeling)`. Two at once: "
                "`2 ada+ben high-five`.\n"
                "`shots`: `seconds size on-whom [move] [enter]`; on = an id, both, all or place.\n"
                "`same: true` = the scene before, a moment later: everyone and everything is where they were "
                "left. Then list in `here` only what is new or different, and in `gone` what has gone."
            ),
            (
                f"PLACES (`place`; each has its own furniture): {_names([p for p in staging.PLACES if p != places.NAME])}. "
                "Or ANYWHERE else the script goes: name it and say what it is made of, 'courtroom: indoors, "
                "panelled walls, arched windows, wooden floor, podium @centre, scales on wall, 3 benches' or "
                "'desert road: outdoors, sand, dunes beyond, road sign @right, cactus @far-left'. "
                f"Walls: {_names(places.WALLS)}. Windows: {_names(places.WINDOWS[1:])}. Ground: {_names(places.GROUNDS)}. "
                f"Beyond: {_names(places.BEYOND)}, or any thing. Then up to 9 things with a spot, 'on wall' or 'far'. "
                "Never swap the script's place for a nearby one from the list."
            ),
            f"`time`: {_names(list(staging.TIMES))} (windows, sky and light follow it)",
            (
                "THINGS: any object by its plain name, from a stapler, a spirit level or a croissant to a "
                "lighthouse or a volcano. Never leave one out because it might not exist. When one must look a "
                "particular way, name it in `draw` ('potato trophy: a gold cup shaped like a potato'). "
                f"Things can stand on: {_names(surfaces)}, and on any thing in the cast that is flat on top."
            ),
            (
                f"What a thing can do by itself, in `acts`: {_names(THING_MOVES)}. Anybody can {_names(staging.HAPPENS)} "
                "too. A fire burns and a pipe leaks, also in the next `same` scene, until somebody does something about it "
                "(`2 nan spray > toaster using fire extinguisher`)."
            ),
            f"What people, and things in the cast, can do: {_names(staging.ACTIONS)}, arrive, leave.",
            (
                "`using` says what with: `ada pour > cup using teapot`. Several alike are one line, `three men in hard hats "
                "@far-left`, and act together: `2 men cheer`."
            ),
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


EXAMPLE = """How two scenes read (another reel, in which the script has a talking sock; never copy it):
"cast": [{"id": "sock", "thing": "sock", "colors": ["#e4572e"]},
         {"id": "nan", "age": "old", "hair": "bun", "hair_color": "#d5cfe0", "skin": "#e8b48c", "outfit": "sweater", "top_color": "#5cb8b0"}],
"scenes": [
 {"beat": 0, "place": "bathroom", "time": "night",
  "here": ["washing machine on floor @right", "sock on washing machine", "basket: laundry basket on floor @left"],
  "acts": ["0 sock point > basket (worried)", "1.6 sock talk > camera (sad)"],
  "shots": ["0 full all", "1.6 close sock push"]},
 {"beat": 1, "same": true, "time": "dawn",
  "here": ["nan in blue pyjamas @left"],
  "acts": ["0 nan pick-up > basket (tired)", "1.8 sock wave > nan (excited)"],
  "shots": ["0 full all", "1.8 medium sock"]}]"""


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


def compile_board(
    board: dict[str, Any],
    *,
    reel_id: str = "",
    script: list[dict[str, Any]] | None = None,
    subject: str = "",
    voices: dict[str, str] | None = None,
    exact: bool = False,
) -> dict[str, Any]:
    """The scene document (design.py's ReelDesign shape) a storyboard describes.

    ``reel_id`` makes somebody nobody described look different from one reel to the next;
    ``script`` is what the board was drawn from, for whatever it left out (scriptwise.py);
    ``voices`` says how everybody who talks sounds ("man, 50, mild"). ``exact``: the board says
    in full who is in each scene (form.py), so nobody is sent home."""

    script = script or []

    cast = {}
    for p in board.get("cast") or []:
        if p.get("id"):
            p = dict(p)
            if not staging.creature_name(p.get("species")):
                kind = p.pop("species", None)
                if kind and not p.get("thing") and staging.thing_name(kind):
                    p["thing"] = kind
            who = staging.key(p["id"])
            cast[who] = casting.dress(p, reel_id=reel_id)
            if casting.a_man(f"{who} {(voices or {}).get(who, '')}"):
                cast[who]["lashes"] = False
            elif casting.a_woman(f"{who} {(voices or {}).get(who, '')}"):
                cast[who]["lashes"] = True
    out = []
    told = [_each_of_them(_gather(sc)) for sc in board.get("scenes") or [] if isinstance(sc, dict)]
    drawn = {staging.key(str(line).partition(":")[0]) for line in board.get("draw") or []}
    for it in (it for sc in told for it in sc["here"]):
        # "cooker: oven open and hot" is the cooker, unless a drawing of its own was asked for.
        name, own = staging.key(it.get("name")), staging.key(it.get("id"))
        if name and name != own and name not in drawn and own not in cast and not _known(name) and staging.thing_name(own) and shorthand.head(str(it["name"])) not in _PEOPLE:  # fmt: skip
            it["name"] = own
    names = [*cast, *(staging.key(it.get(k)) for sc in told for it in sc["here"] for k in ("id", "name", "thing") if it.get(k))]  # fmt: skip
    for sc in told:
        sc["acts"] = [shorthand.by_name(a, names) for a in sc["acts"]]
    for sc in told:
        _is_them(sc, cast)
        _as_they_are(sc)
    about = " ".join([subject, *(f"{s.get('action') or ''} {s.get('setting') or ''}" for s in script)])  # fmt: skip
    scriptwise.among_plants(cast, told, about)
    mute = scriptwise.only_things(cast, told, subject, thing_move) if script else {}
    if script:
        _somebody_or_not(told, cast)
    for name in _strangers(told):
        cast.setdefault(name, casting.dress({"id": name}, _told_of(name, told), reel_id=reel_id))
    _whose_hands(told, cast)
    _the_one_they_mean(told)
    _what_they_use(told, cast, drawn)
    told = shorthand.carry_over(told)
    if script and not exact:
        _onlookers(told, script, cast)
    rated = bool(scriptwise.stars_in(" ".join(f"{s.get('action') or ''} {s.get('said') or ''}" for s in script)))  # fmt: skip
    for i, sc in enumerate(told):
        for it in sc["here"]:
            # What only stands there still looks the way the cast says it does.
            for name in (staging.key(it.get("id")), staging.key(it.get("name"))):
                if name in mute:
                    it.update({k: v for k, v in mute[name].items() if it.get(k) is None})
                    it.setdefault("id", name)
        scriptwise.written(sc, scriptwise.of(sc, i, script), rated=rated)
        scriptwise.no_blanks(sc)
    scriptwise.droops(told, cast, script, subject)
    _no_wall_between(told, cast)
    _face_to_face(told, cast)
    _show_the_thing(told, cast)
    journeys.life_size(told, board.get("draw") or [], cast)
    journeys.aboard(told, cast, board.get("draw") or [], script)
    for i, sc in enumerate(told):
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


#: Done to somebody, so whoever it is done to is somebody too.
_BETWEEN_PEOPLE = {"handshake", "high-five", "hug", "kiss", "cuddle", "comb-hair"}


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
            if kind and _known(kind) and shorthand.head(str(kind)) not in _PEOPLE:
                said_to_be.add(staging.key(it.get("id")))
            if (it.get("holding") or it.get("pose")) and not it.get("_is"):
                found.append(staging.key(it.get("id")))
        for a in sc["acts"]:
            does = staging.key(a.get("do"))
            if a.get("who") and does not in THING_MOVES and staging.knows_action(does):
                found.append(staging.key(a["who"]))
            if a.get("target") and staging.action_name(does) in _BETWEEN_PEOPLE:
                found.append(staging.key(a["target"]))
    drawn = {staging.key(it.get("id")) for sc in scenes for it in sc["here"] if it.get("svg")}
    others = drawn | said_to_be | shorthand.NOBODY_NEW | _SURROUNDINGS
    return [
        n
        for n in dict.fromkeys(found)
        if n and n not in others and not _known(n)
        # "screen glowing" is a screen, not a girl of that name.
        and (shorthand.head(n.replace("-", " ")) in _PEOPLE or not _known(n.split("-")[0]) or "-" not in n)
    ]


def _told_of(name: str, scenes: list[dict[str, Any]]) -> str:
    """How the scenes describe somebody the cast leaves out ("bob: man with a grey beard")."""

    for it in (it for sc in scenes for it in sc["here"]):
        if staging.key(it.get("id")) == name != staging.key(it.get("name") or name):
            return f"{it['name']}, {it.get('wears') or ''}"
    return ""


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


_ODD_PLURALS = {"men": "man", "women": "woman", "people": "person", "children": "child", "mice": "mouse", "geese": "goose", "wives": "wife"}  # fmt: skip


def _as_they_are(sc: dict[str, Any]) -> None:
    """ "founder (happy)" and "tulip leaning to fern": the scene opens on them like that."""

    for it in sc["here"]:
        who, does = staging.key(it.get("id")), it.pop("does", None)
        mine = [a for a in sc["acts"] if staging.key(a.get("who")) == who]
        first = min((float(a.get("at") or 0) for a in mine), default=99.0)
        if does and first > 0.5:
            sc["acts"].insert(0, {"at": 0.0, "who": who, "feeling": it.get("feeling"), **does})
        elif it.get("feeling") and mine and not any(a.get("feeling") for a in mine):
            mine[0]["feeling"] = it["feeling"]


def _people_of(cast: dict[str, dict[str, Any]]) -> list[str]:
    return [n for n, p in cast.items() if not p.get("thing") and not p.get("species")]


#: What is put on, for a line like "towel on dad": nothing that hangs in the air beside them.
_CLOTHES = {
    "towel", "heel", "heels", "shoe", "shoes", "boots", "slippers", "trainers", "sock", "socks", "glove", "gloves", "mitt",
    "mitts", "hat", "cap", "beanie", "scarf", "glasses", "sunglasses", "watch", "earring", "earrings", "ring", "necklace", "coat",
    "jacket", "hoodie", "dress", "shirt", "t-shirt", "jumper", "sweater", "suit", "tie", "apron", "pyjamas", "pajamas", "robe",
    "dressing-gown", "trousers", "jeans", "shorts", "skirt", "headphones", "helmet", "mask", "crown", "bow-tie", "blanket", "cape",
}  # fmt: skip


def _is_them(sc: dict[str, Any], cast: dict[str, dict[str, Any]]) -> None:
    """ "Dad fully dressed @right" is dad, not a stranger of that name, and "towel on dad" is what
    dad is wearing."""

    people = _people_of(cast)
    here: list[dict[str, Any]] = []
    worn: dict[str, list[str]] = {}
    for it in sc["here"]:
        name = staging.key(it.get("id"))
        who = max((p for p in people if name.startswith(f"{p}-")), key=len, default=None)
        if who and name not in cast and name == staging.key(it.get("name")) and (name.startswith(f"{who}-and-") or not _known(name)):  # fmt: skip
            how = name[len(who) + 1 :].replace("-", " ")
            it = {**it, "id": who, "name": who, "wears": f"{how} {it.get('wears') or ''}".strip()}
        at = staging.key(it.get("where")).removeprefix("in-")
        if it.get("id") in people and set(at.split("-")) & _CLOTHES:
            # "dad in bath towel wrap": that is what he has on, not where he is.
            it = {k: v for k, v in it.items() if k != "where"}
            it["wears"] = f"{it.get('wears') or ''} {at.replace('-', ' ')}".strip()
        on = staging.key(it.get("where")).removeprefix("on-")
        if on in people and staging.key(it.get("id")) not in cast and shorthand.head(str(it.get("name") or it.get("id"))).split("-")[-1] in _CLOTHES:  # fmt: skip
            worn.setdefault(on, []).append(str(it.get("name") or it.get("id")))
            continue
        here.append(it)
        kind, load = staging.thing_name(it.get("name")), it.get("holding")
        if name not in cast and kind in _CARRIERS and load and staging.thing_name(load) and not it.get("_is"):  # fmt: skip
            # "baking tray with golden chips": a tray, and chips on it.
            it.pop("holding")
            here.append({"id": staging.key(load), "name": load, "where": it.get("id")})
    for who, what in worn.items():
        them = next((it for it in here if staging.key(it.get("id")) == who), None)
        if them is None:
            here.append(them := {"id": who, "name": who})
        them["wears"] = " ".join([str(them.get("wears") or ""), *what]).strip()
    sc["here"] = here


def _what_they_use(
    scenes: list[dict[str, Any]], cast: dict[str, dict[str, Any]], drawn: set[str]
) -> None:
    """ "She sits on the bed" and "she takes off an earring", and nobody listed a bed or an
    earring: they are there all the same, and in the next scene they still are."""

    people = _people_of(cast)
    seen: set[str] = set()
    for sc in scenes:
        listed = {n for it in sc["here"] for k in ("id", "name", "thing", "holding") if (n := staging.key(it.get(k)))}  # fmt: skip
        seen = (seen if sc.get("same") else set()) | listed
        kinds = {staging.thing_name(n) for n in seen}
        full = {shorthand.holder(it.get("where")) for it in sc["here"]} | {staging.key(it.get("id")) for it in sc["here"] if it.get("holding")}  # fmt: skip
        for a in sc["acts"]:
            who, aim, does = staging.key(a.get("who")), staging.key(a.get("target")), staging.action_name(a.get("do"))  # fmt: skip
            kind = staging.thing_name(aim)
            if who not in people or not aim or aim in seen or aim in cast or kind in kinds and kind or any(aim in n.split("-") for n in seen):  # fmt: skip
                continue
            if kind in _SEATS | _TOPS and does in ("sit", "lie", "sleep", "put-down", "jump"):
                if staging.thing_name(sc.get("front")) != kind:
                    sc["here"].append({"id": aim, "name": aim, "where": "floor", "at": "centre"})
            elif does in ("take", "pick-up", "peel") and who not in full and (aim in drawn or (kind and not (staging.THINGS.get(kind) or {}).get("holds") and staging._portable(kind))):  # fmt: skip
                a["do"] = "hold-out"
                sc["here"].append({"id": aim, "name": aim, "where": f"hand of {who}"})
                full.add(who)
            else:
                continue
            seen.add(aim)
            kinds.add(kind)


def _whose_hands(scenes: list[dict[str, Any]], cast: dict[str, dict[str, Any]]) -> None:
    """ "Mug in both hands" is in the hands of whoever is busy with it, or of the only one there."""

    people = _people_of(cast)
    for sc in scenes:
        there = [n for it in sc["here"] if (n := staging.key(it.get("id"))) in people]
        for it in sc["here"]:
            if shorthand.holder(it.get("where")) != shorthand.SOMEBODY:
                continue
            mine = staging.key(it.get("id"))
            uses = [staging.key(a.get("who")) for a in sc["acts"] if staging.key(a.get("target")) == mine]  # fmt: skip
            does = [staging.key(a.get("who")) for a in sc["acts"]]
            who = next((n for n in [*uses, *does, *there, *people] if n in people), None)
            if who:
                it["where"] = f"hand of {who}"
            else:
                it.pop("where")


def _the_one_they_mean(scenes: list[dict[str, Any]]) -> None:
    """She holds the limp chip and "picks up > fries": it's the chip in her hand that is meant, not
    the heap behind her. And chips that "fall > tray" end up on the tray, not on the floor."""

    for sc in scenes:
        for a in sc["acts"]:
            who, target = staging.key(a.get("who")), staging.key(a.get("target"))
            kind = staging.thing_name(target)
            if not kind:
                continue
            if staging.action_name(a.get("do")) in ("pick-up", "take", "lift", "hold-out"):
                held = next((t for t in sc["here"] if shorthand.holder(t.get("where")) == who and staging.thing_name(_word(t)) == kind), None)  # fmt: skip
                hands = next((staging.key(t.get("holding")) for t in sc["here"] if staging.key(t.get("id")) == who), "")  # fmt: skip
                if staging.thing_name(hands) == kind:
                    a["target"] = hands
                elif held and staging.key(held.get("id") or held.get("name")):
                    a["target"] = staging.key(held.get("id") or held.get("name"))
            elif staging.key(a.get("do")) in ("fall", "land"):
                falls = next((t for t in sc["here"] if staging.key(_word(t)) == who), None)
                if kind in _CARRIERS and (falls is None or not falls.get("where")):
                    if falls is None:
                        falls = {"id": who, "name": who}
                        sc["here"].append(falls)
                    falls.pop("at", None)
                    falls["where"] = target
                    a["do"] = "land"


def _word(t: dict[str, Any]) -> str:
    return str(t.get("id") or t.get("name") or t.get("thing") or "")


def _each_of_them(sc: dict[str, Any]) -> dict[str, Any]:
    """ "Three cats" are three cats, each with a place of its own, and "cats jump" is all of them
    jumping. A pile of notes stays one pile."""

    groups: dict[str, list[str]] = {}
    here: list[dict[str, Any]] = []
    for it in sc["here"]:
        name = str(it.get("name") or it.get("species") or "")
        n = int(it.get("many") or 1)
        one = " ".join([*name.split(" ")[:-1], _single(name.split(" ")[-1])]).strip()
        alive = staging.creature_name(one) and staging.creature_name(one) not in staging.CATCHES
        if n < 2 or it.get("svg") or not (alive or shorthand.head(one) in _PEOPLE):
            here.append(it)
            continue
        n = min(n, 5)
        mine = [f"{staging.key(one)}-{i + 1}" for i in range(n)]
        for called in (it.get("id"), name, one):
            groups.setdefault(staging.key(called), mine)
        middle = _x(it.get("at"), 540.0)
        # At the side they stand close together, and leave the middle to whoever it is about.
        aside = it.get("at") is not None and abs(middle - 540) > 150
        gap = min(130.0 if aside else 230.0, 820.0 / n)
        wide, edge = gap * (n - 1), 30.0 if aside else 90.0
        first = max(edge, min(1080 - edge - wide, middle - wide / 2))
        if aside:
            first = max(edge, min(first, 330 - wide)) if middle < 540 else min(1080 - edge - wide, max(first, 750))  # fmt: skip
        size = {} if n < 4 else {"size": 0.8 * float(it.get("size") or 1)}
        here += [{k: v for k, v in it.items() if k != "many"} | {"id": who, "name": one, "at": first + gap * i} | size for i, who in enumerate(mine)]  # fmt: skip
    if not groups:
        return sc
    acts = []
    for a in sc["acts"]:
        who, aim = staging.key(a.get("who")), staging.key(a.get("target"))
        if aim in groups:
            a = {**a, "target": groups[aim][0]}
        # One after another by a hair, as a crowd does.
        acts += [{**a, "who": w, "at": round(float(a.get("at") or 0) + 0.11 * i, 2)} for i, w in enumerate(groups[who])] if who in groups else [a]  # fmt: skip
    return sc | {"here": here, "acts": acts}


def _single(word: str) -> str:
    low = word.lower()
    if low in _ODD_PLURALS:
        return _ODD_PLURALS[low]
    if low.endswith("ies") and len(low) > 4:
        return low[:-3] + "y"
    return low[:-1] if low.endswith("s") and not low.endswith("ss") else low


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
        elif (shorthand.head(str(name or it.get("id"))) in _PEOPLE and not staging.creature_name(words)) or (
            words in casting.NAMES and not _known(words)
        ):  # fmt: skip
            who = staging.key(it.get("id") or words)
            told = f"{words.replace('-', ' ')}, {it.pop('wears', '')}"
            cast[who] = casting.dress({"id": who}, told, reel_id=reel_id)
            lists["people"].append({**it, "id": who})
        elif (words not in _SURROUNDINGS and not _is_land(words)) or it.get("svg"):
            lists["things"].append({**it, "thing": it.get("thing") or name or it.get("id")})
    return sc | lists


#: Every place has these; they are nothing to draw, and nothing to walk up to.
_SURROUNDINGS = {"wall", "walls", "floor", "ceiling", "ground", "sky", "room", "air", "background"}
#: What a place is made of. Listed as a thing it became a slab of "wet sand" standing in the desert.
_LIE_OF_THE_LAND = {
    "sand", "sea", "ocean", "shore", "shoreline", "tide", "waterline", "horizon", "mud", "grass", "lawn", "dirt",
    "soil", "pavement", "tarmac", "beach", "land", "landscape", "scenery", "wind", "breeze", "gust", "darkness", "sunlight",
}  # fmt: skip
_WHERE_ABOUTS = re.compile(r"(?:\s+(?:far|near|left|right|centre|center|behind|below|beyond|ahead|nearby|outside))+$")


def _is_land(name: Any) -> bool:
    plain = _WHERE_ABOUTS.sub("", staging.key(name).replace("-", " "))
    return bool(plain) and shorthand.head(plain) in _LIE_OF_THE_LAND


#: Words for several people at once: then nobody is standing about by accident.
_ALL_OF_THEM = re.compile(
    r"\b(?:everyone|everybody|crowd|crew|team|family|friends|audience|queue|group|neighbours|neighbors|"
    r"villagers|citizens|guests|customers|people|they all|all of them|the (?:two|three|four|five|others))\b"
)


def _onlookers(
    scenes: list[dict[str, Any]], script: list[dict[str, Any]], cast: dict[str, dict[str, Any]]
) -> None:
    """Sends home whoever has nothing to do in a scene that has enough going on without them.

    A `same` scene keeps everybody, so REEL_0058 ended up with four people in a row in front of
    the one thing it was about, and nobody could tell who to look at."""

    def called(it: dict[str, Any]) -> set[str]:
        return {staging.key(it.get("id")), staging.key(it.get("name"))} - {""}

    for i, sc in enumerate(scenes):
        acts = [a for a in sc.get("acts") or [] if staging.key(a.get("do")) not in ("", "idle")]
        busy = {staging.key(a.get("who")) for a in acts}
        spec = scriptwise.of(sc, i, script)
        told = f"{spec.get('action') or ''} {spec.get('said') or ''}".lower()
        if not busy or busy & shorthand.NOBODY_NEW or _ALL_OF_THEM.search(told):
            continue
        involved = busy | {staging.key(a.get("target")) for a in acts}
        involved |= {staging.key(s.get("on")) for s in sc.get("shots") or [] if isinstance(s, dict)}
        involved |= {w for it in sc["here"] if (w := shorthand.holder(it.get("where")))}
        people = [it for it in sc["here"] if any(n in cast and not cast[n].get("thing") for n in called(it))]  # fmt: skip
        for it in list(people):
            idle = not called(it) & involved and not (it.get("holding") or it.get("pose"))
            if len(people) > 2 and idle and not any(re.search(rf"\b{re.escape(n.replace('-', ' '))}\b", told) for n in called(it)):  # fmt: skip
                sc["here"] = [x for x in sc["here"] if x is not it]
                people = [x for x in people if x is not it]


#: What is done to a thing as easily as by somebody. Anything more (talking, waving) is a character.
_KNOCKED_ABOUT = {"spill", "droop", "spread", "flop", "sag", "bend", "dangle", "snap", "crumble", "drip", "pour", "curl", "scatter", "stick", "swing", "push", "pull", "shake", "lean", "roll", "tip", "slide", "sway", "wobble", "rock", "turn", "wink"}  # fmt: skip


def _somebody_or_not(scenes: list[dict[str, Any]], cast: dict[str, dict[str, Any]]) -> None:
    """A thing that is only pushed about stays a thing. A button carried in one scene grew a face
    and legs in the next, because "swing" had been written next to its name."""

    mine: dict[str, list[dict[str, Any]]] = {}
    things: dict[str, Any] = {}
    for sc in scenes:
        for it in sc["here"]:
            things.setdefault(staging.key(it.get("id") or it.get("name")), it.get("name"))
        for a in sc["acts"]:
            mine.setdefault(staging.key(a.get("who")), []).append(a)
    for name, acts in mine.items():
        if name in cast or staging.creature_name(name):
            continue
        if not staging.thing_name(name) and not staging.thing_name(things.get(name)):
            continue
        lively = [a for a in acts if staging.key(a.get("do")) not in ("", "idle") and not thing_move(a.get("do"))]  # fmt: skip
        if all(_KNOCKED_ABOUT & set(staging.verb_forms(staging.key(a.get("do")))) for a in lively):
            for a in lively:
                a["do"] = "shake"
                a.pop("target", None)
                a.pop("feeling", None)


_SEATS = {"bare-bed", "sofa", "armchair", "car-seat", "chair", "office-chair", "stool", "bench", "bed"}
_TABLES = {"table", "round-table", "desk"}
_PAYS = {"pay", "tip", "buy"}
_TILLS = {"till", "cash-register", "market-stall", "flower-stall", "counter", "ticket-booth"}
#: What kitchen and desk things stand on, and the things that do.
_TOPS = {"table", "round-table", "desk", "counter", "cooker", "nightstand", "drawers"}
_KEPT_UP = {
    "baking-tray",
    "fries",
    "chopping-board",
    "salt",
    "mug",
    "coffee",
    "tea-cup",
    "glass",
    "wine-glass",
    "bottle",
    "wine-bottle",
    "plate",
    "bowl",
    "pan",
    "pot",
    "kettle",
    "knife",
    "fork",
    "spoon",
    "whisk",
    "spatula",
    "ladle",
    "grater",
    "rolling-pin",
    "measuring-jug",
    "toaster",
    "blender",
    "scales",
    "colander",
    "oil",
    "ketchup",
    "jar",
    "honey",
    "milk",
    "butter",
    "juice",
    "flour-bag",
    "egg",
    "bread",
    "toast",
    "cake",
    "cupcake",
    "cookie",
    "pizza",
    "cheese",
    "salad",
    "tomato",
    "onion",
    "garlic",
    "carrot",
    "potato",
    "lemon",
    "apple",
    "banana",
    "avocado",
    "orange",
    "dough",
    "phone",
    "laptop",
    "tablet",
    "keyboard",
    "notebook",
    "paper",
    "pen",
    "pencil",
    "book",
    "books",
    "candle",
    "vase",
    "alarm-clock",
    "lamp",
    "desk-lamp",
    "photo-frame",
    "calculator",
    "envelope",
    "receipt",
    "cash",
    "coins",
}

#: Small things that other things lie on or in, when these are on something themselves.
_CARRIERS = {"chopping-board", "plate", "baking-tray", "bowl", "pan", "basket", "pot", "cake-stand", "book", "books"}  # fmt: skip

#: What people get in or on, and go along with (mounts.ts); on a treadmill they run on the spot.
_MOUNTS = {
    "bicycle", "motorbike", "scooter", "skateboard", "surfboard", "magic-carpet", "sled", "convertible", "car", "taxi",
    "boat", "trolley", "wheelbarrow", "wheelchair", "bath", "box", "bin", "cauldron", "basket", "laundry-basket",
    "hot-air-balloon", "swing", "treadmill",
}  # fmt: skip


def _who_and_what(
    acts: list[dict[str, Any]],
    present: list[dict[str, Any]],
    animals: list[dict[str, Any]],
    things: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """ "both laugh" is each of them laughing, and what somebody gives is in their hand."""

    people = [staging.key(p.get("id")) for p in present]
    beasts = [staging.key(a.get("id") or a.get("species")) for a in animals]
    held = set()
    out = []
    for a in _with_what(acts, people + beasts, things):
        who, aim = staging.key(a.get("who")), staging.key(a.get("target"))
        does = staging.action_name(a.get("do"))
        if who in ("both", "all", "everyone", "everybody", "they", "them") and people + beasts:
            group = (
                [*people, *beasts]
                if who in ("all", "everyone", "everybody") or not people
                else people
            )
            pair = len(group) == 2 and does in (*staging.CONTACT, "kiss", "cuddle")
            out += [{**a, "who": w} | ({"target": group[1 - n]} if pair else {}) for n, w in enumerate(group)]  # fmt: skip
            continue
        if who in ("he", "she", "lead") and people and who not in people:
            who = people[0]
            a = {**a, "who": who}
        if aim in ("both", "them", "all", "everyone", "he", "she", "her", "him", "other", "others"):
            a = {**a, "target": next((p for p in [*people, *beasts] if p != who), None)}
        elif aim in _SURROUNDINGS:
            up = aim in ("sky", "ceiling", "air")
            a = {k: v for k, v in a.items() if k != "target"}
            if up and does in ("look-down", "look-around", "peer", "point"):
                a["do"] = "point-up" if does == "point" else "look-up"
            elif does == "throw" and aim in ("floor", "ground"):
                a["do"] = "drop"
        elif does in ("pick-up", "take", "catch", "peel"):
            held.add(aim)
        elif does == "sigh" and staging.key(a.get("do")).startswith("lean") and aim in people:
            a = {**a, "do": "cuddle"}
        elif does == "drop" and staging.key(a.get("do")).startswith("crack") and "egg" in aim:
            # An egg is cracked into something, if there is anything to crack it into.
            into = next((t for t in things if staging.thing_name(t.get("thing")) in ("bowl", "pan", "fried-egg-pan", "measuring-jug")), None)  # fmt: skip
            egg = next((t for t in things if aim in _called(t)), None)
            if into and egg and egg is not into:
                egg["where"] = f"hand of {who}"
                egg.pop("at", None)
                a = {**a, "target": into.get("id") or into.get("thing")}
        elif _PAYS & set(staging.verb_forms(staging.key(a.get("do")))) and (aim in people or not aim) and len(people) > 1:  # fmt: skip
            # Money from one hand to another.
            to = aim or next((p for p in people if p != who), None)
            if not any(staging.key(t.get("where")) == f"hand of {who}".replace(" ", "-") for t in things):  # fmt: skip
                things.append({"id": f"{who}-cash", "thing": "cash", "where": f"hand of {who}"})
            a = {**a, "do": "give", "target": to}
        elif _PAYS & set(staging.verb_forms(staging.key(a.get("do")))) and aim not in people:
            # "pay > cactus": the money goes over the counter, not onto the cactus.
            if not any(staging.key(t.get("where")) == f"hand-of-{who}" for t in things) and aim not in held:  # fmt: skip
                things.append({"id": f"{who}-cash", "thing": "cash", "where": f"hand of {who}"})
            to = next((t for t in things if staging.thing_name(t.get("thing")) in _TILLS), None)
            a = {k: v for k, v in a.items() if k != "target"} | {"do": "hold-out"}
            if to:
                a["target"] = to.get("id") or to.get("thing")
        elif does in ("give", "hold-out") and aim not in people + beasts:
            it = next((t for t in things if aim in _called(t)), None)
            if it is not None:
                there = staging.key(it.get("where"))
                if not held & _called(it) and there not in ("", "floor") and not there.startswith("hand") and float(a.get("at") or 0) >= 0.9:  # fmt: skip
                    # Off the counter first, then over to whoever it is for.
                    out.append({"at": round(float(a["at"]) - 0.6, 2), "who": who, "do": "take", "target": aim})  # fmt: skip
                    held |= _called(it)
                if not held & _called(it) and not staging.key(it.get("where")).startswith("hand"):
                    it["where"] = f"hand of {who}"
                    it.pop("at", None)
                to = next((p for p in [*people, *beasts] if p != who), None)
                a = {**a, "target": to} if does == "give" and to else {**a, "do": "hold-out"}
        out.append(a)
    return out


#: Done with whatever is in the hand, so that is where the thing has to be first.
_FROM_THE_HAND = {"throw", "give", "put-down", "drop", "hold-out"}


def _with_what(
    acts: list[dict[str, Any]], everyone: list[str], things: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """ "Pour the mug > sink", "throw ball > dog", "hit nail with hammer": the thing named is the
    one used, and it is in the scene even if nobody listed it."""

    out = []
    for a in acts:
        using = staging.key(a.get("using"))
        who, does = staging.key(a.get("who")), staging.action_name(a.get("do"))
        a = {k: v for k, v in a.items() if k != "using"}
        if not using or who not in everyone:
            out.append(a)
            continue
        if using in everyone:
            out.append(a if a.get("target") else {**a, "target": using})
            continue
        it = next((t for t in things if using in _called(t)), None)
        kind = staging.thing_name(using)
        it = it or next((t for t in things if kind and kind in _called(t)), None)
        if it is None and kind is None:
            out.append(a)
            continue
        mine = f"hand-of-{who}"
        if it is None:
            it = {"id": using, "thing": kind}
            full = any(staging.key(t.get("where")) == mine for t in things)
            top = next((t for t in things if staging.thing_name(t.get("thing")) in _TOPS), None)
            it["where"] = (staging.key(top.get("id") or top.get("thing")) if top else "floor") if full else mine  # fmt: skip
            things.append(it)
        name = staging.key(it.get("id") or it.get("thing"))
        if does in _FROM_THE_HAND and staging.key(it.get("where")) != mine:
            at = float(a.get("at") or 0)
            took = any(staging.key(q.get("who")) == who and staging.key(q.get("target")) in _called(it) for q in out)  # fmt: skip
            if not took and at >= 0.7:
                out.append({"at": round(at - 0.6, 2), "who": who, "do": "take", "target": name})
            elif not took:
                it["where"] = f"hand of {who}"
                it.pop("at", None)
        out.append(a if does in _FROM_THE_HAND else {**a, "tool": name})
    return out


def _called(t: dict[str, Any]) -> set[str]:
    names = {staging.key(t.get(k)) for k in ("id", "thing", "name") if t.get(k)}
    return names | {n for n in map(staging.thing_name, names) if n}


#: Up where the sky is, not at head height.
_HEAVENLY = {"moon", "sun", "star", "cloud", "planet", "rainbow", "comet", "ufo", "aeroplane", "helicopter", "hot-air-balloon", "rocket", "kite"}  # fmt: skip


def _where_things_are(things: list[dict[str, Any]]) -> None:
    """In somebody's arms or lap is in their hands; on the ceiling is up in the air."""

    for t in things:
        where = staging.key(t.get("where"))
        if who := shorthand.holder(where):
            t["where"] = f"hand of {who}"
        elif (up := re.sub(r"^(?:up-)?(?:in|on|from)-(?:the-)?|^the-", "", where)) in ("ceiling", "sky"):  # fmt: skip
            t["where"] = "air"
            if up == "sky" and staging.thing_name(t.get("thing")) in _HEAVENLY:
                t["high"] = True
            if up != "sky" and staging.thing_name(t.get("thing")) in ("lamp", "bulb", "floor-lamp"):  # fmt: skip
                t["thing"] = "ceiling-lamp"
    # "salt", and nothing about where: nobody keeps it on the floor when there is a cooker.
    tops = [t for t in things if staging.thing_name(t.get("thing")) in _TOPS]
    for t in things:
        lost = staging.key(t.get("where")).removeprefix("in-")
        if lost and lost != staging.key(t.get("where")) and not staging.thing_name(lost) and not any(lost in _called(o) for o in things):  # fmt: skip
            t.pop("where")  # "chips in one layer": that is no place
        if t.get("where") or staging.thing_name(t.get("thing")) not in _KEPT_UP:
            continue
        # "tray on counter" says there is a counter, listed or not.
        spoken = (staging.key(o.get("where")).removeprefix("on-").removeprefix("the-") for o in things)  # fmt: skip
        top = next((w for w in spoken if staging.thing_name(w) in _TOPS or w == "front"), None)
        if tops and t is not tops[0]:
            t["where"] = staging.key(tops[0].get("id") or tops[0].get("thing"))
        elif not tops and top:
            t["where"] = top
    for t in things:
        # "x1.8" on a chip in the hand is the camera's job: that chip hid the cook.
        if shorthand.holder(staging.key(t.get("where"))) and float(t.get("size") or 1) > 1.25:
            t["size"] = 1.25


def _settle(
    present: list[dict[str, Any]],
    things: list[dict[str, Any]],
    acts: list[dict[str, Any]],
    cast: dict[str, dict[str, Any]],
) -> None:
    """Whoever is on the sofa sits on it. Two people at a table sit either side of it, and the
    table is in front of their knees."""

    tables: dict[str, list[dict[str, Any]]] = {}
    for p in present:
        who = staging.key(p.get("id"))
        # Typing on what stands on the desk is done sitting at the desk.
        keys = next((a.get("target") for a in acts if staging.key(a.get("who")) == who and staging.action_name(a.get("do")) == "type"), None)  # fmt: skip
        it = next((t for t in things if keys and staging.key(keys) in _called(t)), None)
        under = staging.key((it or {}).get("where")).removeprefix("on-").removeprefix("the-")
        at_it = p.get("how") == "at" and staging.key(p.get("where")).removeprefix("the-") == under
        if it and staging.thing_name(under) in _TABLES and (not p.get("where") or at_it):
            p.update(where=under, how="at", _screen=it)
        where = staging.key(p.get("where"))
        if not where or cast.get(who, {}).get("thing"):
            continue
        base = where.removeprefix("in-").removeprefix("on-").removeprefix("the-")
        it = next((t for t in things if base in _called(t)), None)
        kind = staging.thing_name(it.get("thing") if it else base)
        if (kind in _SEATS or kind in _MOUNTS) and p.get("how") in (None, "at"):
            if it is None:
                it = {"id": base, "thing": kind, "where": "floor", "at": p.get("at")}
                things.append(it)
            p["_place"] = staging.key(it.get("id") or it.get("thing"))
        elif p.get("how") == "under" and _roomy_below(kind):
            # The mechanic under the car: on their back, legs sticking out.
            if it is None:
                it = {"id": base, "thing": kind, "where": "floor", "at": p.get("at")}
                things.append(it)
            p["_place"] = f"under-{staging.key(it.get('id') or it.get('thing'))}"
        elif p.get("how") == "at" and kind in _TABLES:
            tables.setdefault(base, []).append(p)
        elif p.get("how") == "behind" and (it is not None or (staging.THINGS.get(kind or "") or {}).get("holds")):  # fmt: skip
            if it is None:
                it = {"id": base, "thing": kind, "at": p.get("at")}
                things.append(it)
            if it.get("ahead"):
                continue
            it["ahead"] = True
            if p.get("at") is None and it.get("at") is not None:
                p["at"] = it["at"]
            it["at"] = p["at"] = _x(p.get("at"), 540.0)
            others = [q for q in present if q is not p and q.get("how") != "behind"]
            if others:
                # A shop: the one who serves behind the counter, whoever is buying at the end of it.
                spec = staging.THINGS.get(kind or "") or {}
                it["size"] = it.get("size") or min(1.0, 560 / float(spec.get("w") or 560))
                half = float(spec.get("w") or 560) * float(it["size"]) / 2
                left = it["at"] >= 540
                it["at"] = p["at"] = 1010 - half if left else 70 + half
                for n, q in enumerate(others):
                    if abs(_x(q.get("at"), 540.0) - it["at"]) < half + 100:
                        q["at"] = it["at"] + (half + 110 + 150 * n) * (-1 if left else 1)
    for base, people in tables.items():
        table = next((t for t in things if base in _called(t)), None)
        if table is None:
            table = {"id": base, "thing": base}
            things.append(table)
        spec = staging.THINGS.get(staging.thing_name(table.get("thing")) or "") or {}
        table["size"] = table.get("size") or 0.8
        table["where"], table["ahead"] = "floor", True
        reach = float(spec.get("w") or 500) * float(table["size"]) / 2 + 75
        if len(people) > 1:
            people = sorted(people, key=lambda p: _x(p.get("at"), 540.0))
            table["at"] = 540
            sides = [540 - reach, 540 + reach]
        else:
            x = _x(people[0].get("at"), 330.0)
            side = 1 if x < 541 else -1
            x = 540 - side * min(abs(540 - x), 260)
            table["at"], sides = x + side * reach, [x]
        for p, x in zip(people, sides, strict=False):
            p["at"] = x
            if p.get("_screen") is not None:
                p["_screen"]["at"] = x + (165 if x < 541 else -165)
            who = staging.key(p["id"])
            if any(staging.action_name(a.get("do")) == "sit" and a.get("target") and staging.key(a.get("who")) == who for a in acts):  # fmt: skip
                continue
            p["_place"] = f"{who}-chair"
            things.append({"id": f"{who}-chair", "thing": "chair", "where": "floor", "at": x})


#: What people stand under, not lie under.
_SHELTERS = {
    "umbrella", "tent", "bridge", "tornado", "wave", "volcano", "mountain", "washing-line", "goal", "shed", "factory",
    "greenhouse", "gate", "bush", "pan", "fried-egg-pan", "monitor", "tv",
}  # fmt: skip


def _roomy_below(kind: str | None) -> bool:
    """Can somebody lie under it? Not under an umbrella or a tree, which they stand under."""

    if kind in _SHELTERS:
        return False
    spec = staging.THINGS.get(kind or "") or {}
    stands = spec.get("sits", "stand") == "stand"
    return stands and float(spec.get("w") or 0) >= 300 and float(spec.get("h") or 0) <= 640


def _swims(it: dict[str, Any], sc: dict[str, Any], acts: list[dict[str, Any]]) -> bool:
    """Is this fish somebody in the scene, or something on a plate?"""

    kind = staging.creature_name(it.get("species") or it.get("thing") or it.get("id"))
    if kind not in staging.CATCHES:
        return False
    names = {staging.key(it.get(k)) for k in ("id", "species", "thing") if it.get(k)}
    return (
        places.where(sc.get("place"))[0] == "underwater"
        or staging.key(it.get("where")) in ("air", "water", "in-water")
        or any(staging.key(a.get("who")) in names for a in acts)
    )


def _off_the_set(
    made: dict[str, Any],
    everyone: list[dict[str, Any]],
    acts: list[dict[str, Any]],
    things: list[dict[str, Any]],
) -> None:
    """The hospital bed of "plant hospital: hospital bed @centre" is scenery until somebody lies
    on it. Then it is a thing like any other, in the same spot."""

    def bare(raw: Any) -> str:
        return re.sub(r"^(?:in|on|under|behind|at)-|^the-", "", staging.key(raw))

    wanted = {bare(it.get("where")) for it in everyone} | {staging.key(a.get("target")) for a in acts}  # fmt: skip
    wanted |= {name for t in things for name in _called(t)}
    kinds = {staging.thing_name(w): w for w in wanted if w}
    for part in list(made.get("set") or []):
        kind = part.get("thing")
        if kind not in kinds or int(part.get("many") or 1) > 1 or part.get("far"):
            continue
        made["set"].remove(part)
        listed = next((t for t in things if kind in _called(t)), None)
        if listed is None:
            things.append({"id": kinds[kind], "thing": kind, "at": part.get("at"), "where": part.get("on") or "floor"})  # fmt: skip
        elif listed.get("at") is None and not listed.get("where"):
            listed["at"] = part.get("at")


def _in_their_hands(
    present: list[dict[str, Any]],
    animals: list[dict[str, Any]],
    things: list[dict[str, Any]],
    acts: list[dict[str, Any]],
    cast: dict[str, dict[str, Any]],
) -> None:
    """The chips the whole reel is about are in the cast, and they are still chips: what
    somebody holds, and what never does a thing itself, has no face and no legs."""

    busy = {staging.key(a.get("who")) for a in acts}
    for p in list(present):
        # "orchid in founder's arms", and the orchid does nothing: it is only carried.
        name, where = staging.key(p.get("id")), staging.key(p.get("where"))
        look = cast.get(name, {})
        if look.get("thing") and shorthand.holder(where):
            present.remove(p)
            it = {k: v for k, v in look.items() if k != "face"} | {"id": name, "where": p["where"]}
            it |= {k: p[k] for k in ("sag", "perks") if k in p}
            if name in busy:
                # It has its say from there: in somebody's arms, but still somebody.
                it["acts"] = [a for a in acts if staging.key(a.get("who")) == name]
                acts[:] = [a for a in acts if staging.key(a.get("who")) != name]
            things.append(it)
    for p in [*present, *animals]:
        name = staging.key(p.get("holding"))
        look = cast.get(name, {})
        if not look.get("thing") or name in busy:
            continue
        kind = look["thing"]
        p.pop("holding")
        it = next((t for t in things if name in _called(t)), None)
        if it is None:
            it = {"id": name, "thing": kind}
            things.append(it)
        it["where"] = f"hand of {staging.key(p.get('id') or p.get('species'))}"
        it.pop("at", None)
        it.update({k: look[k] for k in ("svg", "w", "h", "colors", "says", "size") if look.get(k) is not None and it.get(k) is None})  # fmt: skip


def _ropes(
    everyone: list[dict[str, Any]], things: list[dict[str, Any]], acts: list[dict[str, Any]]
) -> None:
    """Somebody on a rope is hanging from it: it comes down from above, not coiled on the floor."""

    on = {re.sub(r"^(?:in|on)-|^the-", "", staging.key(p.get("where"))) for p in everyone}
    on |= {staging.key(a.get("target")) for a in acts if re.search(r"climb|swing|slide|dangle|hang|abseil|descend", str(a.get("do")).lower())}  # fmt: skip
    ropes = [t for t in things if staging.thing_name(t.get("thing")) == "rope"]
    if "rope" in on and not ropes:
        ropes = [{"id": "rope", "thing": "rope"}]
        things += ropes
    for t in ropes:
        if on & (_called(t) | {"rope"}) and "climbing-rope" in staging.THINGS:
            t.update(thing="climbing-rope", where="air")
            if t.get("at") is None:
                t["at"] = next((p["at"] for p in everyone if p.get("at") is not None and "rope" in staging.key(p.get("where"))), None)  # fmt: skip


#: What a sky has by itself, and when.
_OVERHEAD = {"moon": ("night",), "star": ("night",), "sun": ("day", "dawn", "dusk", ""), "cloud": ("day", "dawn", "dusk", "")}  # fmt: skip


def _one_moon(
    sc: dict[str, Any],
    place: str | None,
    made: dict[str, Any] | None,
    things: list[dict[str, Any]],
    acts: list[dict[str, Any]],
) -> None:
    """A night sky has a moon in it already."""

    if not staging.outside({"world": place, "made": made} if made else {"world": place}):
        return
    time = staging.key(sc.get("time"))
    used = {staging.key(a.get(k)) for a in acts for k in ("who", "target")}
    for t in list(things):
        kind = staging.thing_name(t.get("thing"))
        if time in _OVERHEAD.get(kind or "", ()) and not used & _called(t) and not t.get("says"):
            things.remove(t)


def _what_happens_to(
    who: str, acts: list[dict[str, Any]], *, thing: bool
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """What somebody does, and what just happens to them: smoke from the ears, seeing stars."""

    does, happens = [], []
    for a in acts:
        plain = staging.key(a.get("do"))
        alone = not a.get("target") and not a.get("tool")
        what = staging.happening(plain, thing=thing) if alone else None
        if plain == "explode" and not thing:
            what = "steam"
        elif what and not thing and what != "steam" and staging.action_name(plain):
            what = None
        if what is None or plain == "explode" and not thing:
            does.append(a)
        if what is None:
            continue
        happens.append({"at": a.get("at") or 0, "do": what})
        if plain == "explode" and not thing:
            continue
        if a.get("feeling"):
            does.append({**a, "do": "idle", "target": None})
    return does, happens


def _put_out(happens: list[dict[str, Any]], acts: list[dict[str, Any]], names: set[str]) -> None:
    """A fire burns until somebody has the extinguisher on it, and then it smokes."""

    for h in list(happens):
        if h.get("do") not in staging.LASTING or h.get("seconds"):
            continue
        by = next((float(a.get("at") or 0) for a in acts if staging.key(a.get("target")) in names and staging.puts_out(a.get("do")) and float(a.get("at") or 0) > float(h["at"])), None)  # fmt: skip
        if by is None:
            continue
        h["seconds"] = round(by + 0.9 - float(h["at"]), 2)
        if h["do"] == "burn":
            happens.append({"at": round(by + 0.7, 2), "do": "smoke"})


def _scene(sc: dict[str, Any], index: int, cast: dict[str, dict[str, Any]]) -> dict[str, Any]:
    layers: list[dict[str, Any]] = []
    acts = [a for a in sc.get("acts") or [] if isinstance(a, dict)]
    animals = [dict(a) for a in sc.get("animals") or [] if isinstance(a, dict)]
    present = [dict(p) for p in sc.get("people") or [] if isinstance(p, dict) and p.get("id")]
    things = [t for t in sc.get("things") or [] if isinstance(t, dict)]

    place, made = places.where(sc.get("place"))
    for t in (made or {}).pop("undrawn", []):
        # A thing of the place that nobody has drawn gets a drawing like any other thing,
        # unless it is the ground they stand on or already here under another name.
        kind = shorthand.head(str(t.get("thing") or "")) or None
        if _is_land(t.get("thing")) or any(
            kind and kind in (shorthand.head(str(x.get("thing") or "")), staging.key(x.get("id")))
            for x in things
        ):
            continue
        things.append({"id": staging.key(t["thing"]), **t, "where": t.pop("on", None)})
    _in_their_hands(present, animals, things, acts, cast)
    if made:
        _off_the_set(made, [*present, *animals, *things], acts, things)
    _where_things_are(things)
    _ropes([*present, *animals], things, acts)
    _one_moon(sc, place, made, things, acts)
    acts = _who_and_what(acts, present, animals, things)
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
        busy = {staging.key(t.get("id")), staging.key(name)} & {
            staging.key(a.get("who")) for a in acts
        }
        if not staging.thing_name(name) or busy or _swims(t, sc, acts):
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
    _pull_up_a_chair(present, things, acts)
    _settle(present, things, acts, cast)
    _held_low(acts, things)
    things += _under(sc, present, animals, things, cast)
    acts = _comings_and_goings(acts, present, animals, cast, things)
    holding = {
        staging.key(t.get("where")).removeprefix("hand-of-").removeprefix("hand-"): t
        for t in things
        if staging.key(t.get("where")).startswith("hand")
    }
    # Whoever is on somebody's shoulder needs no room of their own.
    aboard = [p for p in present if (p.get("aboard") or {}).get("on")]
    present = [p for p in present if p not in aboard]
    spots = _spread(len(present))
    for p in present:
        # On top of something: right above it, unless somebody said where.
        base = next((t for t in things if t.get("at") is not None and staging.key(p.get("where")) in (staging.key(t.get("id")), staging.key(t.get("thing")))), None)  # fmt: skip
        if base and p.get("at") is None:
            p["at"] = base["at"]
    xs = [_x(p.get("at"), spots[n]) for n, p in enumerate(present)]
    _elbow_room(present, xs, acts)
    _make_room(things, [p.get("_spot", x) for p, x in zip(present, xs, strict=True)], present)
    layers += [_thing(t) for t in things]
    present += aboard
    xs += [540.0] * len(aboard)
    for n, p in enumerate(present):
        who = staging.key(p["id"])
        look = {k: v for k, v in (cast.get(who) or {}).items() if v is not None}
        mine = [
            a for a in acts if staging.key(a.get("who")) == who or (not a.get("who") and n == 0)
        ]
        mine, happens = _what_happens_to(who, mine, thing=bool(look.get("thing")))
        _put_out(happens, acts, {who})
        for a in mine:
            if staging.action_name(a.get("do")) == "comb-hair" and not a.get("target") and len(present) > 1:  # fmt: skip
                a["target"] = who  # their own hair, not that of whoever is next to them
        if (
            mine
            and float(mine[0].get("at") or 0) > 0.6
            and any(float(a.get("at") or 0) < 0.6 for a in acts if a not in mine)
        ):
            # The first thing somebody does starts with the scene. Here it is a reaction to what
            # somebody else is doing, so it waits.
            mine = [{"at": 0, "do": "idle", "feeling": p.get("feeling")}, *mine]
        if p.get("pose") and (not mine or float(mine[0].get("at") or 0) > 0.3 or staging.key(mine[0].get("do")) == "idle"):  # fmt: skip
            # "leo asleep on sofa": that is how the scene finds them.
            rest = mine[1:] if mine and staging.key(mine[0].get("do")) == "idle" else mine
            mine = [{"at": 0, "do": p["pose"], "feeling": p.get("feeling") or (mine[0] if mine else {}).get("feeling")}, *rest]  # fmt: skip
        if p.get("_place") and not look.get("thing"):
            mine = _seated(p["_place"], mine, things)
        others = [x for m, x in enumerate(xs[: len(xs) - len(aboard)]) if m != n]
        facing = p.get("facing")
        if facing not in ("left", "right"):
            toward = (sum(others) / len(others)) if others else 540.0
            facing = "left" if xs[n] > toward + 30 else "right"
        layer: dict[str, Any] = {
            **look,
            **casting.today(p.get("wears") or "", {**look, "id": who}),
            "kind": "character",
            "id": who,
            "x": xs[n] - 210,
            "y": staging.FEET - 800 * float(p.get("tall") or 820) / 820,
            "w": 420,
            "h": float(p.get("tall") or 820),
            "facing": facing,
            "effect": "none",
            "actions": [_act(a) for a in mine]
            or [_act({"do": "idle", "feeling": p.get("feeling")})],
        }
        if happens:
            layer["fx"] = happens
        if p.get("delay"):
            # Everything they do is counted from when they turn up.
            layer["delay"] = p["delay"]
            for a in layer["actions"]:
                a["at"] = round(max(0.0, float(a["at"]) - p["delay"]), 2)
        if p.get("bathing"):
            # Nobody baths in the jumper they had on in the kitchen.
            layer |= {"outfit": "tank", "top_color": look.get("skin") if look.get("lashes") is False else "#f4f1ea"}  # fmt: skip
        layer |= {k: p[k] for k in ("sag", "perks", "wrap", "aboard", "glove") if p.get(k) is not None}
        if p.get("_place"):
            layer["place"] = p["_place"]
        elif p.get("pose") == "lie" or (staging.key(p.get("where")) == "floor" and any(staging.action_name(a.get("do")) in ("lie", "sleep") for a in mine)):  # fmt: skip
            layer["place"] = "ground"  # "him on floor", and he lies down: not in the bed
        if look.get("thing"):
            layer = _living(layer, look, p)
        if p.get("holding") and who not in holding:
            layer["prop"] = p["holding"]
        layers.append(layer)
    for n, a in enumerate(animals):
        who = staging.key(a.get("id") or a.get("species"))
        a = {**cast.get(who, {}), **{k: v for k, v in a.items() if v is not None}}
        w = 380 * float(a.get("size") or 1)
        does, happens = _what_happens_to(who, [q for q in acts if staging.key(q.get("who")) == who], thing=False)  # fmt: skip
        base = staging.key(a.get("where")).removeprefix("in-").removeprefix("on-")
        under = next((t for t in things if base and base in _called(t)), None)
        if a.get("at") is None and under is not None:
            a["at"] = under.get("at")
        layers.append(
            {
                "kind": "animal",
                "id": who,
                "species": a.get("species") or who,
                "place": a.get("where"),
                "expression": staging.feeling(a.get("feeling")),
                "x": _x(a.get("at"), 760.0 if present else 540.0 + 220 * n) - w / 2,
                "y": staging.FEET + 10 - w * 0.8,
                "w": w,
                "color": a.get("color"),
                "accent": a.get("accent"),
                "prop": a.get("holding"),
                "facing": a.get("facing") or ("left" if present else "right"),
                "comes": a.get("comes"),
                "actions": [_act(q) for q in does],
                **({"fx": happens} if happens else {}),
            }
        )
    layers += [la for la in sc.get("layers") or [] if isinstance(la, dict)]
    back = sc.get("background") if isinstance(sc.get("background"), dict) else None
    if place or made:
        background: dict[str, Any] = {"kind": "world", "world": place or places.NAME}
        if made:
            background["made"] = made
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
        **({"footage": True} if sc.get("footage") else {}),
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
    queue = [*present, *animals, *things]
    for it in queue:
        on = staging.key(it.get("where")).removeprefix("on-").removeprefix("the-")
        under = "floor"
        if "-on-" in on and on not in here:
            # "garlic on chopping board on table": the board is on the table, and both are there.
            on, _, under = on.partition("-on-")
            it["where"] = on
        on = on.removeprefix("in-")
        name = staging.thing_name(on)
        if not name or on in here or name in here or staging.key(sc.get("front")) == on:
            continue
        if (staging.THINGS.get(name) or {}).get("holds") or (
            under != "floor" and name in _CARRIERS
        ):
            if under == "floor" and (staging.THINGS.get(name) or {}).get("sits") == "wall":
                under = "wall"
            more.append({"id": on, "thing": name, "where": under, "at": it.get("at")})
            queue.append(more[-1])
            here |= {on, name}
    return more


def _no_wall_between(told: list[dict[str, Any]], cast: dict[str, dict[str, Any]]) -> None:
    """`front: desk` is for one person behind a desk. With two who talk it was a brown wall over
    half the picture, with the thing the reel was about lost behind it: they stand at one."""

    people = _people_of(cast)
    wide = False
    for sc in told:
        if not sc.get("same"):
            wide = False
        front = staging.thing_name(sc.get("front"))
        if front not in _TABLES | {"counter"}:
            continue
        wide = wide or sum(staging.key(it.get("id")) in people for it in sc["here"]) > 1
        if not wide:
            continue
        sc["front"] = None
        if not any(front in _called(it) for it in sc["here"]):
            sc["here"].append({"id": front, "name": front, "thing": front, "where": "floor", "at": "centre"})  # fmt: skip
        for it in sc["here"]:
            if staging.key(it.get("where")) == "front":
                it["where"] = front


def _show_the_thing(told: list[dict[str, Any]], cast: dict[str, dict[str, Any]]) -> None:
    """The cut to a face takes in the thing that has just turned up, and so does the last picture.

    Every scene of a cheaper plan went "everybody, then close on him", so the laptop taped down to
    a strip, which was the joke, was only ever seen past somebody's ear."""

    people = _people_of(cast)
    seen: set[str] = set()
    for n, sc in enumerate(told):
        if not sc.get("same"):
            seen = set()
        here = {staging.key(it.get("id")): it for it in sc["here"]}
        small = [w for w, it in here.items() if w and w not in people and not _furniture(it)]
        fresh = [w for w in small if w not in seen]
        seen |= set(small)
        shots = [s for s in sc.get("shots") or [] if isinstance(s, dict)]
        if not shots or any(staging.key(s.get("on")) in small for s in shots):
            continue  # it has a picture of its own
        cut = shots[-1]
        who = staging.key(cut.get("on"))
        if who not in people or cut.get("size") not in ("close", "extreme"):
            continue
        used = [staging.key(a.get(k)) for a in sc["acts"] for k in ("target", "tool") if a.get(k)]
        wanted = [w for w in used if w in fresh] + fresh
        if n == len(told) - 1:
            wanted += [w for w in used if w in small]
        if wanted:
            cut["size"], cut["on"] = "medium", f"{who}+{wanted[0]}"


def _furniture(it: dict[str, Any]) -> bool:
    kind = staging.thing_name(it.get("thing")) or ""
    if kind in {"fridge", "oven", "cooker", "door", "sink", "chair", "stool", "lamp", "plant"}:
        return True
    size = staging.THINGS.get(kind) or {}
    return float(size.get("w") or 0) >= 300 or float(size.get("h") or 0) >= 330


#: How far apart two people stand who talk: both faces whole, and what they hold in front of
#: themselves and not of the other.
_TALKING = (330.0, 750.0)
#: The same with something on the table between them that we are meant to look at.
_ACROSS = (285.0, 815.0)


def _face_to_face(told: list[dict[str, Any]], cast: dict[str, dict[str, Any]]) -> None:
    """Two people who share a place keep a talking distance from each other for as long as they
    are in it. "@centre" and "@right" is shoulder to shoulder: one of them, or what is in a hand,
    hides the other. Whatever one of them sits on moves with them."""

    runs: list[list[dict[str, Any]]] = []
    for sc in told:
        if runs and sc.get("same"):
            runs[-1].append(sc)
        else:
            runs.append([sc])
    for run in runs:
        spots: dict[str, float] = {}
        for sc in run:
            for it in sc["here"]:
                who = staging.key(it.get("id"))
                if who in cast and not cast[who].get("thing") and not cast[who].get("species"):
                    if it.get("at") is not None:
                        spots.setdefault(who, _x(it["at"], 540.0))
                    else:
                        spots.setdefault(who, -1.0)
        if len(spots) != 2 or -1.0 in spots.values():
            continue  # nobody said where: they are spread out anyway
        (a, xa), (b, xb) = sorted(spots.items(), key=lambda kv: kv[1])
        between = any(
            staging.thing_name(it.get("where")) in _TABLES | {"counter"} and not _furniture(it)
            for sc in run
            for it in sc["here"]
        )
        left, right = _ACROSS if between else _TALKING
        if not 1 <= xb - xa < right - left:
            continue
        by = {a: left - xa, b: right - xb}
        for sc in run:
            seats = {}
            for who in (a, b):
                them = next((it for it in sc["here"] if staging.key(it.get("id")) == who), {})
                on = [them.get("where")] + [x.get("target") for x in sc["acts"] if staging.key(x.get("who")) == who and staging.action_name(x.get("do")) in ("sit", "lie", "sleep")]  # fmt: skip
                seats.update({staging.key(x).removeprefix("on-").removeprefix("the-"): who for x in on if x})  # fmt: skip
            for it in sc["here"]:
                who = staging.key(it.get("id"))
                who = who if who in by else next((seats[n] for n in _called(it) if n in seats), "")
                if who and it.get("at") is not None and abs(_x(it["at"], 540.0) - spots[who]) < 60:
                    it["at"] = spots[who] + by[who]


def _seated(
    place: str, mine: list[dict[str, Any]], things: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """ "her on sofa" is sitting on it when the scene opens, whatever she does there. She stood in
    front of it. Lying on a sofa is curled up on it: a bed used to appear in the living room."""

    seat = next((t for t in things if place in _called(t)), None)
    if seat is None or staging.thing_name(seat.get("thing")) not in _SEATS - {"bed"}:
        return mine
    mine = [{**a, "do": "sit", "target": place} if staging.action_name(a.get("do")) == "lie" else a for a in mine]  # fmt: skip
    first = mine[0] if mine else {}
    does = staging.action_name(first.get("do")) or staging.key(first.get("do"))
    if float(first.get("at") or 0) <= 0.3 and (does == "sit" or does in shorthand.GETS_UP):
        return mine
    return [{"at": -1, "do": "sit", "target": place}, *mine]


def _pull_up_a_chair(
    present: list[dict[str, Any]], things: list[dict[str, Any]], acts: list[dict[str, Any]]
) -> None:
    """ "boss sit > desk" is a chair at his side of it. He used to walk into the middle of the desk
    and sit down there, on top of whoever was talking to him."""

    for a in acts:
        aim = staging.key(a.get("target"))
        if staging.action_name(a.get("do")) != "sit" or not aim:
            continue
        table = next((t for t in things if aim in _called(t)), None)
        kind = staging.thing_name(table.get("thing") if table else aim)
        if kind not in _TABLES | {"counter"}:
            continue
        who = staging.key(a.get("who"))
        chair = f"{who}-chair"
        them = next((p for p in present if staging.key(p.get("id")) == who), {})
        on = staging.key(them.get("where")).removeprefix("on-")
        if staging.thing_name(on) in _SEATS:
            a["target"] = on  # in it already
            continue
        if not any(chair in _called(t) for t in things):
            things.append({"id": chair, "thing": "chair", "where": "floor", "at": _x(them.get("at"), 330.0)})  # fmt: skip
        a["target"] = chair


#: What is worth holding up over your head. Anything else held up there is in front of a face.
_HELD_HIGH = {"trophy", "barbell", "dumbbell", "kettlebell", "medal", "flag", "crown", "umbrella", "sign", "weight", "weights", "baby"}  # fmt: skip


def _held_low(acts: list[dict[str, Any]], things: list[dict[str, Any]]) -> None:
    """ "her lift > pyjama bottoms" shows them to us, and her face with them."""

    for a in acts:
        if staging.action_name(a.get("do")) != "lift" or not a.get("target"):
            continue
        name = staging.key(a["target"])
        it = next((t for t in things if name in _called(t)), {})
        kinds = {name.rsplit("-", 1)[-1], staging.thing_name(it.get("thing") or name)}
        if not kinds & _HELD_HIGH:
            a["do"] = "hold-out"


def _elbow_room(
    present: list[dict[str, Any]], xs: list[float], acts: list[dict[str, Any]]
) -> None:
    """Two people never stand, or stop, on the same spot: one of them would hide the other."""

    if len(present) != 2:
        return
    apart = 260.0
    free = [not p.get("_place") and not p.get("_spot") and p.get("how") is None and 0 < x < 1080 for p, x in zip(present, xs, strict=True)]  # fmt: skip
    if abs(xs[0] - xs[1]) < 200 and any(free):
        n = 1 if free[1] else 0
        other = xs[1 - n]
        side = 1 if xs[n] > other or (xs[n] == other and other <= 540) else -1
        if not 100 <= other + side * apart <= 980:
            side = -side
        xs[n] = present[n]["at"] = other + side * apart
    for n, p in enumerate(present):
        there = present[1 - n].get("_spot", xs[1 - n])
        if any(staging.key(a.get("who")) == staging.key(present[1 - n].get("id")) and a.get("to") is not None for a in acts):  # fmt: skip
            continue  # both on the move: the drawing sees to it
        for a in acts:
            if staging.key(a.get("who")) != staging.key(p.get("id")) or a.get("to") is None or a.get("target"):  # fmt: skip
                continue
            to = _x(a["to"], 540.0)
            if 0 < to < 1080 and abs(to - there) < 220:
                side = 1 if xs[n] > there else -1
                if not 100 <= there + side * apart <= 980:
                    side = -side
                a["to"] = there + side * apart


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
    things: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """ "Then a spider" means there was no spider before: whoever arrives starts out of the
    picture and comes in when they are told to, and whoever leaves ends up out of it."""

    door = next((t for t in things if staging.thing_name(t.get("thing")) == "door"), None)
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
        if door and who not in beasts and put in ("", "floor", "ground", "door", "doorway"):  # fmt: skip
            # Through the door, once it is open.
            if door.get("at") is None:
                here = [_x(p.get("at"), 540.0) for p in present if p is not them]
                door["at"] = 760.0 if sum(here) <= 560.0 * len(here) else 320.0
            opens = [float(m.get("at") or 0) for m in door.get("moves") or [] if m.get("do") == "open"]  # fmt: skip
            opens += [float(q.get("at") or 0) + 0.3 for q in acts if staging.action_name(q.get("do")) == "open" and staging.key(q.get("target")) in _called(door)]  # fmt: skip
            when = float(a.get("at") or 0)
            if not opens:
                opens = [max(0.0, when - 0.2)]
                door["moves"] = [*(door.get("moves") or []), {"at": opens[0], "do": "open"}]
            them["at"] = _x(door["at"], 760.0)
            them["delay"] = round(max(when, min(opens) + 0.24), 2)
            continue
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


_ALSO_MOVES = {w: move for move, words in _THING_DOES.items() for w in words.split()}


def thing_move(name: Any) -> str | None:
    """What happens to a thing, in the words the drawing knows: a phone that buzzes shakes."""

    for form in staging.verb_forms(staging.key(name)):
        if form in THING_MOVES:
            return form
        if form in _ALSO_MOVES:
            return _ALSO_MOVES[form]
    return staging.happening(name, thing=True)


def _moves_of(do: str, kind: str | None) -> list[str]:
    """A candle that burns is lit; a phone that rings shakes too; what explodes is gone."""

    if do in ("burn", "sparkle") and (kind in _LIT or (staging.THINGS.get(kind or "") or {}).get("lit")):  # fmt: skip
        return ["on"]
    return {"ring": ["ring", "shake"], "spark": ["spark", "shake"], "explode": ["explode", "vanish"], "crumble": ["crumble", "vanish"]}.get(do, [do])  # fmt: skip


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
            if not mine and staging.key(t.get("where")).startswith("hand"):
                continue  # in somebody's hand it is only a thing
            # The same thing listed twice, as itself and as furniture.
            things.remove(t)
            if name not in here:
                present.append({"id": name, "at": t.get("at"), "where": t.get("where")} | {k: t[k] for k in ("sag", "perks") if k in t})  # fmt: skip
                here.add(name)
            continue
        if not mine or name in cast:
            continue
        kind = t.get("thing") or name
        does = [thing_move(a.get("do")) for a in mine]
        if not t.get("svg") and staging.creature_name(kind) and not (staging.thing_name(kind) and all(does)):  # fmt: skip
            continue  # an animal, whichever list it is in
        if all(does):
            for a, do in zip(mine, does, strict=True):
                a["do"] = do
            moves = t["moves"] = list(t.get("moves") or [])
            for a in mine:
                at = float(a.get("at") or 0)
                there = {"x": _x(a["to"], 540.0)} if a.get("to") is not None else {}
                for n, do in enumerate(_moves_of(a["do"], staging.thing_name(kind))):
                    # Gone behind the flash, not before it.
                    moves.append(
                        {"at": round(at + 0.12 * (n and do == "vanish"), 2), "do": do} | there
                    )
            for a in mine:
                acts.remove(a)
            _put_out(moves, acts, _called(t))
            continue
        things.remove(t)
        cast[name] = {k: t[k] for k in ("svg", "w", "h", "colors", "says", "size") if t.get(k) is not None} | {"id": name, "thing": t.get("thing")}  # fmt: skip
        present.append({"id": name, "at": t.get("at"), "where": t.get("where")} | {k: t[k] for k in ("sag", "perks") if k in t})  # fmt: skip
        here.add(name)
    for a in acts:
        who = staging.key(a.get("who"))
        if who and who not in cast and who not in here and staging.thing_name(who) and not staging.creature_name(who):  # fmt: skip
            cast[who] = {"id": who, "thing": who}
    return cast


def _living(layer: dict[str, Any], look: dict[str, Any], here: dict[str, Any]) -> dict[str, Any]:
    """The layer of a thing that is somebody (toon/alive.ts)."""

    keep = ("kind", "id", "x", "y", "w", "h", "facing", "effect", "actions", "accessory", "accent", "shoe_color", "delay", "fx", "sag", "perks")  # fmt: skip
    out = {k: layer[k] for k in keep if k in layer}
    out["being"] = look["thing"]
    for name in ("colors", "says", "size"):
        if look.get(name) is not None:
            out[name] = look[name]
    if look.get("colors"):
        out["colors"] = _in_order(look["thing"], look["colors"])
    if look.get("svg"):
        out["markup"] = look["svg"]
        out["mw"], out["mh"] = look.get("w") or 300, look.get("h") or 300
        if look.get("face"):
            out["face_at"] = look["face"]
    if here.get("where"):
        out["place"] = staging.key(here["where"])
    return out


def _in_order(kind: Any, colours: list[str]) -> list[str]:
    """A potted plant said to be green has green leaves, not a green pot."""

    if staging.thing_name(kind) != "plant":
        return colours

    def green(c: str) -> int:
        m = re.fullmatch(r"#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})", str(c).lower())
        return 2 * int(m[2], 16) - int(m[1], 16) - int(m[3], 16) if m else -999

    leaves = max(colours, key=green)
    if green(leaves) <= 0:
        return colours
    return [next((c for c in colours if c != leaves), "#e08a5b"), leaves]


_GIANT = re.compile(r"giant|huge|massive|enormous|gigantic|towering")


def _thing(t: dict[str, Any]) -> dict[str, Any]:
    layer: dict[str, Any] = {
        "kind": "object",
        "id": staging.key(t.get("id") or t.get("thing")),
        "thing": t.get("thing"),
        "place": "ahead" if t.get("ahead") else t.get("where"),
        "x": _x(t.get("at"), 760.0),
        "effect": "none",
    }
    size = t.get("size")
    if size and float(size) > 1 and not _GIANT.search(f"{t.get('id')} {t.get('name')}".lower()):
        # "x1.6, so we can see it" made a laptop as wide as a door. The camera goes close instead.
        w = float((staging.THINGS.get(staging.thing_name(t.get("thing")) or "") or {}).get("w") or t.get("w") or 150)  # fmt: skip
        t = {**t, "size": round(max(1.0, min(float(size), 300 / w, 1.6)), 2)}
    for name in ("size", "colors", "says", "many", "on", "w", "h", "sag", "perks"):
        if t.get(name) is not None:
            layer[name] = t[name]
    if t.get("high"):
        layer["y"] = 560.0
    if t.get("colors"):
        layer["colors"] = _in_order(t.get("thing"), t["colors"])
    if t.get("svg"):
        layer["markup"] = t["svg"]
    if t.get("moves"):
        layer["moves"] = t["moves"]
    if t.get("acts"):
        layer["acts"] = [_act(a) for a in t["acts"]]
    return layer


def _act(a: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"at": a.get("at") or 0, "action": staging.key(a.get("do"))}
    if a.get("feeling"):
        out["expression"] = staging.feeling(a["feeling"]) or staging.key(a["feeling"])
    if a.get("target"):
        out["target"] = staging.key(a["target"])
    if a.get("tool"):
        out["tool"] = staging.key(a["tool"])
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
        place = (
            want["place"] or want["somewhere"] or last or place_for([*scenes, {"lines": [subject]}])
        )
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
