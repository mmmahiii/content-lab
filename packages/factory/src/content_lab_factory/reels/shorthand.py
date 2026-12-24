"""A storyboard as a director scribbles it: one short line for each thing in the scene, each
thing somebody does and each shot.

    here:  "shelf on wall @centre", "paint: paint bucket on shelf says 'GREY' #8b8f98"
    acts:  "1.5 paint land", "1.6 shelf shock > paint (surprised)", "4 shelf talk > camera"
    shots: "0 close shelf", "1.4 full shelf push"

The art director used to write every one of these as a JSON object with named fields. Most of
its answer was field names, a stronger model could not fit inside the reel's 10p, and scenes
had three moves where ten were needed (REEL_0044). The objects are still accepted; this turns
the lines into them. It also carries a scene over into the next one, so what was on the shelf
is still there, and what was thrown away is not.
"""

from __future__ import annotations

import copy
import re
from typing import Any

from content_lab_factory.reels import casting, staging

_QUOTED = re.compile(r"\b(?:says?|saying|reads?|reading|labell?ed)\s*[:=]?\s*([\"'“‘])(.*)[\"'”’]", re.DOTALL)  # fmt: skip
_HEX = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_TIME = re.compile(r"^\s*(?:at\s+)?(\d+(?:\.\d+)?)\s*s?(?:ec(?:onds)?)?\s*[:,\-–]?\s+(?=\S)")
_ARTICLE = re.compile(r"^(?:an?|the|some|his|her|their|my)\s+", re.IGNORECASE)
_SIDES = {"left", "right", "centre", "center", "middle", "far-left", "far-right", "far left", "far right"}  # fmt: skip
_SMALL_WORDS = {"at", "on", "to", "the", "a", "an", "into", "from", "with", "onto", "off", "of"}
_POSES = {"sitting": "sit", "seated": "sit", "sat": "sit", "lying": "lie", "kneeling": "kneel", "sleeping": "sleep", "asleep": "sleep"}  # fmt: skip
_SIZES = {"tiny": 0.5, "small": 0.7, "big": 1.35, "large": 1.35, "huge": 1.8, "giant": 2.2}


def _plain(text: str) -> str:
    text = " ".join(text.replace("“", '"').replace("”", '"').split()).strip(" ,;.")
    return _ARTICLE.sub("", text)


def head(text: str) -> str:
    """What a description is a description of: "ana: a tired woman, red scarf" is a woman."""

    clause = re.split(r",|\s(?:who|with|in|on|wearing)\s", _plain(text.rpartition(":")[2]))[0]
    before, of, _ = clause.partition(" of ")
    return (before if of else clause).strip().split(" ")[-1].lower()


def _drawn(name: str) -> bool:
    return bool(staging.thing_name(name) or staging.creature_name(name))


def there(line: Any) -> dict[str, Any] | None:
    """Somebody or something in the scene: name, where, how it looks today."""

    if isinstance(line, dict):
        return line
    text = str(line or "")
    out: dict[str, Any] = {}
    if m := _QUOTED.search(text):
        out["says"] = m[2].strip()
        text = text[: m.start()] + " " + text[m.end() :]
    elif m := re.search(r"\b(?:labell?ed|says)\s+(.+?)(?=\s+(?:on|in|@|#)|[@#]|$)", text):
        out["says"] = m[1].strip(" .,")
        text = text[: m.start()] + " " + text[m.end() :]
    if cols := _HEX.findall(text):
        out["colors"] = cols[:4]
        text = _HEX.sub(" ", text)
    if m := re.search(r"@\s*(-?[\w.]+(?:-\w+)*)", text):
        out["at"] = float(m[1]) if re.fullmatch(r"-?\d+(?:\.\d+)?", m[1]) else m[1]
        text = text[: m.start()] + " " + text[m.end() :]
    if m := re.search(r"(?:^|\s)[*×]\s*(\d+)\b|(?:^|\s)x\s*(\d{2,})\b", text):
        out["many"] = int(m[1] or m[2])
        text = text[: m.start()] + " " + text[m.end() :]
    if m := re.search(r"(?:^|\s)x\s*(\d(?:\.\d+)?)(?=\s|$)", text):
        out["size"] = float(m[1])
        text = text[: m.start()] + " " + text[m.end() :]
    if m := re.search(r"\bfacing\s+(left|right)\b", text):
        out["facing"] = m[1]
        text = text[: m.start()] + " " + text[m.end() :]
    looks = []
    while (m := casting.LOOKS.search(text)) and not _drawn(head(text[: m.start()])):
        looks.append(_plain(m[1] or m[2]))
        text = text[: m.start()] + " " + text[m.end() :]
    if m := re.search(r"\b(?:holding|with|carrying)\s+(.+?)(?=\s+(?:on|in|at|under|beside|behind|near)\s|$)", text):  # fmt: skip
        out["holding"] = _plain(m[1])
        text = text[: m.start()] + " " + text[m.end() :]
    if m := re.match(r"\s*([\w' -]{1,40}?)\s*[:=]\s*(.+)$", text, re.DOTALL):
        out["id"] = staging.key(m[1])
        text = m[2]
    if m := re.search(r"\s((?:(?:standing|stood|sitting|sat|seated|lying|leaning|hanging|perched|waiting|resting|floating)\s+)?(?:on top of|on|inside|in front of|in|at|against|behind|beside|next to|near|under))\s+(.+)$", f" {text}"):  # fmt: skip
        where = _plain(m[2])
        if m[1].split()[0] in _POSES:
            out["pose"] = _POSES[m[1].split()[0]]
        how = re.sub(r"^\w+ing\s+|^(?:stood|sat|seated|perched)\s+", "", m[1]).replace(
            "on top of", "on"
        )
        if how in ("at", "behind", "beside", "next to", "near", "under", "in front of"):
            out["how"] = {"next to": "beside", "near": "beside", "in front of": "beside"}.get(how, how)  # fmt: skip
        if staging.key(where) in _SIDES:
            out.setdefault("at", where)
            out.pop("how", None)
            where = ""
        inside = where and how in ("in", "inside") and not re.match(r"(?:hand|arms|air|front|water)\b", where)  # fmt: skip
        if where:
            out["where"] = f"in {where}" if inside else where
        text = f" {text}"[: m.start()]
    name = _plain(text)
    first, _, rest = name.partition(" ")
    if rest and first.lower() in _SIZES:
        out.setdefault("size", _SIZES[first.lower()])
        name = rest
    if m := re.search(r"\s+(standing|sitting|seated|sat|lying|kneeling|sleeping|asleep|waiting)$", name):  # fmt: skip
        out.setdefault("pose", _POSES.get(m[1]))
        name = name[: m.start()]
    if not name:
        return None
    out["name"] = name
    if looks:
        out["wears"] = ", ".join(looks)
    out.setdefault("id", staging.key(name))
    return out


def act(line: Any) -> list[dict[str, Any]]:
    """ "1.6 shelf shock > paint (surprised)", or two at once: "2 ada+ben high-five"."""

    if isinstance(line, dict):
        return [line]
    text = str(line or "")
    out: dict[str, Any] = {"at": 0.0}
    if m := _TIME.match(text):
        out["at"] = float(m[1])
        text = text[m.end() :]
    if m := re.search(r"\(([^()]*)\)", text):
        if m[1].strip():
            out["feeling"] = _plain(m[1])
        text = text[: m.start()] + " " + text[m.end() :]
    text = text.replace("→", ">").replace("->", ">").replace("=>", ">")
    text, _, aim = text.partition(">")
    aim = _plain(aim)
    for part in ("text", "aim"):
        value = text if part == "text" else aim
        if m := re.search(r"(?:^|\s)to\s+@?([\w. -]+)$", value.strip()):
            out["to"] = float(m[1]) if re.fullmatch(r"-?\d+(?:\.\d+)?", m[1]) else _plain(m[1])
            value = value.strip()[: m.start()]
        if part == "text":
            text = value
        else:
            aim = _plain(value)
    if aim:
        out["target"] = aim
    words = re.sub(r"\s*([+&])\s*", r"\1", _ARTICLE.sub("", text.strip())).split()
    if not words:
        return []
    if len(words) == 1:
        out["do"] = words[0]
        return [out]
    out |= _deed([staging.key(w) for w in words[1:]], out.get("target"))
    if len(words) > 2:
        out["words"] = "-".join(staging.key(w) for w in words)
    who = [staging.key(w) for w in re.split(r"[+&]", words[0]) if w]
    if len(who) == 2 and "target" not in out:
        return [{**out, "who": who[0], "target": who[1]}, {**out, "who": who[1], "target": who[0]}]
    return [{**out, "who": w} for w in who]


def _deed(did: list[str], target: str | None) -> dict[str, Any]:
    """ "pick up mug", "looks at the note": the move first, then what it is done to."""

    n = next(
        (
            n
            for n in range(len(did), 0, -1)
            if (w := "-".join(did[:n])) in _ENDS | _CAME or staging.knows_action(w)
        ),
        len(did),
    )
    left = [w for w in did[n:] if w not in _SMALL_WORDS]
    aim = target or "-".join(left)
    return {"do": "-".join(did[:n])} | ({"target": aim} if aim else {})


def by_name(a: dict[str, Any], names: list[str]) -> dict[str, Any]:
    """ "tomato plant grow" is the tomato plant growing, not a tomato that plants something:
    once everyone's name is known, the longest one a line starts with is who it is about."""

    words = str(a.get("words") or "")
    who = max((n for n in names if "-" in n and words.startswith(f"{n}-")), key=len, default=None)
    if not who:
        return a
    did = words[len(who) + 1 :].split("-")
    aim = a.get("target")
    # Only what came after ">" is still what it is done to.
    if aim and words.endswith(f"-{staging.key(aim)}"):
        aim = None
    return {**{k: v for k, v in a.items() if k != "target"}, "who": who, **_deed(did, aim)}


def shot(line: Any, sizes: list[str], moves: list[str], enters: list[str]) -> dict[str, Any] | None:
    """ "1.4 close shelf push": when, how near, on what, and how the camera moves."""

    if isinstance(line, dict):
        return line
    text = str(line or "")
    out: dict[str, Any] = {"at": 0.0}
    if m := _TIME.match(text):
        out["at"] = float(m[1])
        text = text[m.end() :]
    rest = []
    for word in text.replace(">", " ").split():
        name = staging.key(word)
        if name in sizes and "size" not in out:
            out["size"] = name
        elif name in moves and "move" not in out:
            out["move"] = name
        elif name in enters and "enter" not in out:
            out["enter"] = name
        elif name and name not in ("on", "of", "the", "shot", "at", "up"):
            rest.append(name)
    if rest:
        out["on"] = "-".join(rest)
    return out if len(out) > 1 else None


def air(line: Any) -> dict[str, Any] | None:
    """ "rain 0.6": the weather, and how much of it."""

    if isinstance(line, dict):
        return line
    m = re.match(r"\s*([a-zA-Z][\w -]*?)\s*[:x]?\s*(\d*\.?\d+)?\s*$", str(line or ""))
    if not m:
        return None
    return {"kind": staging.key(m[1])} | ({"intensity": float(m[2])} if m[2] else {})


# ---- from one scene to the next ----------------------------------------------------------

_ENDS = {"vanish", "fall", "fly", "drive", "roll"}
_CAME = {"land", "arrive", "appear", "grow", "shrink", "shake", "bounce", "spin", "slide", "open", "close", "on", "off"}  # fmt: skip
_KEEPS = {"pick-up", "take", "peel", "carry", "catch", "hold-out"}
_LOSES = {"throw", "eat", "drop"}


def _named(it: dict[str, Any]) -> str:
    return staging.key(it.get("id") or it.get("species") or it.get("thing") or it.get("name"))


def _among(here: dict[str, dict[str, Any]], name: Any) -> str | None:
    """Which of those in the scene a name means: "fluffy", or "cat" when Fluffy is the cat."""

    k = staging.key(name)
    if not k or k in here:
        return k or None
    for kind_of in (staging.thing_name, staging.creature_name):
        kind = kind_of(k)
        for n, it in here.items():
            if kind and kind in (kind_of(n), *(kind_of(it.get(f)) for f in ("name", "thing", "species") if it.get(f))):  # fmt: skip
                return n
    return None


#: Said of whoever is there already, or of nobody.
NOBODY_NEW = {
    "all", "both", "everyone", "everybody", "they", "them", "he", "she", "it", "lead", "other", "others",
    "camera", "viewer", "narrator", "screen", "title", "caption", "captions", "text", "words",
}  # fmt: skip


def _turn_up(scene: dict[str, Any]) -> None:
    """Whoever does something is there, whether or not they were listed ("2 dog arrive")."""

    here = {_named(it): it for it in scene.get("here") or []}
    for a in scene.get("acts") or []:
        who = staging.key(a.get("who"))
        if who and who not in NOBODY_NEW and not _among(here, who):
            here[who] = {"id": who}
    scene["here"] = list(here.values())


def afterwards(scene: dict[str, Any]) -> list[dict[str, Any]]:
    """Who and what is still there when a scene has played out, and where it ended up."""

    left = {_named(it): copy.deepcopy(it) for it in scene.get("here") or []}

    def one(name: Any) -> str | None:
        return _among(left, name)

    for it in left.values():
        moves = [staging.key(m.get("do")) for m in it.get("moves") or [] if isinstance(m, dict)]
        it.pop("moves", None)
        if set(moves) & _ENDS:
            it["_gone"] = True
        elif moves and moves[-1] in ("on", "off"):
            it["on"] = moves[-1] == "on"
    acts = sorted(scene.get("acts") or [], key=lambda a: float(a.get("at") or 0))
    # Whatever they came in holding counts too, or it can never be thrown away.
    hands: dict[str, str] = {
        staging.key(str(it["where"])[8:]): n
        for n, it in left.items()
        if str(it.get("where") or "").startswith("hand of ")
    }
    for a in acts:
        who, do = one(a.get("who")), staging.key(a.get("do"))
        does = staging.action_name(do) or do
        it = one(a.get("target"))
        if who and do in ("leave", "exit", "walk-off", "go-away", "walk-out"):
            left[who]["_gone"] = True
        elif who and does in _ENDS | {"off", "on"} and staging.key(a.get("do")) in _ENDS | _CAME:
            if staging.thing_name(who) and does in _ENDS:
                left[who]["_gone"] = True
            elif does in ("on", "off"):
                left[who]["on"] = does == "on"
        elif who and a.get("to") is not None and does in ("walk", "run", "march", "sneak", "walk-sad", "jump"):  # fmt: skip
            left[who]["at"] = a["to"]
        if does in _KEEPS and it and who and it != who and does != "hold-out":
            left[it]["where"] = f"hand of {who}"
            left[it].pop("at", None)
            hands[who] = it
        elif does == "put-down" and who and hands.get(who) in left:
            left[hands[who]]["where"] = staging.key(a.get("target")) or "floor"
            hands.pop(who)
        elif does in _LOSES and who:
            lost = hands.pop(who, None) or (it if does == "eat" else None)
            if lost in left:
                left[lost]["_gone"] = True
            elif left[who].get("holding"):
                left[who].pop("holding")
        elif does == "give" and who and it and hands.get(who) in left:
            left[hands.pop(who)]["where"] = f"hand of {it}"
    return [it for it in left.values() if not it.pop("_gone", False)]


def carry_over(scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A scene marked ``same`` is the scene before, a moment later: whoever and whatever was
    left there is still there, with what this scene adds or changes."""

    out: list[dict[str, Any]] = []
    for sc in scenes:
        sc = dict(sc)
        before = out[-1] if out else None
        if before is not None and not sc.get("place") and not sc.get("background"):
            sc["place"] = before.get("place")
        if before is not None and sc.get("same"):
            here = {_named(it): it for it in afterwards(before)}
            for it in sc.get("here") or []:
                name = _named(it)
                here[name] = {**here.get(name, {}), **{k: v for k, v in it.items() if v is not None}}  # fmt: skip
            for name in sc.get("gone") or []:
                here.pop(staging.key(name), None)
            sc["here"] = list(here.values())
            for k in ("place", "time", "colors", "front", "background", "weather"):
                if not sc.get(k) and before.get(k):
                    sc[k] = before[k]
        _turn_up(sc)
        out.append(sc)
    return out
