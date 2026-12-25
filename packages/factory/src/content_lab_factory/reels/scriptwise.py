"""What the script says about the things in a scene, where the storyboard left it out.

A quick storyboard lists "card in hand of fern" and leaves out that it has two stars on it, calls
the fern "droopy" once and never again, and puts five plants in the cast when only one of them
ever does anything. The script it was written from knows all of that. This reads it from there:

    - what is written on what somebody holds up ("a card with two stars", "a sign saying 'help'")
    - which plant hangs its head, and the moment it is watered and stands up again
    - who in the cast is somebody, and what is only a thing
"""

from __future__ import annotations

import re
from typing import Any

from content_lab_factory.reels import shorthand, staging

#: Held up or hung up to be read: blank, they say nothing at all.
READ = {
    "score-card", "sign", "signpost", "note", "paper", "poster", "whiteboard", "blackboard", "clipboard", "certificate",
    "contract", "ticket", "receipt", "price-tag", "name-badge", "scroll", "envelope", "flag", "speech-bubble", "newspaper",
    "scoreboard", "trophy", "medal", "calendar", "t-shirt",
}  # fmt: skip
#: Of those, the ones that can also be a shape worth a drawing of their own.
SHAPED = {"trophy", "medal", "flag", "t-shirt", "calendar", "scoreboard"}
_STARS = re.compile(r"\b(zero|no|one|two|three|four|five|[0-5])(?:[ -](?:gold|golden|yellow|big|little|small|tiny|red|black|drawn|hand-drawn|shiny))*[ -](?:stars?|★|⭐)", re.IGNORECASE)  # fmt: skip
_OUT_OF = re.compile(r"\b(zero|no|one|two|three|four|five|[0-5])\s*(?:/|out of|of)\s*(five|5)[ -]*(?:gold |yellow )?(?:stars?|★|⭐)", re.IGNORECASE)  # fmt: skip
_GLYPHS = re.compile(r"[★⭐☆]{1,5}")
_IN_QUOTES = re.compile(r"[“\"‘']([^“”\"‘’']{1,60}(?:['’](?:t|s|m|re|ll|ve|d)\b[^“”\"‘’']{0,50})*)[”\"’'](?![a-z])")  # fmt: skip
_COUNT = {"zero": "0", "no": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5"}

#: The potted plants that hang when they are thirsty (toon/Potted.tsx).
PLANTS = {
    "plant", "fern", "tulips", "orchid", "sunflower", "daisies", "roses", "daffodils", "lavender", "succulent", "aloe",
    "snake-plant", "spider-plant", "monstera", "ivy", "basil", "bonsai", "venus-flytrap", "bamboo", "money-plant",
}  # fmt: skip
_DROOPING = r"droop\w*|wilt\w*|thirsty|dying|dried[- ]out|dried[- ]up|withere?d?|withering|neglected|limp|parched|shrivel\w*|sagg?\w*|half[- ]dead|unwatered"  # fmt: skip
_PERKED = re.compile(r"\b(?:perks?|perked|perking|revives?|stands? (?:back )?up|straightens?|springs? back|lifts? (?:its|their|her|his) (?:head|leaves))\b", re.IGNORECASE)  # fmt: skip
_WATERED = {"pour", "water", "spray", "watering", "sprinkle", "mist"}
_FLORIST = re.compile(r"\b(?:flower|plant)[- ](?:market|stall|shop|stand)|\bflorist|\borchid stall|\bgarden cent", re.IGNORECASE)  # fmt: skip
_GREENERY = re.compile(r"\b(?:plants?|flowers?|florists?|ferns?|cactus|cacti|gardens?|gardening|tulips?|orchids?|succulents?|seedlings?|leaves|soil|potted)\b", re.IGNORECASE)  # fmt: skip


def _text(spec: dict[str, Any] | None) -> str:
    """The stage directions of a beat, then its words."""

    spec = spec or {}
    said = [str(ln) for ln in spec.get("lines") or []] + [str(spec.get("said") or "")]
    return ". ".join(str(t) for t in (spec.get("action") or "", *said) if t)


def of(scene: dict[str, Any], index: int, script: list[dict[str, Any]]) -> dict[str, Any]:
    beat = scene.get("beat", index)
    return script[beat] if isinstance(beat, int) and 0 <= beat < len(script) else {}


# ---- somebody, or only a thing -----------------------------------------------------------


def only_things(
    cast: dict[str, dict[str, Any]], scenes: list[dict[str, Any]], subject: str, does_itself: Any
) -> dict[str, dict[str, Any]]:
    """Takes the things that never do anything out of the cast, and hands them back: a row of pots
    nobody ever hears from doesn't stand there with faces on."""

    busy = set()
    for sc in scenes:
        for a in sc["acts"]:
            if a.get("who") and not does_itself(a.get("do")):
                busy.add(staging.key(a["who"]))
    if not busy or busy & {"all", "everyone", "everybody", "they", "them"}:
        return {}
    about = {w for w in re.findall(r"[a-z]+", str(subject).lower())}
    about |= {n for w in about if (n := staging.thing_name(w))}
    out = {}
    for name, who in list(cast.items()):
        if not who.get("thing") or who.get("species") or name in busy:
            continue
        kind = staging.thing_name(who["thing"]) or staging.thing_name(name)
        if {name, kind, shorthand.head(str(who["thing"]))} & about:
            continue
        out[name] = {k: v for k, v in cast.pop(name).items() if k != "id"}
    return out


def among_plants(cast: dict[str, dict[str, Any]], scenes: list[dict[str, Any]], about: str) -> None:
    """In a reel about plants a pot is one to plant something in, not one to boil an egg in, and
    a stall at the flower market sells flowers."""

    if len(_GREENERY.findall(about)) < 2:
        return
    means = {"pot": "plant-pot"}
    if _FLORIST.search(about):
        means["market-stall"] = "flower-stall"
        for sc in scenes:
            if staging.key(sc.get("place")) in ("market", "market-aisle", "market-stall", "market-lane", "stall"):  # fmt: skip
                sc["place"] = "flower market"
    everything = [*cast.values(), *(it for sc in scenes for it in sc["here"])]
    for it in everything:
        named = it.get("thing") or it.get("name") or it.get("id")
        kind = staging.thing_name(named)
        if it.get("svg") or kind not in means or re.search(r"cook|sauce|stock|soup|stew|fruit|veg", str(named)):  # fmt: skip
            continue
        it["thing"] = means[kind]
        it.setdefault("id", staging.key(named))
        it.pop("name", None)


# ---- what is written on it ---------------------------------------------------------------


def stars_in(text: str) -> str | None:
    if m := _GLYPHS.search(text):
        return m[0]
    if m := _OUT_OF.search(text):
        got, of = (_COUNT.get(n.lower(), n) for n in m.groups())
        return f"{got} out of {of} stars"
    if m := _STARS.search(text):
        n = _COUNT.get(m[1].lower(), m[1])
        return f"{n} star" + ("" if n == "1" else "s")
    return None


def written(scene: dict[str, Any], spec: dict[str, Any], *, rated: bool) -> None:
    """Puts on a card, a sign or a note what the script has on it."""

    action, words = str(spec.get("action") or ""), _text(spec)
    for it in scene["here"]:
        named = it.get("thing") or it.get("name") or it.get("id")
        kind = staging.thing_name(named)
        if it.get("says") or it.get("svg") or kind not in READ:
            continue
        nouns = {shorthand.head(str(named)), kind, kind.split("-")[-1]} - {None, ""}
        for m in re.finditer(rf"\b(?:{'|'.join(re.escape(n) for n in sorted(nouns))})\b", action, re.IGNORECASE):  # fmt: skip
            clause = re.split(r"[.;]", action[m.end() :])[0]
            if q := _IN_QUOTES.search(clause):
                it["says"] = q[1].strip()
            elif s := stars_in(clause):
                it["says"] = s
            if it.get("says"):
                break
            before = re.split(r"[.;,]", action[: m.start()])[-1]
            if s := stars_in(before[-30:]):  # "a two-star card"
                it["says"] = s
                break
        if not it.get("says") and kind == "score-card" and rated and (s := stars_in(words)):
            it["says"] = s


def no_blanks(scene: dict[str, Any]) -> None:
    """A score card with no score on it is a sheet of paper in front of somebody's face."""

    for it in list(scene["here"]):
        kind = staging.thing_name(it.get("thing") or it.get("name") or it.get("id"))
        if kind != "score-card" or it.get("says") or it.get("svg"):
            continue
        scene["here"].remove(it)
        names = {staging.key(it.get(k)) for k in ("id", "name", "thing") if it.get(k)}
        for a in scene["acts"]:
            if staging.key(a.get("target")) in names:
                a.pop("target")


# ---- droops, and stands up again -----------------------------------------------------------


def _hangs(text: str, names: set[str]) -> bool:
    """ "The droopy fern", "her fern is wilting": said of this plant and no other."""

    who = "|".join(re.escape(n.replace("-", " ")) for n in sorted(names, key=len, reverse=True))
    gap = r"(?:[\w'’-]+[ ,]+){0,3}?"
    said = rf"\b(?:{_DROOPING})\b[ ,]+{gap}(?:{who})\b|\b(?:{who})(?:'s|’s)?\b[ ,]+{gap}(?:{_DROOPING})\b"
    return bool(re.search(said, text, re.IGNORECASE))


def droops(
    scenes: list[dict[str, Any]],
    cast: dict[str, dict[str, Any]],
    script: list[dict[str, Any]],
    subject: str = "",
) -> None:
    """How far each plant hangs in each scene (`sag`), and when it perks up (`perks`)."""

    hanging: dict[str, bool] = {}
    for i, sc in enumerate(scenes):
        spec = of(sc, i, script)
        plants = {}
        for it in sc["here"]:
            look = cast.get(staging.key(it.get("id")), {})
            named = it.get("thing") or look.get("thing") or it.get("name") or it.get("id")
            kind = staging.thing_name(named) or staging.thing_name(it.get("id"))
            if kind in PLANTS:
                plants[staging.key(it.get("id") or named)] = (it, kind, str(look.get("thing") or named))  # fmt: skip
        action = str(spec.get("action") or "")
        for name, (it, kind, named) in plants.items():
            names = {name, kind, kind.rstrip("s")} | ({"plant"} if len(plants) == 1 else set())
            if name not in hanging:
                hanging[name] = bool(re.search(rf"\b(?:{_DROOPING})\b", named, re.IGNORECASE)) or _hangs(subject, names)  # fmt: skip
            wet = [float(a.get("at") or 0) for a in sc["acts"] if _WATERED & set(staging.verb_forms(staging.key(a.get("do")))) and staging.key(a.get("target")) in names]  # fmt: skip
            better = _PERKED.search(action)
            if not hanging[name] and not wet and _hangs(action, names):
                hanging[name] = True
            if not hanging[name]:
                continue
            it["sag"] = 0.85
            if wet or (better and len(plants) == 1) or (better and re.search("|".join(names), action, re.IGNORECASE)):  # fmt: skip
                it["perks"] = round((min(wet) + 0.7) if wet else float(spec.get("seconds") or 3) * 0.55, 2)  # fmt: skip
                hanging[name] = False
