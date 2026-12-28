"""Going somewhere: who is in the car, and whether it moves.

A plan says it in the plainest way there is, "she is in the car" and "the car drives". Read one by
one that was a car driving off without her. Here the two become one thing: she drives it, and the
drawing takes the road past them for as long as she does.
"""

from __future__ import annotations

import re
from typing import Any

from content_lab_factory.reels import staging

#: What somebody can be seen in or on while it goes along (mounts.ts, everything with a pace).
RIDES = {
    "bicycle", "motorbike", "scooter", "skateboard", "surfboard", "magic-carpet", "sled", "convertible", "car", "bare-car", "taxi",
    "boat", "trolley", "wheelbarrow", "wheelchair",
}  # fmt: skip
#: The cars somebody can be seen in.
OPEN_TOP = {"convertible", "bare-car"}
#: Whoever is in one of these is behind its walls: the picture is of the thing itself.
CLOSED = {"bus", "van", "lorry", "train", "ambulance", "fire-engine", "tractor", "plane", "helicopter", "rocket", "submarine", "ship", "airship"}  # fmt: skip
#: Places that are the inside of a car.
FROM_INSIDE = {"car", "moving-car", "car-open-door"}
_SEAT = re.compile(
    r"\b(?:driver|driving|passenger|front|back)(?:'?s)?-seat|\bbehind-the-wheel|\bsteering-wheel"
)
_GOES = {"drive", "roll", "slide", "ride", "fly", "leave", "run", "walk"}
_GOING = re.compile(r"\b(?:driv(?:es?|ing)|drove|rid(?:es?|ing)|rode|cycl(?:es?|ing)|sail(?:s|ed|ing)?|speed(?:s|ing)|cruis(?:es?|ing)|overtak\w+|way home|road trip)\b", re.IGNORECASE)  # fmt: skip
_STOPPED = re.compile(r"\b(?:park(?:s|ed|ing)?|stops?|stopped|stuck|traffic|broken down|breaks? down|won't start|waits?|waiting)\b", re.IGNORECASE)  # fmt: skip
_NO_WHEELS = re.compile(r"\b(?:no|without|lost (?:all )?(?:its|the)|missing (?:all )?(?:its|the)?)\s*(?:four |any |more )?wheels\b|\bwheel-?less\b", re.IGNORECASE)  # fmt: skip
_COLOURS = {
    "red": "#e0453c", "blue": "#3f7fd8", "green": "#4aa564", "yellow": "#ffc93c", "orange": "#ff8f3f", "purple": "#8a5fd1",
    "pink": "#ff7aa8", "white": "#f4f1ea", "black": "#33313c", "brown": "#8a5a3a", "grey": "#8b92a5", "gray": "#8b92a5",
    "silver": "#b9c0cc", "gold": "#e0a83a", "turquoise": "#2f9e8f", "teal": "#2f9e8f", "cream": "#f3e6c8", "beige": "#d9c3a0",
}  # fmt: skip


def _vehicle(name: Any) -> str | None:
    """ "car-2" is how a plan calls a car that looks different by then: still a car."""

    kind = staging.thing_name(re.sub(r"-\d+$", "", staging.key(name)))
    return kind if kind in RIDES | CLOSED else None


def _names(it: dict[str, Any]) -> set[str]:
    return {staging.key(it.get(k)) for k in ("id", "name", "thing") if it.get(k)}


_TOY = re.compile(r"\b(?:toy|model|paper|mini|miniature|tiny|little|small|lego)\b", re.IGNORECASE)
_INSIDE = {
    "bedroom",
    "living-room",
    "kitchen",
    "office",
    "classroom",
    "shop",
    "supermarket",
    "library",
    "studio",
    "workshop",
}


def life_size(scenes: list[dict[str, Any]], draw: list[str], cast: dict[str, dict[str, Any]]) -> None:  # fmt: skip
    """A rocket somebody flew to the moon in stands over them; it came up to their waist."""

    told = {staging.key(str(line).partition(":")[0]): str(line).partition(":")[2] for line in draw}
    for sc in scenes:
        if staging.place_name(staging.key(str(sc.get("place") or "").partition(":")[0])) in _INSIDE:
            continue
        for it in sc.get("here") or []:
            words = f"{it.get('name') or it.get('id')} {told.get(staging.key(it.get('name')), '')}"
            if (
                _vehicle(it.get("name") or it.get("id")) != "rocket"
                or it.get("size")
                or _TOY.search(words)
            ):
                continue
            if staging.key(it.get("where")) in ("", "floor", "ground", "far") or not _holds(sc, it):
                it["size"] = 1.9
                spot = staging.key(it.get("at"))
                if any(staging.key(o.get("at")) == spot and staging.key(o.get("id")) in cast for o in sc["here"]):  # fmt: skip
                    # Its owner stands in front of it: further out, so that both can be seen.
                    it["at"] = {"left": "far-left", "right": "far-right", "centre": "far-right"}.get(spot, it.get("at"))  # fmt: skip


def _holds(sc: dict[str, Any], it: dict[str, Any]) -> bool:
    """In a hand, or standing on something else of the scene."""

    where = staging.key(it.get("where")).removeprefix("on-")
    return where.startswith("hand") or any(
        where in _names(o) for o in sc.get("here") or [] if o is not it
    )


def aboard(
    scenes: list[dict[str, Any]],
    cast: dict[str, dict[str, Any]],
    draw: list[str],
    script: list[dict[str, Any]],
) -> None:
    """Puts whoever is in a vehicle in it, and sets both of them going together."""

    told = {staging.key(str(line).partition(":")[0]): str(line).partition(":")[2] for line in draw}
    ridden: set[str] = set()
    under_way: tuple[Any, ...] | None = None  # the last scene somebody drove in, and what
    for sc in scenes:
        if staging.place_name(staging.key(str(sc.get("place") or "").partition(":")[0])) in FROM_INSIDE:  # fmt: skip
            # Seen from the seats: form.py has put them there, and the road goes by outside.
            under_way = None
            _from_inside(sc, cast, script)
            continue
        here = sc.get("here") or []
        for it in list(here):
            who = staging.key(it.get("id"))
            kind = (
                None if who in cast else _vehicle(it.get("name") or it.get("thing") or it.get("id"))
            )
            if not kind or it.get("svg") or staging.key(it.get("where")).startswith("hand"):
                continue
            row = script[sc["beat"]] if 0 <= sc.get("beat", -1) < len(script) else {}
            words = f"{row.get('action') or ''} {row.get('said') or ''}"
            here_now = (staging.key(str(sc.get("place") or "").partition(":")[0]), kind)
            if _STOPPED.search(words):
                under_way = None
            if _together(sc, it, kind, cast, words, going=under_way == here_now):
                ridden.add(kind)
                if any(staging.key(a.get("do")) in ("ride", "drive") for a in sc.get("acts") or []):
                    under_way = here_now
    for it in (it for sc in scenes for it in sc.get("here") or []):
        kind = None if staging.key(it.get("id")) in cast else _vehicle(it.get("name") or it.get("thing") or it.get("id"))  # fmt: skip
        if kind not in ridden or kind in CLOSED or it.get("svg"):
            continue
        # One car all through the reel, and one that somebody fits in: a drawing of its own has
        # no seat and no wheels that turn. Its colour is kept.
        look = told.get(staging.key(it.get("name")), "")
        if not it.get("colors"):
            colour = next((c for w in re.findall(r"[a-z]+", f"{it.get('name')} {it.get('id')} {look}".lower()) if (c := _COLOURS.get(w))), None)  # fmt: skip
            if colour:
                it["colors"] = [colour]
        own = "bare-car" if kind in ("car", "convertible") and _NO_WHEELS.search(look) else "convertible" if kind == "car" else kind  # fmt: skip
        it["name"] = own
        if it.get("thing"):
            it["thing"] = own


def _from_inside(sc: dict[str, Any], cast: dict[str, dict[str, Any]], script: list[dict[str, Any]]) -> None:  # fmt: skip
    """ "She drives", in the driver's seat, found her a bicycle to ride. The car goes, she sits."""

    def going(a: dict[str, Any]) -> bool:
        do = staging.action_name(a.get("do")) or staging.key(a.get("do"))
        who, target = staging.key(a.get("who")), a.get("target")
        if target and _vehicle(target) not in OPEN_TOP | {"car", "taxi"} and not _SEAT.search(staging.key(target)):  # fmt: skip
            return False
        return do in ("ride", "drive") if who in cast else do in _GOES and _vehicle(who) is not None

    acts = sc.get("acts") or []
    row = script[sc["beat"]] if 0 <= sc.get("beat", -1) < len(script) else {}
    if not any(going(a) for a in acts):
        return
    sc["acts"] = [a for a in acts if not going(a)]
    name, colon, rest = str(sc["place"]).partition(":")
    if staging.place_name(staging.key(name)) == "car" and not _STOPPED.search(f"{row.get('action') or ''} {row.get('said') or ''}"):  # fmt: skip
        sc["place"] = f"moving-car{colon}{rest}"


def _together(sc: dict[str, Any], it: dict[str, Any], kind: str, cast: dict[str, dict[str, Any]], words: str, *, going: bool) -> bool:  # fmt: skip
    here, acts = sc["here"], sc.get("acts") or []
    called = _names(it) | {kind}

    def on_it(value: Any) -> bool:
        k = staging.key(value).removeprefix("in-").removeprefix("on-").removeprefix("the-")
        return bool(k) and (k in called or _vehicle(k) == kind or bool(_SEAT.search(k)))

    def does(a: dict[str, Any]) -> str:
        return staging.action_name(a.get("do")) or staging.key(a.get("do"))

    def gets_in(a: dict[str, Any]) -> bool:
        return does(a) in ("sit", "ride") and (on_it(a.get("target")) or does(a) == "ride" and not a.get("target"))  # fmt: skip

    riders = []
    for p in here:
        who = staging.key(p.get("id"))
        if p is it or who not in cast or cast[who].get("species") or cast[who].get("thing"):
            continue
        if p.get("how") in ("under", "behind", "beside", "by"):
            continue
        if on_it(p.get("where")) or any(staging.key(a.get("who")) == who and gets_in(a) for a in acts):  # fmt: skip
            riders.append(who)
    if not riders:
        return False

    def drives(a: dict[str, Any]) -> bool:
        who = staging.key(a.get("who"))
        if who in riders:
            return does(a) == "ride"
        return who in called and (staging.key(a.get("do")) in _GOES or does(a) in _GOES)

    starts = [float(a.get("at") or 0) for a in acts if drives(a)]
    # Still on the same road as a moment ago: they never stopped.
    if not starts and (going or _GOING.search(words)) and not _STOPPED.search(words):
        starts = [0.0]
    if kind in CLOSED:
        sc["here"] = [p for p in here if staging.key(p.get("id")) not in riders]
        sc["acts"] = [a for a in acts if staging.key(a.get("who")) not in riders and staging.key(a.get("target")) not in riders]  # fmt: skip
        if starts and not any(drives(a) for a in sc["acts"]):
            sc["acts"].append({"at": max(0.0, min(starts)), "who": it.get("id") or it.get("name"), "do": "drive"})  # fmt: skip
        for s in sc.get("shots") or []:
            if isinstance(s, dict) and staging.key(s.get("on")) in riders:
                s["on"] = it.get("id") or it.get("name")
        return True
    for p in list(here):
        # "In the driver's seat" of the car that is there is no second seat out on the road.
        if p is not it and _SEAT.search(staging.key(p.get("name") or p.get("id"))):
            here.remove(p)
    mine = it.get("id") or it.get("name")
    kept = [a for a in acts if not drives(a) and not (staging.key(a.get("who")) in riders and gets_in(a))]  # fmt: skip
    begin = max(0.0, min(starts)) if starts else None
    boarding = []
    for who in riders:
        p = next(p for p in here if staging.key(p.get("id")) == who)
        p["where"] = mine
        if staging.thing_name(p.get("holding")) == "steering-wheel":
            p.pop("holding")  # the car has one, and their hands are on it
        feeling = p.get("feeling")
        if begin is None or begin > 0.4:
            boarding.append({"at": -1, "who": who, "do": "sit", "target": mine, "feeling": feeling})
        if begin is not None:
            boarding.append({"at": begin, "who": who, "do": "ride", "target": mine, "feeling": feeling})  # fmt: skip
    sc["acts"] = boarding + kept
    return True
