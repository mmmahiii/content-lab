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
_ONTO = {"into", "onto", "on", "in", "at", "over", "to"}
_POSES = {"sitting": "sit", "seated": "sit", "sat": "sit", "lying": "lie", "kneeling": "kneel", "sleeping": "sleep", "asleep": "sleep"}  # fmt: skip
_NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "dozen": 12, "twenty": 20, "hundred": 60, "hundreds": 60, "dozens": 24, "several": 5}  # fmt: skip
_COUNTED = re.compile(
    rf"(?:(?:piles?|stacks?|heaps?|rows?|walls?|crowds?|groups?|towers?|swarms?|flocks?|bunch|lots|load|mountain)\s+of\s+(?:(\d{{1,2}}|{'|'.join(_NUMBERS)})\s+)?"
    rf"|(\d{{1,2}}|{'|'.join(_NUMBERS)})\s+(?:of\s+)?)(?=[a-z])",
    re.IGNORECASE,
)
_SIZES = {"tiny": 0.5, "small": 0.7, "big": 1.35, "large": 1.35, "huge": 1.8, "giant": 2.2}


def _plain(text: str) -> str:
    text = " ".join(text.replace("“", '"').replace("”", '"').split()).strip(" ,;.")
    return _ARTICLE.sub("", text)


_PLURAL = {"men", "women", "people", "children", "mice", "geese", "sheep", "fish", "police", "teeth", "feet", "dice"}  # fmt: skip


def _several(name: str, counted: bool) -> bool:
    """Is "12 sticky notes" twelve of something? "A 2 litre bottle" is one bottle, and "a stack of
    books" is one stack, which is a thing of its own."""

    last = name.split(",")[0].strip().split(" ")[-1].lower()
    if last not in _PLURAL and (not last.endswith("s") or last.endswith("ss")):
        return False
    return counted or staging.key(last) not in staging.THINGS


def head(text: str) -> str:
    """What a description is a description of: "ana: a tired woman, red scarf" is a woman."""

    clause = re.split(r",|\s(?:who|with|in|on|wearing)\s", _plain(text.rpartition(":")[2]))[0]
    before, of, _ = clause.partition(" of ")
    return (before if of else clause).strip().split(" ")[-1].lower()


def _drawn(name: str) -> bool:
    return bool(staging.thing_name(name) or staging.creature_name(name))


_DOING = re.compile(
    r"\s+((?!holding|carrying|wearing|sitting|standing|lying|leaning (?:on|against)|hanging|kneeling|sleeping|waiting|resting|perched|floating|facing|saying|reading|nothing|morning|evening|ceiling|building)[a-z]{3,}ing)"
    r"(?:\s+(?:to|towards?|at|for|over|past|after|with)\s+(?:the\s+)?([a-z][\w' -]*?))?(?=\s*(?:[@#*,(]|\bon\b|\bin\b|$))",
    re.IGNORECASE,
)


#: Whose hands, when a line does not say ("mug in both hands").
SOMEBODY = "somebody"
#: "comb holding hand of him": the comb is in his hand; the comb is not holding anything.
_IN_THE_HAND = re.compile(
    r"\b(?:held |holding |being held )(?:in |by )?(?:the )?(?:hands?|arms) (?:of|by) (?:the )?([\w-]+)",
    re.IGNORECASE,
)
_IN_HANDS = re.compile(
    r"\bin (?:both |one |either |the |a |her |his |their )?hands?(?! of)(?=\s*(?:[@#(]|x\d|$))",
    re.IGNORECASE,
)


#: Worn, but not a whole outfit, so casting.LOOKS leaves it.
_BITS_WORN = re.compile(
    r"\sin\s+((?:[\w'-]+\s+){0,3}(?:socks?|slippers|shoes|boots|trainers|heels|sandals|underwear|boxers|pants|tights"
    r"|headphones|curlers|rollers|face mask))(?=\s+(?:on|at|in|under|behind|beside|by)\s|\s*$)"
)


def there(line: Any) -> dict[str, Any] | None:
    """Somebody or something in the scene: name, where, how it looks today."""

    if isinstance(line, dict):
        return line
    text = str(line or "")
    out: dict[str, Any] = {}
    asides: list[str] = []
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
    for m in reversed(list(re.finditer(r"\s*\(([^()]*)\)", text))):
        # "founder (happy)" is the founder, in a good mood, not a thing of that name.
        said = _plain(m[1])
        if feeling := staging.feeling(said):
            out["feeling"] = feeling
        elif said and m.start():
            asides.append(said)
        text = text[: m.start()] + " " + text[m.end() :]
    if m := re.search(r"\bfacing\s+(left|right)\b", text):
        out["facing"] = m[1]
        text = text[: m.start()] + " " + text[m.end() :]
    looks = []
    while (m := casting.LOOKS.search(text)) and not _drawn(head(text[: m.start()])):
        looks.append(_plain(m[1] or m[2]))
        text = text[: m.start()] + " " + text[m.end() :]
    if (m := _BITS_WORN.search(text)) and m.start():
        looks.append(_plain(m[1]))  # "him in white socks on floor" is on the floor, in socks
        text = text[: m.start()] + " " + text[m.end() :]
    if m := re.search(r"\s+(?:being\s+)?(?:carried|held|hugged|cradled|clutched)(?:\s+(?:past|along|away|in the arms))?\s+by\s+(?:the\s+)?([\w'-]+)", text):  # fmt: skip
        # "plant carried by founder" is a plant, in the founder's hands.
        out["where"] = f"hand of {staging.key(m[1])}"
        text = text[: m.start()] + " " + text[m.end() :]
    if m := _DOING.search(text):
        # "tulip leaning to fern": the tulip, and what it is doing as the scene opens.
        name = _plain(text[: m.start()].rpartition(":")[2])
        does = next((f for f in staging.verb_forms(m[1].lower())[1:] if staging.knows_action(f)), None)  # fmt: skip
        if name and does and not staging.thing_name(f"{name} {m[1]}"):
            out["does"] = {"do": does} | ({"target": _plain(m[2])} if m[2] else {})
            text = text[: m.start()] + " " + text[m.end() :]
    if m := _IN_THE_HAND.search(text) or _IN_HANDS.search(text):
        out["where"] = f"hand of {staging.key(m[1]) if m.re is _IN_THE_HAND else SOMEBODY}"
        text = text[: m.start()] + " " + text[m.end() :]
    if m := re.search(r"\b(?:holding|with|carrying)\s+(.+?)(?=\s+(?:on|in|at|to|under|beside|behind|near)\s|$)", text):  # fmt: skip
        out["holding"] = _plain(m[1])
        text = text[: m.start()] + " " + text[m.end() :]
    if m := re.match(r"\s*([\w' -]{1,40}?)\s*[:=]\s*(.+)$", text, re.DOTALL):
        name = m[1]
        if n := re.match(r"(\d{1,2})\s+(?=[a-z])", name):
            # "40 loose: fries": forty of them, called "loose".
            out.setdefault("many", int(n[1]))
            name = name[n.end() :]
        out["id"] = staging.key(name)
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
    if (m := _COUNTED.match(name)) and _several(name[m.end() :], bool(m[1] or m[2])):
        # "three cats", "12 sticky notes", "a pile of 20 boxes"
        n = m[1] or m[2] or ""
        out.setdefault("many", int(n) if n.isdigit() else _NUMBERS.get(n.lower(), 12))
        name = name[m.end() :]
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
    if looks or asides:
        out["wears"] = ", ".join([*looks, *asides])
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
    tool = ""
    if m := re.search(r"\s+using\s+(.+)$", text):
        tool, text = m[1], text[: m.start()]
    if m := re.search(r"\s+(?:using|with)\s+(.+)$", aim):
        tool, aim = m[1], aim[: m.start()]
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
    if tool:
        out["using"] = staging.key(_plain(tool))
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
            if (w := "-".join(did[:n])) in _ENDS | _CAME
            or staging.knows_action(w)
            or staging.happening(w, thing=True)
        ),
        len(did),
    )
    rest = did[n:]
    using = ""
    if target is None and "with" in rest[1:]:
        # "hit nail with hammer"
        at = rest.index("with", 1)
        using, rest = "-".join(w for w in rest[at + 1 :] if w not in _SMALL_WORDS), rest[:at]
    elif target is None and (at := next((i for i, w in enumerate(rest) if i and w in _ONTO and rest[i + 1 :]), 0)):  # fmt: skip
        # "pour coffee into mug", "throw ball at dog"
        using, rest = "-".join(w for w in rest[:at] if w not in _SMALL_WORDS), rest[at + 1 :]
    left = "-".join(w for w in rest if w not in _SMALL_WORDS)
    if target is not None:
        using = left  # "pour watering can > fern"
    aim = target or left
    return {"do": "-".join(did[:n])} | ({"target": aim} if aim else {}) | ({"using": using} if using else {})  # fmt: skip


def _does(word: str) -> bool:
    return bool(word in _ENDS | _CAME or staging.knows_action(word) or staging.happening(word, thing=True))  # fmt: skip


def by_name(a: dict[str, Any], names: list[str]) -> dict[str, Any]:
    """ "tomato plant grow" is the tomato plant growing, not a tomato that plants something:
    once everyone's name is known, the longest one a line starts with is who it is about."""

    words = str(a.get("words") or "")
    who = max((n for n in names if "-" in n and words.startswith(f"{n}-")), key=len, default=None)
    first = staging.key(a.get("who"))
    if not who and first not in names and first not in NOBODY_NEW and not _drawn(first):
        # "soggy fries steam": nobody is called Soggy, and fries are a thing.
        parts = words.split("-")
        tries = ("-".join(parts[:n]) for n in range(2, min(4, len(parts))))
        who = next((w for w in tries if staging.thing_name(w) and _does(parts[w.count("-") + 1])), None)
    if not who:
        return a
    did = words[len(who) + 1 :].split("-")
    aim = a.get("target")
    # Only what came after ">" is still what it is done to.
    if aim and words.endswith(f"-{staging.key(aim)}"):
        aim = None
    # "using teapot" was taken out of the line before its words were counted.
    tool = a.get("using")
    told = {"using": tool} if tool and staging.key(tool) not in words else {}
    return {**{k: v for k, v in a.items() if k not in ("target", "using")}, "who": who, **_deed(did, aim), **told}  # fmt: skip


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


# ---- before the lines are read -----------------------------------------------------------

#: A cast called "her" and "him" reads as no name at all: "her sit > bed" is "sit > bed".
_CALLED = {"her": "woman", "she": "woman", "him": "man", "he": "man", "they": "person", "them": "person"}
_SAID = re.compile(r"\"[^\"]*\"|“[^”]*”|(?<=\s)'[^']*'(?=\s|$)")
#: "1.4 dark: black laptop on front": a thing that comes into the scene while it plays.
_COMES_IN = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*s?\s+([a-z][\w-]*)\s*:\s+([^>]+)$", re.IGNORECASE)


def tidy(board: Any) -> Any:
    """The storyboard with two slips of the pen put right before anything is read: people whose
    name is a pronoun, and things written among the acts that belong among who is there."""

    if not isinstance(board, dict) or not isinstance(board.get("scenes"), list):
        return board
    board = copy.deepcopy(board)
    cast = [p for p in board.get("cast") or [] if isinstance(p, dict)]
    taken = {staging.key(p.get("id")) for p in cast}
    names: dict[str, str] = {}
    for p in cast:
        old = staging.key(p.get("id"))
        if new := _CALLED.get(old):
            while new in taken:
                new += "-2"
            taken.add(new)
            names[old] = p["id"] = new
    named = re.compile(rf"(?<![\w-])({'|'.join(names)})(?![\w-])", re.IGNORECASE) if names else None

    # "soggy under tray: ..." in `draw` is the name of one thing, not something under a tray.
    whole = {}
    for line in board.get("draw") or []:
        name = str(line).partition(":")[0].strip()
        if ":" in str(line) and re.search(r"\s(?:on|in|with|under|at|over|to|by|behind|of)\s", name):
            whole[name] = re.sub(r"\s+", "-", name)
    drawn = re.compile("|".join(rf"(?<![\w-]){re.escape(n)}(?![\w-])" for n in sorted(whole, key=len, reverse=True)), re.IGNORECASE) if whole else None  # fmt: skip
    lower = {k.lower(): v for k, v in whole.items()}

    def one(line: Any) -> Any:
        return drawn.sub(lambda m: lower[m[0].lower()], line) if drawn and isinstance(line, str) else line  # fmt: skip

    if whole:
        board["draw"] = [one(line) for line in board["draw"]]

    def said(line: Any) -> Any:
        line = one(line)
        if isinstance(line, dict):
            held = line.get("where")
            if isinstance(held, str) and (owner := names.get(staging.key(held.removeprefix("hand of ")))):  # fmt: skip
                line = {**line, "where": f"hand of {owner}" if held.startswith("hand of ") else owner}
            return {k: names.get(staging.key(v), v) if k in ("id", "who", "target", "on") and isinstance(v, str) else v for k, v in line.items()}  # fmt: skip
        if named is None or not isinstance(line, str):
            return line
        out, at = [], 0
        for q in _SAID.finditer(line):
            out += [named.sub(lambda m: names[m[1].lower()], line[at : q.start()]), q.group()]
            at = q.end()
        return "".join([*out, named.sub(lambda m: names[m[1].lower()], line[at:])])

    for sc in board["scenes"]:
        if not isinstance(sc, dict):
            continue
        for part in ("here", "acts", "shots", "gone", "people", "things", "animals"):
            if isinstance(sc.get(part), list):
                sc[part] = [said(line) for line in sc[part]]
        acts, come = [], []
        for line in sc.get("acts") if isinstance(sc.get("acts"), list) else []:
            m = _COMES_IN.match(line) if isinstance(line, str) else None
            if m:
                come.append((m[1], m[2], m[3]))
            else:
                acts.append(line)
        if come:
            for at, name, what in come:
                sc["here"] = [*(sc.get("here") or []), f"{name}: {what}"]
                begins = re.compile(rf"\s*[\d.]+\s+{re.escape(name)}\s+(?:appear|arrive|land|enter)", re.IGNORECASE)  # fmt: skip
                if not any(isinstance(a, str) and begins.match(a) for a in acts):
                    acts.append(f"{at} {name} appear")
            sc["acts"] = acts
    return board


# ---- from one scene to the next ----------------------------------------------------------

_ENDS = {"vanish", "fall", "fly", "drive", "roll", "explode"}
_CAME = {"land", "arrive", "appear", "grow", "shrink", "shake", "bounce", "spin", "slide", "open", "close", "on", "off"}  # fmt: skip
_KEEPS = {"pick-up", "take", "peel", "carry", "catch", "hold-out"}
_LOSES = {"throw", "eat", "drop"}


def holder(where: Any) -> str | None:
    """Whose hands: "hand of ana", "in ana's arms", "on the king's lap"."""

    m = re.match(r"(?:in-|on-)?(?:the-)?(?:arms?|hands?|lap)-of-(.+)$|(?:in-|on-)?(.+?)['’]?s?-(?:arms?|hands?|lap)$", staging.key(where))  # fmt: skip
    return re.sub(r"['’](?:s)?$", "", (m[1] or m[2]).removeprefix("the-")) if m else None


def _named(it: dict[str, Any]) -> str:
    return staging.key(it.get("id") or it.get("species") or it.get("thing") or it.get("name"))


def _among(here: dict[str, dict[str, Any]], name: Any) -> str | None:
    """Which of those in the scene a name means: "fluffy", or "cat" when Fluffy is the cat."""

    k = staging.key(name)
    if not k or k in here:
        return k or None
    if longer := next((n for n in here if n.startswith(f"{k}-")), None):
        return longer if "-" in k else _of_a_kind(here, k) or longer
    return _of_a_kind(here, k)


def _of_a_kind(here: dict[str, dict[str, Any]], k: str) -> str | None:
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
        if not who or who in NOBODY_NEW:
            continue
        they = _among(here, who)
        if they is None:
            here[who] = {"id": who}
        elif they != who and staging.thing_name(who) and not staging.creature_name(who):
            a["who"] = they  # "soggy fries steam" is the pile of soggy fries that is there
    scene["here"] = list(here.values())


#: What somebody sitting or lying down has to get up for.
GETS_UP = {
    "walk", "walk-sad", "march", "sneak", "run", "chase", "jump", "hop", "dance", "cheer", "celebrate", "push", "pull",
    "lift", "kneel", "float", "fly", "fall", "trip", "slip", "collapse", "bow", "hide", "handshake", "high-five", "hug",
    "squat", "stand", "climb", "back-away", "ride", "arrive", "leave",
}  # fmt: skip
_SETTLES = {"sit", "lie", "flop", "sleep"}


def afterwards(scene: dict[str, Any]) -> list[dict[str, Any]]:
    """Who and what is still there when a scene has played out, and where it ended up."""

    left = {_named(it): copy.deepcopy(it) for it in scene.get("here") or []}

    def one(name: Any) -> str | None:
        return _among(left, name)

    for it in left.values():
        it.pop("still", None)
        moves = [staging.key(m.get("do")) for m in it.get("moves") or [] if isinstance(m, dict)]
        it.pop("moves", None)
        it.pop("fx", None)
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
        if who and does in _SETTLES:
            left[who]["settled"] = {"do": does, "target": a.get("target")}
        elif who and (does in GETS_UP or do in GETS_UP or a.get("to") is not None):
            left[who].pop("settled", None)
        goes_on = staging.happening(do, thing=bool(staging.thing_name(who or "") or (left.get(who or "") or {}).get("thing")))  # fmt: skip
        if who and goes_on in staging.LASTING:
            left[who]["still"] = goes_on
        elif it and staging.puts_out(do) and left[it].get("still"):
            # A fire that has been put out still smokes.
            left[it]["still"] = "smoke" if left[it].pop("still") == "burn" else None
        if who and do in ("leave", "exit", "walk-off", "go-away", "walk-out"):
            left[who]["_gone"] = True
        elif who and does in _ENDS | {"off", "on"} and staging.key(a.get("do")) in _ENDS | _CAME:
            if staging.thing_name(who) and does in _ENDS:
                left[who]["_gone"] = True
            elif does in ("on", "off"):
                left[who]["on"] = does == "on"
        elif who and a.get("to") is not None and does in ("walk", "run", "march", "sneak", "walk-sad", "jump"):  # fmt: skip
            left[who]["at"] = a["to"]
            # They got up to walk there.
            for k in ("where", "how", "pose"):
                left[who].pop(k, None)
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


def _goes(here: dict[str, dict[str, Any]], line: Any, listed: set[str]) -> None:
    """Takes away what `gone` names, also when it is written out in full: "tray of chips on
    counter" is the tray, and "dad holding a comb" is the comb, not dad."""

    if staging.key(line) in here:
        here.pop(staging.key(line))
        return
    said = there(line) or {}
    name = next((n for n in (staging.key(said.get("id")), *(n for n in here if staging.key(line).startswith(f"{n}-"))) if n in here), None)  # fmt: skip
    if name is None:
        for it in here.values():
            if it.get("holding") and staging.key(it["holding"]) == staging.key(line):
                it.pop("holding")
        return
    if said.get("holding"):
        here[name].pop("holding", None)
        for n in [n for n, it in here.items() if holder(it.get("where")) == name]:
            here.pop(n)
    elif name not in listed:
        here.pop(name)


def _still_sitting(sc: dict[str, Any], here: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Whoever sat or lay down when the scene cut away still does when it cuts back, until
    something gets them on their feet. They used to stand up between two pictures."""

    acts = sorted(sc.get("acts") or [], key=lambda a: float(a.get("at") or 0))
    out = []
    for name, it in here.items():
        how = it.get("settled")
        if not how:
            continue
        first = next((a for a in acts if _among(here, a.get("who")) == name), {})
        does = staging.action_name(first.get("do")) or staging.key(first.get("do"))
        if float(first.get("at") or 0) <= 0.3 and (does in _SETTLES | GETS_UP or staging.key(first.get("do")) in GETS_UP):  # fmt: skip
            continue
        if how.get("target") and _among(here, how["target"]) is None:
            continue  # the chair has gone
        out.append({"at": -1, "who": name, **{k: v for k, v in how.items() if v}})
    return out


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
            # "gone: laptop" beside a new line for the laptop is the old one swapped for the new.
            listed = {_named(it) for it in sc.get("here") or []}
            for name in sc.get("gone") or []:
                _goes(here, name, listed)
            for it in sc.get("here") or []:
                name = _named(it)
                was = dict(here.get(name, {}))
                if it.get("where") and it.get("at") is None:
                    was.pop("at", None)  # back on the bed is where the bed is
                if it.get("where") and staging.key(it["where"]) not in (staging.key(was.get("where")), staging.key((was.get("settled") or {}).get("target"))):  # fmt: skip
                    was.pop("settled", None)  # somewhere else now
                if was.get("holding") and not it.get("holding"):
                    was.pop("holding")  # listed again with nothing in their hands
                here[name] = {**was, **{k: v for k, v in it.items() if v is not None}}
            now = {_named(it) for it in sc.get("here") or []}
            full = {holder(here[n].get("where")) for n in now if n in here} - {None}
            for n in [n for n, it in here.items() if n not in now and holder(it.get("where")) in full]:  # fmt: skip
                # Somebody comes back with a new plant in their arms: the watering can is put away.
                here.pop(n)
            sc["here"] = list(here.values())
            on = {staging.key(a.get("who")) for a in sc.get("acts") or [] if staging.happening(a.get("do"), thing=True)}  # fmt: skip
            # Burning when the scene cut away, burning when it cuts back.
            sc["acts"] = [{"at": -1, "who": n, "do": it["still"]} for n, it in here.items() if it.get("still") and n not in on] + list(sc.get("acts") or [])  # fmt: skip
            sc["acts"] = _still_sitting(sc, here) + sc["acts"]
            for k in ("place", "time", "colors", "front", "background", "weather"):
                if not sc.get(k) and before.get(k):
                    sc[k] = before[k]
        _turn_up(sc)
        out.append(sc)
    return out
