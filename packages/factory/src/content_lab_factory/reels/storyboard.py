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
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from content_lab_factory.reels import colour, staging

SHOT_SIZES = ["wide", "full", "medium", "close", "extreme"]
SHOT_MOVES = ["still", "drift", "push", "pull", "follow", "handheld", "shake", "rise", "sink", "tilt", "pan"]  # fmt: skip
SHOT_ENTERS = ["cut", "glide", "snap", "whip"]
THING_MOVES = ["on", "off", "open", "close", "slide", "fly", "fall", "shake", "bounce", "spin", "grow", "shrink", "vanish", "appear", "drive", "roll"]  # fmt: skip
AGES = ["kid", "adult", "old"]
BEARDS = ["none", "stubble", "beard", "moustache", "goatee"]
SPOTS = {"far-left": 150, "left": 320, "centre": 540, "center": 540, "middle": 540, "right": 760, "far-right": 930}  # fmt: skip


class _Loose(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class Person(_Loose):
    """Someone in this reel. Written once, so they look the same in every scene."""

    id: str = Field(description="short name used everywhere else, e.g. 'mum'")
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


class Present(_Loose):
    id: str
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


# ---- what the director is told -----------------------------------------------------------

SYSTEM = """You direct short vertical cartoons (1080x1920) that stop a thumb. You get a \
finished script (never rewrite it) and stage it: who is there, where, which things, who does \
what to what, and what the camera is on. A drawing engine performs your storyboard with \
fully jointed characters, real hands, 80 animals and creatures, 40 places and over 200 things, so think like the \
director of a sharp animated short, not like a slide designer.

What makes a scene work:
- DRAW WHAT IS SAID. Every object, action and result the line depends on is on screen while \
it is said. If she peels a note off the wall, there is a note on the wall with its words in \
`says`, she does `peel` with that note as `target`, and it is gone from the wall afterwards. \
If the point hinges on what a phone, note, sign or list says, those words are in `says`.
- ACTING. 2 to 5 acts a scene, one every 1 to 2 seconds: do something, then react to it. \
Use `target` so hands touch the real thing; people walk there by themselves. A person \
standing in a room is not a scene.
- WHO SPEAKS. The voice is a narrator over the picture, so nobody's lips move unless they \
`talk`, `shout` or `whisper`; then the mouth says the words being heard. Use it when the \
words are theirs. If the script is one person telling us something ("I", "you"), they can say \
it to us: `talk` with target "camera", mixed with things they do and pick up while talking.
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
under the sea; crowds of three; a cat as the lead; an object as the hero with nobody there.
- WORDS. What the narrator says appears by itself as captions low on the screen. Add your \
own words (`layers`) only when they earn their place: a short title, a price, a label, a \
timestamp. They live in the top third.
- Original drawings only: no brands, logos, real people or existing characters."""


def _names(names: list[str]) -> str:
    return ", ".join(names)


def catalogue(*, atmospheres: list[str], hair: list[str], outfits: list[str], accessories: list[str], builds: list[str],
              transitions: list[str]) -> str:  # fmt: skip
    things = [t for t in staging.THINGS if t not in ("sun", "cloud", "moon")]
    walls = [t for t in things if staging.THINGS[t].get("sits") == "wall"]
    return "\n".join(
        [
            f"PLACES (`place`; each has its own furniture): {_names(staging.PLACES)}",
            f"`time`: {_names(list(staging.TIMES))} (windows, sky and light follow it)",
            (
                f"THINGS (`thing`): {_names(things)}. Anything else: draw it yourself with `svg` "
                "(flat shapes, a dark outline of about 6, no text smaller than 28, w and h in px "
                "beside a person 820 tall) and it can be picked up, thrown and put down like the rest."
            ),
            (
                "`many`: a wall of 40 notes or a pile of 12 boxes is one thing with `many`. "
                "`where`: floor, wall, air, front (the desk in front), 'hand of <person>', or the id of "
                "the thing it stands on (a mug on 'table'). `at`: far-left, left, centre, right, "
                f"far-right or x in px. On walls: {_names(walls)}."
            ),
            f"THING MOVES by themselves (`moves`): {_names(THING_MOVES)}.",
            f"ACTS (`do`): {_names(staging.ACTIONS)}.",
            (
                "With a target: pick-up, take, peel, press, open, knock, push, pull, put-down (target = "
                "where), throw (target = at what), give (target = person), read, write, point, stir, "
                "chop, sit, carry. Without a target: walk/run take `to`. handshake, high-five and hug "
                "need two people doing it at the same time. press on a lamp turns it off (or on) and the "
                "room goes dark."
            ),
            f"FEELINGS (`feeling`): {_names(staging.FEELINGS)}.",
            (
                f"PEOPLE: hair {_names(hair)}; outfit {_names(outfits)}; accessory {_names(accessories)}; "
                f"build {_names(builds)}; age {_names(AGES)}; beard {_names(BEARDS)}; skin = a hex skin tone."
            ),
            (
                f"ANIMALS and creatures (`species`): {_names(list(staging.CREATURES))}; other breeds and "
                "kinds become the nearest one, so give `color` and `accent`. `where`: floor, air, a thing "
                "it is on, 'in <thing>' (a box, a basket) or 'arms of <person>'; `holding` = a thing in its mouth or arms. Their acts (`who` = its id): "
                f"{_names(staging.CREATURE_ACTIONS)}; with a target they go to it (push a mug off the "
                "table, jump on the sofa, take the sandwich, fetch the ball and bring it back, drop it, chase "
                "someone, stare at someone). People can pet, hug, pick up, "
                "feed and give things to them. An animal can lead a reel: put it in `cast` with `species`."
            ),
            f"SHOTS: size {_names(SHOT_SIZES)}; move {_names(SHOT_MOVES)}; enter {_names(SHOT_ENTERS)}.",
            f"WEATHER and air (`weather`): {_names(atmospheres)} (intensity 0-1).",
            f"TRANSITIONS into a scene: {_names(transitions)} (mostly cut).",
            "`front`: desk, table or counter in front of someone who sits behind it.",
        ]
    )


EXAMPLE = """How one scene reads (another reel, never copy it):
{"beat": 1, "place": "office", "time": "night",
 "people": [{"id": "ravi", "at": "left"}],
 "things": [{"id": "note", "thing": "note", "where": "wall", "at": "right", "size": 1.4, "says": "app for dog walkers"},
            {"id": "bin", "thing": "bin", "where": "floor", "at": "far-right"}],
 "acts": [{"at": 0, "who": "ravi", "do": "think", "feeling": "worried"},
          {"at": 1.1, "who": "ravi", "do": "peel", "target": "note", "feeling": "determined"},
          {"at": 2.4, "who": "ravi", "do": "read", "feeling": "sad"},
          {"at": 3.4, "who": "ravi", "do": "throw", "target": "bin", "feeling": "determined"}],
 "shots": [{"at": 0, "size": "full", "on": "ravi", "move": "push"}, {"at": 1.0, "size": "close", "on": "note"},
           {"at": 2.4, "size": "close", "on": "ravi"}, {"at": 3.3, "size": "full", "on": "ravi"}],
 "layers": []}"""


# ---- from a storyboard to a scene document -----------------------------------------------


def _x(at: Any, fallback: float) -> float:
    if isinstance(at, int | float) and not isinstance(at, bool):
        return float(at) if at > 1 else float(at) * 1080
    name = staging.key(at)
    if name in SPOTS:
        return float(SPOTS[name])
    m = re.search(r"-?\d+(?:\.\d+)?", str(at or ""))
    return float(m.group()) if m else fallback


def _spread(n: int) -> list[float]:
    return {1: [430.0], 2: [310.0, 770.0], 3: [220.0, 540.0, 860.0]}.get(
        n, [120 + 840 * i / max(1, n - 1) for i in range(n)]
    )


def compile_board(board: dict[str, Any]) -> dict[str, Any]:
    """The scene document (design.py's ReelDesign shape) a storyboard describes."""

    cast = {}
    for p in board.get("cast") or []:
        if p.get("id"):
            p = dict(p)
            if not staging.creature_name(p.get("species")):
                p.pop("species", None)
            cast[staging.key(p["id"])] = p
    out = []
    for i, sc in enumerate(board.get("scenes") or []):
        out.append(_scene(sc, i, cast))
    return {"direction": dict(board.get("direction") or {}), "scenes": out}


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

    def beastly(who: str) -> bool:
        known = cast.get(who)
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
    holding = {
        staging.key(t.get("where")).removeprefix("hand-of-").removeprefix("hand-"): t
        for t in things
        if staging.key(t.get("where")).startswith("hand")
    }
    layers += [_thing(t) for t in things]
    spots = _spread(len(present))
    xs = [_x(p.get("at"), spots[n]) for n, p in enumerate(present)]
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
