"""How famous characters are dressed, so that a fan knows them at a glance.

REEL_0072 told the story of Spider-Man and Gwen Stacy with "Web Kid" in a teal business suit and a
bald "Glider Jack" in an orange one; in REEL_0069 Batman had no mask. A planner describes a costume
differently each time and the wardrobe understands half of it. For the ones that come up again and
again the costume is simply known. Anybody who isn't here is dressed from their `look`, as before.
"""

from __future__ import annotations

import re
from typing import Any

_RED, _BLUE, _GOLD, _GREEN = "#d62828", "#1f4fb5", "#f2b01e", "#3f9b46"
_BLACK, _GREY, _PURPLE, _WHITE = "#1d1d26", "#6b7280", "#6a3fa0", "#f4f4f4"
_PALE, _TAN, _BROWN = "#f3cfb3", "#e0a878", "#7a4a2b"


def _hero(top: str, bottom: str = "", accent: str = "", mask: str = "none", cape: bool = False, **more: Any) -> dict[str, Any]:  # fmt: skip
    accent = accent or top
    return {"outfit": "superhero", "top_color": top, "bottom_color": bottom or top, "tights": bottom or top, "accent": accent, "accessory": mask, "cape": cape, "gloves": accent, "shoe_color": accent, "skin": _PALE, "beard": None} | more  # fmt: skip


def _plain(outfit: str, top: str, bottom: str, hair: str, hair_color: str, **more: Any) -> dict[str, Any]:
    return {"outfit": outfit, "top_color": top, "bottom_color": bottom, "hair": hair, "hair_color": hair_color, "accessory": "none", "skin": _PALE, "beard": None} | more  # fmt: skip


_SHE = {"lashes": True}
#: name, and what else they are called, to what they wear.
KNOWN: dict[str, dict[str, Any]] = {
    "spider-man|spiderman|spidey": _hero(_RED, _BLUE, _RED, "web-mask"),
    "miles morales": _hero(_BLACK, _BLACK, _RED, "web-mask", skin=_BROWN),
    "spider-gwen|ghost-spider": _hero(_WHITE, _BLACK, _WHITE, "web-mask", **_SHE),
    "venom": _hero(_BLACK, _BLACK, _BLACK, "monster-mask", build="mighty"),
    "green goblin|the goblin": _hero(_PURPLE, _GREEN, _GREEN, "monster-mask"),
    "deadpool": _hero(_RED, _BLACK, _RED, "full-mask", gloves=_BLACK, shoe_color=_BLACK),
    "black panther|t'challa": _hero(_BLACK, _BLACK, _BLACK, "full-mask", skin=_BROWN),
    "wolverine|logan": _hero(_GOLD, _BLUE, _BLUE, "cowl"),
    "daredevil": _hero("#a31621", "#a31621", "#a31621", "eye-mask", hair="short", hair_color="#7a2e1a"),
    "captain america|steve rogers": _hero(_BLUE, _BLUE, _BLUE, "helmet", hair="short", hair_color="#e0bd6a", gloves=_RED, shoe_color=_RED, holds="round-shield"),
    "iron man|tony stark": {"outfit": "armour", "top_color": _RED, "bottom_color": _RED, "accent": _GOLD, "accessory": "closed-helmet", "gloves": _GOLD, "hair": "bald", "beard": None},
    "war machine|james rhodes|rhodey": {"outfit": "armour", "top_color": "#4b5563", "bottom_color": "#4b5563", "accent": _GREY, "accessory": "closed-helmet", "gloves": _GREY, "hair": "bald", "beard": None},
    "giant-man": _hero(_RED, _BLACK, _GREY, "closed-helmet", size="giant"),
    "ant-man|scott lang": _hero(_RED, _BLACK, _GREY, "closed-helmet"),
    "winter soldier|bucky barnes|bucky": _plain("jacket", _BLACK, _BLACK, "long", "#3a2418"),
    "hawkeye|clint barton": _hero(_BLACK, _BLACK, _PURPLE, hair="short", hair_color="#8a6a3f", badge=False),
    "captain marvel|carol danvers": _hero(_BLUE, _BLUE, _RED, hair="long", hair_color="#e6c265", **_SHE),
    "thor": _hero("#33405c", "#33405c", _RED, cape=True, hair="long", hair_color="#e6c265", beard="beard", build="mighty", badge=False, holds="hammer"),
    "loki": _hero(_GREEN, _BLACK, _GOLD, "horned-helmet", cape=True, hair="long", hair_color=_BLACK, badge=False),
    "hulk": {"outfit": "shorts", "top_color": "#5aa64b", "bottom_color": _PURPLE, "shoe_color": "#5aa64b", "skin": "#5aa64b", "hair": "short", "hair_color": _BLACK, "build": "mighty", "accessory": "none", "beard": None, "size": "giant"},
    "thanos": {"outfit": "armour", "top_color": _BLUE, "bottom_color": _BLUE, "accent": _GOLD, "skin": "#8e6bb8", "hair": "bald", "build": "mighty", "accessory": "none", "beard": None, "size": "big"},
    "black widow|natasha romanoff": _hero(_BLACK, hair="wavy", hair_color="#b5361c", **_SHE),
    "doctor strange|dr strange|stephen strange": _hero(_BLUE, _BLACK, _RED, cape=True, hair="short", hair_color=_BLACK, beard="goatee"),
    "scarlet witch|wanda": _hero("#b3122e", _BLACK, "#b3122e", cape=True, hair="long", hair_color="#8a3a22", **_SHE),
    "magneto": _hero("#a31621", "#a31621", _PURPLE, "helmet", cape=True),
    "batman|bruce wayne|the bat": _hero(_GREY, _GREY, _BLACK, "cowl", cape=True),
    "batgirl": _hero(_BLACK, _BLACK, _GOLD, "cowl", cape=True, **_SHE),
    "robin": _hero(_RED, _GREEN, _GOLD, "eye-mask", cape=True, hair="short", hair_color=_BLACK),
    "nightwing": _hero(_BLACK, _BLACK, _BLUE, "eye-mask", hair="short", hair_color=_BLACK),
    "superman|clark kent": _hero(_BLUE, _BLUE, _RED, cape=True, hair="short", hair_color=_BLACK, build="mighty"),
    "supergirl": _hero(_BLUE, _RED, _RED, cape=True, hair="long", hair_color="#e6c265", **_SHE),
    "wonder woman|diana prince": _hero(_RED, _BLUE, _GOLD, "crown", hair="long", hair_color=_BLACK, skin=_TAN, **_SHE),
    "flash": _hero(_RED, _RED, _GOLD, "helmet"),
    "green lantern|hal jordan": _hero(_GREEN, _BLACK, _WHITE, "eye-mask", hair="short", hair_color="#5a3a22"),
    "aquaman": _hero("#e07b1f", _GREEN, _GREEN, hair="long", hair_color="#c9963f", beard="beard", build="mighty"),
    "joker": _plain("suit", _PURPLE, _PURPLE, "messy", "#4caf50", skin="#fafafa"),
    "harley quinn": _plain("crop", _RED, _BLACK, "ponytail", "#f0d9a0", skin="#fafafa", **_SHE),
    "catwoman|selina kyle": _hero(_BLACK, _BLACK, _BLACK, "cat-ears", hair="short", hair_color=_BLACK, **_SHE),
    "bane": _plain("vest", _BLACK, "#4b4433", "bald", _BLACK, build="mighty"),
    "lex luthor": _plain("suit", _BLACK, _BLACK, "bald", _BLACK),
    "alfred|alfred pennyworth": _plain("tuxedo", _BLACK, _BLACK, "short", "#d9d9d9", age="old"),
    "gwen stacy|gwen": _plain("coat", _GREEN, _BLACK, "long", "#f0d27a", **_SHE),
    "mary jane|mj|mary jane watson": _plain("tee", _GREEN, _BLUE, "long", "#c23b22", **_SHE),
    "peter parker|peter": _plain("tee", _BLUE, "#5b4a3a", "short", "#5a3a22", accessory="glasses"),
    "lois lane": _plain("shirt", _WHITE, _BLACK, "wavy", _BLACK, **_SHE),
}  # fmt: skip


def _key(name: str) -> str:
    return re.sub(r"[\s_]+", " ", name.strip().lower().replace("’", "'")).removeprefix("the ")


_BY_NAME = {_key(alias): dress for names, dress in KNOWN.items() for alias in names.split("|")}
_IN_COSTUME = re.compile(r"\b(?:mask|costume|suit|cowl|cape|hero|web\w*|armou?r)\b")
#: The person under a mask, by the name they go by without it.
_UNDER = {"peter parker": "spider-man", "peter": "spider-man"}


_MASKED = re.compile(r"\b(?:mask(?:ed)?|helmet|cowl|faceplate|hood(?:ed)?)\b")


def first_names(told: str) -> dict[str, str]:
    """{"steve": "captain america"}: whom a plain first name means in a reel that tells of them.

    REEL_0097 was asked for Captain America and Iron Man and told of "Steve" and "Tony", and Steve
    came out in plain blue. Without the full name anywhere, a Steve is just a Steve."""

    out: dict[str, set[str]] = {}
    for names in KNOWN:
        first, *also = names.split("|")
        if first in told_of(told):
            for real in also:
                if len(parts := real.split()) == 2 and parts[0] not in ("the", "dr"):
                    out.setdefault(parts[0], set()).add(first)
    return {k: v.pop() for k, v in out.items() if len(v) == 1 and k not in _BY_NAME}


def costume(name: str, look: str = "", *, heroes: bool = False, told: str = "") -> dict[str, Any] | None:
    """What this character is known to wear. None for everybody else, who are dressed from their look.

    ``heroes``: the reel is about such characters, so its Robin isn't somebody's flatmate.
    ``told``: what the reel is about and says, for whoever it calls by a first name alone."""

    k = _key(name).replace("spider man", "spider-man")
    if told and (whose := first_names(told).get(k)):
        known = dict(_BY_NAME[whose])
        if not _MASKED.search(look.lower()):
            # Called by their own name, we see their face: hair and beard are as described.
            known["accessory"] = "none"
            known = {f: v for f, v in known.items() if f != "beard" and (f, v) != ("hair", "bald")}
        return known
    if k in _UNDER and _IN_COSTUME.search(look.lower()):
        k = _UNDER[k]
    if k in _UNSURE and not heroes and k == _key(name):
        return None
    known = _BY_NAME.get(k)
    if not known:
        return None
    covered = {"hair": "bald"} if known["accessory"] in ("full-mask", "web-mask", "monster-mask", "cowl") else {}
    return known | covered


def told_of(text: str) -> list[str]:
    """The known characters a script speaks of, by the first of their names."""

    said = f" {text.lower().replace('’', chr(39))} "
    found = []
    for names in KNOWN:
        # One plain first name isn't enough: a Peter, a Robin or a Joker may be anybody.
        sure = [n for n in names.split("|") if n not in _UNSURE]
        if any(re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", said) for n in sure):
            found.append(names.split("|")[0])
    return found


_UNSURE = {"peter", "gwen", "robin", "flash", "logan", "wanda", "mj", "joker", "bane", "alfred", "venom", "the bat", "the goblin"}  # fmt: skip
