"""Everyday things drawn once and well, ready for any reel (assets/stock.json.gz, scripts/stock).

Nineteen real reels looked at together: what ruined most of them was an ordinary thing (toast, a jar,
cash) invented again for that reel, and invented badly. These are always the same, cost nothing and
leave the reel's money for what only that reel needs.
"""

from __future__ import annotations

import gzip
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

MARK = "data-by='stock'"
_FOLDER = Path(__file__).parent.parent / "assets"

#: Words before a thing that don't change what is drawn. A colour does: a blue car isn't the red one.
_SAID_TOO = {
    "a", "an", "the", "one", "single", "his", "her", "their", "your", "my", "some", "big", "small", "little",
    "large", "huge", "giant", "tiny", "normal", "ordinary", "plain", "simple", "everyday", "usual", "typical",
    "regular", "standard", "average", "new", "old", "nice", "good", "cheap", "expensive", "favourite", "fresh", "clean",
}  # fmt: skip
#: What the words about it may be when they say no more than its name does.
_NO_MORE = _SAID_TOO | {"of", "with", "and", "in", "on", "it", "its", "kind", "cartoon", "drawn", "clear", "simple"}

#: A state that a plain drawing can take on, for when nobody could paint it for this reel.
_STATES = (
    (re.compile(r"\b(?:burnt|burned|charred|blackened|black)\b"), "brightness(0.36) saturate(0.55)"),
    (re.compile(r"\b(?:pale|raw|undercooked|faded|white)\b"), "brightness(1.18) saturate(0.45)"),
    (re.compile(r"\b(?:mouldy|moldy|rotten|gone off)\b"), "hue-rotate(45deg) saturate(0.6) brightness(0.85)"),
    (re.compile(r"\b(?:frozen|frosty|icy)\b"), "hue-rotate(150deg) saturate(0.45) brightness(1.15)"),
)


@lru_cache(maxsize=1)
def _all() -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
    names: dict[str, str] = {}
    things: dict[str, dict[str, Any]] = {}
    for file in ("stock.json.gz", "stock-drawn.json.gz"):
        got = json.loads(gzip.decompress((_FOLDER / file).read_bytes()))
        names |= got["names"]
        things |= got["things"]
    return names, things


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"['’]", "", name.lower())).strip("-")


def called(name: str) -> str | None:
    """The ready drawing that a name means exactly, whatever little words stand before it."""

    names, _ = _all()
    k = re.sub(r"-\d$", "", _key(name))
    while k:
        for form in (k, re.sub(r"s$", "", k), re.sub(r"es$", "", k)):
            if form in names:
                return names[form]
        first, _, rest = k.partition("-")
        if first not in _SAID_TOO:
            return None
        k = rest
    return None


def says_no_more(name: str, looks: str) -> bool:
    """Is it described as nothing but itself: "bin bag: a plain bin bag"?"""

    known = set(_key(name).split("-")) | _NO_MORE
    return all(w in known or w.rstrip("s") in known for w in re.findall(r"[a-z]+", looks.lower()))


def drawing(name: str, looks: str = "") -> dict[str, Any] | None:
    """What an item needs to be drawn, in the state it is described in where that is only a colour."""

    found = called(name)
    if not found:
        return None
    art = _all()[1][found]
    svg = art["svg"]
    if state := next((f for words, f in _STATES if words.search(looks.lower())), ""):
        svg = re.sub(r"^(<svg[^>]*>)(.*)(</svg>)$", rf"\1<g filter='{state}'>\2</g>\3", svg, flags=re.DOTALL)
    return {"markup": svg, "w": art["w"], "h": art["h"]}


def names() -> list[str]:
    return sorted(_all()[0])
