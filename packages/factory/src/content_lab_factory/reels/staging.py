"""Staging: an animation reel shows what its script says happens.

REEL_0040's script asked for raised arms, a handshake, a high five and a window at dawn. The
reel showed one person clapping in the same spot of the same office five times. The designer
had no way to draw most of it, and nothing compared the drawing with the script.

This reads each scene's written action and setting, tells the designer in plain words what
has to be seen, and afterwards puts back whatever is missing: the gesture, the second
person it needs, the time of day, the place. It then makes sure two scenes in a row are not
the same picture. A scene that already shows its action is left as the designer drew it.
"""

from __future__ import annotations

import itertools
import re
from typing import Any

from content_lab_factory.reels import colour

# Gestures two people make together. They stand REACH apart so that their hands meet.
CONTACT = ("handshake", "high-five", "hug")
TIMES = ("day", "dawn", "dusk", "night")
VIEWS = ("wide", "left", "right", "close", "mirrored")
FRONTS = ("none", "desk", "table", "counter")
REACH = 330.0  # px between two people at the standard height of 820
FRONT_LINE = 478.0  # where a desk cuts across a figure (figure units, 820 tall)
MIN_ACTION = 0.7

_GESTURES: list[tuple[str, str]] = [
    ("handshake", r"handshakes?|shak(?:e|es|ing) (?:\w+ ){0,2}hands?"),
    ("high-five", r"high[- ]?fiv(?:e|es|ing)"),
    ("hug", r"hugs?|hugging|embrac(?:e|es|ing)"),
    (
        "cheer",
        (
            r"(?:arms?|fists?|hands?) (?:\w+ )?(?:up|raised|aloft|in the air)"
            r"|(?:rais|throw|lift|pump)(?:es|s|ing) (?:\w+ ){0,2}(?:arms?|fists?)"
            r"|cheer(?:s|ing)?|celebrat(?:es|ing)"
        ),
    ),
    ("sleep", r"asleep|sleeps|sleeping|doz(?:es|ing)|naps|napping"),
    ("type", r"(?:re)?types|(?:re)?typing|deletes (?:a|the|one|that) (?:line|sentence|word)"),
    ("drink", r"(?:sips?|sipping|drinks|drinking)"),
    ("wave", r"waving|waves (?:at|to|hello|goodbye|back)"),
    ("jump", r"jumps|jumping|leaps"),
    ("dance", r"dances|dancing"),
    ("facepalm", r"facepalms?"),
    ("clap", r"claps|clapping|applauds"),
    ("cry", r"cries|crying|sobs|sobbing"),
    ("laugh", r"laughs|laughing"),
    ("shrug", r"shrugs|shrugging"),
    ("run", r"sprints?|sprinting|running (?:in|to|after|away|for|towards?|across)"),
    ("walk", r"walks|walking"),
    ("point", r"points at|pointing"),
]
_DENIED = re.compile(
    r"(?:\b(?:no|not|nobody|no one|never|without|stops?|instead of)|n't)\W+(?:\w+\W+){0,2}$"
)
_NOT_A_PERSON = re.compile(r"\b(?:cat|dog|bird|puppy|kitten|pet|crowd|audience)\W+(?:\w+\W+)?$")

_TIME_WORDS: list[tuple[str, str]] = [
    ("dawn", r"dawn|sunrise|first light|daybreak|[56] ?am|window (?:\w+ ){0,2}pale|sun comes up"),
    ("dusk", r"dusk|sunset|golden hour|twilight"),
    ("night", r"night|midnight|(?:12|[1-4]) ?am|1[01] ?pm|after dark|moonlight|moonlit"),
    ("day", r"noon|midday|daylight|daytime|afternoon|morning"),
]
_PLACE_NAMES = {
    "kitchen": r"kitchen",
    "bedroom": r"bedroom|in bed",
    "office": r"office|workplace",
    "cafe": r"caf[eé]|coffee shop",
    "stage": r"on stage|onstage|the stage",
    "park": r"park",
    "street": r"street|pavement|sidewalk",
    "classroom": r"classroom",
    "gym": r"gym",
    "beach": r"beach",
}


def _text(spec: dict[str, Any]) -> str:
    return " ".join(
        str(spec.get(k) or "")
        for k in (("action", "setting") if spec.get("action") else ("picture",))
    ).lower()


def denied(before: str) -> bool:
    """Does the text leading up to a word rule it out ("no rain")?"""

    return bool(_DENIED.search(before))


def gestures(text: str) -> list[str]:
    """The gestures a written action asks a person for, in the order it asks."""

    found: list[tuple[int, str]] = []
    low = text.lower()
    for name, words in _GESTURES:
        for m in re.finditer(rf"\b(?:{words})\b", low):
            before = low[: m.start()]
            if _DENIED.search(before) or _NOT_A_PERSON.search(before):
                continue
            found.append((m.start(), name))
            break
    return [name for _, name in sorted(found)]


def time_of_day(text: str) -> str | None:
    low = text.lower()
    return next((t for t, words in _TIME_WORDS if re.search(rf"\b(?:{words})\b", low)), None)


def named_place(setting: str) -> str | None:
    """The one drawn place a setting names; None when it names none, or several."""

    low = setting.lower()
    named = [p for p, words in _PLACE_NAMES.items() if re.search(rf"\b(?:{words})\b", low)]
    return named[0] if len(named) == 1 else None


def wanted(spec: dict[str, Any]) -> dict[str, Any]:
    text = _text(spec)
    acts = gestures(text)
    return {
        "gestures": acts,
        "two": any(a in CONTACT for a in acts),
        "time": time_of_day(text),
        "place": named_place(str(spec.get("setting") or "")),
    }


def brief(spec: dict[str, Any]) -> str:
    """What a viewer must be able to see in this scene, for the designer's prompt."""

    want = wanted(spec)
    must = []
    if want["gestures"]:
        must.append("actions " + ", ".join(want["gestures"]))
    if want["two"]:
        must.append("two people, hands meeting")
    if want["time"]:
        must.append(f"background.time {want['time']}")
    if want["place"]:
        must.append(f"place {want['place']}")
    return "; ".join(must)


def _num(value: Any, fallback: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def _figures(scene: dict[str, Any], kind: str = "character") -> list[dict[str, Any]]:
    return [
        la for la in scene.get("layers") or [] if isinstance(la, dict) and la.get("kind") == kind
    ]


def _acts_of(layer: dict[str, Any]) -> list[dict[str, Any]]:
    return [a for a in layer.get("actions") or [] if isinstance(a, dict) and a.get("action")]


def _timeline(names: list[str], spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Each gesture at the moment the narrator names it, else spread evenly."""

    seconds = max(0.8, _num(spec.get("seconds"), 3.0))
    names = names[: max(1, int(seconds / MIN_ACTION))]
    said = str(spec.get("said") or "").lower()
    even = [seconds * i / len(names) for i in range(len(names))]
    heard = []
    for i, name in enumerate(names):
        m = (
            re.search(rf"\b(?:{dict(_GESTURES)[name]})\b", said)
            if name in dict(_GESTURES)
            else None
        )
        heard.append(max(0.0, seconds * m.start() / len(said) - 0.2) if m and i else even[i])
    fits = all(b - a >= MIN_ACTION for a, b in itertools.pairwise(heard))
    times = heard if fits and seconds - heard[-1] >= MIN_ACTION else even
    faces = {"sleep": "tired", "type": "neutral", "cry": "sad", "facepalm": "tired"}
    return [
        {"at": round(at, 2), "action": name, "expression": faces.get(name, "happy")}
        for at, name in zip(times, names, strict=True)
    ]


def _partner(
    lead: dict[str, Any], cast: list[dict[str, Any]], colours: list[str]
) -> dict[str, Any]:
    """The second person: someone already in the reel, else someone who looks different."""

    def look(la: dict[str, Any]) -> tuple[Any, ...]:
        return la.get("hair"), la.get("top_color")

    other = next((la for la in cast if look(la) != look(lead)), None)
    if other is None:
        dark = str(lead.get("skin") or "").lower() in ("#8d5524", "#5c3a21", "#c68642")
        top = next((c for c in colours[3:] + colours[:3] if c != lead.get("top_color")), "#e8590c")
        other = {
            "hair": "bun" if lead.get("hair") != "bun" else "short",
            "hair_color": "#8d5524" if dark else "#111111",
            "skin": "#f1c27d" if dark else "#8d5524",
            "top_color": top,
            "bottom_color": "#3b3b4f",
            "outfit": "jacket" if lead.get("outfit") != "jacket" else "tee",
        }
    keep = (
        "hair", "hair_color", "skin", "top_color", "bottom_color", "outfit", "build", "accessory",
    )  # fmt: skip
    return {"kind": "character", **{k: other[k] for k in keep if other.get(k)}}


_PACE = {"walk": 140.0, "run": 380.0}  # px a second (Character.tsx)
MAX_APPROACH = 280.0


def _approach(lead: dict[str, Any]) -> float:
    """How far the lead walks before the first shared gesture.

    Travel carries over between actions, so whoever walks up must start that much further
    back. A long walk starts later instead of from outside the frame, and nobody walks off
    between two shared gestures.
    """

    acts = sorted(_acts_of(lead), key=lambda a: _num(a.get("at"), 0))
    contacts = [i for i, a in enumerate(acts) if a["action"] in CONTACT]
    travel = 0.0
    for i in range(contacts[-1] - 1, -1, -1):
        pace = _PACE.get(acts[i]["action"])
        if not pace:
            continue
        start, end = _num(acts[i].get("at"), 0), _num(acts[i + 1].get("at"), 0)
        left = MAX_APPROACH - travel
        if i > contacts[0] or left <= 0:
            acts[i]["action"] = "idle"
            continue
        if (end - start) * pace > left:
            late = round(end - left / pace, 2)
            acts.insert(i, {**acts[i], "action": "idle"})
            acts[i + 1]["at"], start = late, late
        travel += (end - start) * pace
    lead["actions"] = acts
    return travel


def _meet(scene: dict[str, Any], lead: dict[str, Any], other: dict[str, Any]) -> None:
    """Stand two people face to face, close enough that their hands touch."""

    h = min(max(_num(lead.get("h"), 820), 700), 900)
    w = 420.0
    apart = REACH * h / 820
    y = _num(lead.get("y"), 880)
    walker, travel = lead, _approach(lead)
    if (lead.get("facing") or "right") == "left":
        lead, other = other, lead
    for la, x, facing in ((lead, 540 - apart / 2, "right"), (other, 540 + apart / 2, "left")):
        back = travel * (1 if facing == "left" else -1) if la is walker else 0.0
        la.update(x=round(x + back - w / 2, 1), y=y, w=w, h=h, facing=facing)
        # Actions run on each person's own clock: both must start with the scene.
        for timed in ("delay", "until", "exit"):
            la.pop(timed, None)
    if scene.get("camera") in ("close-up", "reaction-zoom"):
        scene["camera"] = "push"  # a close-up on one face would cut the other person out


def tint(colours: list[str], time: str) -> list[str]:
    """A place's colours in the light of that time of day."""

    toward, amount = {
        "night": ("#141a38", 0.62),
        "dawn": ("#f2b8a0", 0.3),
        "dusk": ("#c8694f", 0.34),
    }.get(time, ("#ffffff", 0.0))
    out = []
    for c in colours:
        lum = colour.lum(c)
        if lum is None or (time == "night" and lum < 0.12):
            out.append(c)
            continue
        a = [int(_hex6(c)[i : i + 2], 16) for i in (0, 2, 4)]
        b = [int(toward[i : i + 2], 16) for i in (1, 3, 5)]
        out.append(
            "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b, strict=True))
        )
    return out


def _hex6(value: str) -> str:
    v = value.lstrip("#")
    return "".join(ch * 2 for ch in v[:3]) if len(v) in (3, 4) else v[:6]


def stage(
    raw: list[dict[str, Any]],
    scenes: list[dict[str, Any]],
    palette: list[str],
    places: list[str],
    notes: list[str],
) -> None:
    """Put back what the script asked for and the design left out. Edits ``raw`` in place."""

    cast = [la for sc in raw for la in _figures(sc)]
    last: tuple[Any, str] | None = None  # (place, time) of the scene before
    for i, sc in enumerate(raw):
        beat = int(_num(sc.get("beat"), i))
        if not 0 <= beat < len(scenes):
            continue
        spec = scenes[beat]
        want = wanted(spec)
        bg = sc.get("background")
        if isinstance(bg, dict) and bg.get("world") in places:
            if not want["time"] and last and bg.get("time") not in TIMES:
                # The same room stays at the same hour until the script says otherwise.
                want["time"] = last[1] if last[0] == (want["place"] or bg["world"]) else None
            _set_place(bg, want, palette, notes, beat)
            last = (bg["world"], bg["time"]) if bg.get("time") else None
        people = _figures(sc)
        if not people:
            continue  # drawn another way (an animal, the designer's own artwork)
        lead = people[0]
        shown = {a["action"] for la in people for a in _acts_of(la)}
        missing = [g for g in want["gestures"] if g not in shown]
        if missing:
            extras = [
                a["action"]
                for a in _acts_of(lead)
                if a["action"] not in want["gestures"] and a["action"] not in ("idle", "talk")
            ]
            room = int(_num(spec.get("seconds"), 3.0) / 1.6) - len(want["gestures"])
            lead["actions"] = _timeline([*want["gestures"], *extras[: max(0, room)]], spec)
            notes.append(f"scene {beat}: added {', '.join(missing)} from the script")
        together = [a for a in _acts_of(lead) if a["action"] in CONTACT]
        if not together:
            for la in people[1:]:
                together = [a for a in _acts_of(la) if a["action"] in CONTACT]
                if together:
                    lead["actions"] = [dict(a) for a in _acts_of(la)]
                    break
        if together:
            if len(people) == 1:
                other = _partner(lead, cast, palette)
                sc["layers"].insert(sc["layers"].index(lead) + 1, other)
                notes.append(f"scene {beat}: added the second person")
            else:
                other = people[1]
            # The other person makes the same gesture at the same moment, or no hands meet.
            other["actions"] = [
                dict(a) if a["action"] in (*CONTACT, "cheer", "clap", "laugh", "jump")
                else {"at": a.get("at", 0), "action": "nod", "expression": "happy"}
                for a in _acts_of(lead)
            ]  # fmt: skip
            for la in (lead, other):
                la["prop"] = "none"
            _meet(sc, lead, other)
        _seat(sc, people, bool(together))
    _vary(raw, places, notes)


def _set_place(
    bg: dict[str, Any], want: dict[str, Any], palette: list[str], notes: list[str], beat: int
) -> None:
    if want["place"] and want["place"] != bg["world"]:
        notes.append(f"scene {beat}: moved from the {bg['world']} to the {want['place']}")
        bg["world"] = want["place"]
    time = want["time"] or (bg.get("time") if bg.get("time") in TIMES else None)
    if time:
        bg["time"] = time
        bg["colors"] = tint(list(bg.get("colors") or palette[:4]), time)


def _seat(sc: dict[str, Any], people: list[dict[str, Any]], together: bool) -> None:
    """Someone typing or asleep indoors sits behind a desk instead of standing in a room."""

    bg = sc.get("background")
    if not isinstance(bg, dict):
        return
    if together:
        bg.pop("front", None)
        return
    first = _acts_of(people[0])
    seated = bool(first) and first[0]["action"] in ("type", "sleep")
    indoors = bg.get("world") in ("office", "bedroom", "classroom", "kitchen", "cafe")
    if seated and indoors and bg.get("front") not in FRONTS[1:]:
        bg["front"] = "table" if bg["world"] in ("kitchen", "cafe") else "desk"
    if bg.get("front") in FRONTS[1:] and people[0].get("prop") == "laptop":
        people[0]["prop"] = "none"  # it is on the desk


def _same_shot(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Whether two scenes show the same place, framed the same, with people in the same spots."""

    def frame(sc: dict[str, Any]) -> tuple[Any, ...]:
        bg = sc.get("background") if isinstance(sc.get("background"), dict) else {}
        return (
            bg.get("world"),
            bg.get("view") or "wide",
            bg.get("front") or "none",
            sc.get("camera") in ("close-up", "reaction-zoom"),
            len(_figures(sc)),
        )

    return frame(a) == frame(b) and all(
        abs(_num(p.get("x"), 330) - _num(q.get("x"), 330)) < 150
        and abs(_num(p.get("h"), 820) - _num(q.get("h"), 820)) < 150
        for p, q in zip(_figures(a), _figures(b), strict=True)
    )


def _vary(raw: list[dict[str, Any]], places: list[str], notes: list[str]) -> None:
    """Two scenes in a row are never the same shot: same place, same spot, same size."""

    turn = 0
    for prev, sc in itertools.pairwise(raw):
        bg = sc.get("background")
        people = _figures(sc)
        if (
            len(people) != 1
            or not isinstance(bg, dict)
            or bg.get("world") not in places
            or not _same_shot(prev, sc)
        ):
            continue
        lead = people[0]
        for _ in range(3):
            shot = ("right", "close", "left")[turn % 3]
            turn += 1
            bg["view"] = shot
            if shot == "close":
                lead.update(x=250, y=860, w=560, h=1130)
            else:
                lead.update(
                    x=520 if shot == "right" else 110,
                    y=880, w=420, h=820,
                    facing="left" if shot == "right" else "right",
                )  # fmt: skip
            if not _same_shot(prev, sc):
                break
        notes.append(f"scene {int(_num(sc.get('beat'), 0))}: reframed, it repeated the last shot")


def front_line(layers: list[dict[str, Any]]) -> tuple[float, float] | None:
    """(top of the desk, x of the person at it) for the scene's first figure."""

    who = next((la for la in layers if la.get("kind") == "character"), None)
    if who is None:
        return None
    h = float(who["h"])
    return round(float(who["y"]) + FRONT_LINE * h / 820, 1), round(
        float(who["x"]) + float(who["w"]) / 2, 1
    )
