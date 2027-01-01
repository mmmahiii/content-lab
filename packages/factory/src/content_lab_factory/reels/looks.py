"""The text reel looks (notes app, text messages, quiz, receipt...): what each one needs from
the writer, how long its lines stay up, and how a batch keeps changing colours.

The looks are drawn by packages/reel-templates/src/text, in the builder's live preview and in
the finished video. Their catalogue is read from the same files, so the two never disagree.
"""

from __future__ import annotations

import json
import re
import zlib
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Any

from content_lab_factory.reels.asked import gist
from content_lab_factory.reels.spec import EXTRA_LENGTH, SUGGESTION_LENGTH, CardDeck, CardScene

ROOT = Path(__file__).resolve().parents[5]
KIT = ROOT / "packages" / "reel-templates" / "src" / "text"
WORDS_A_SECOND = 4.0
LONGEST = 9.0
# These look like a real app, so their page is only ever a believable white or dark one.
APP_LOOKS = {"notes", "texts", "post", "terminal", "diary", "reviews", "switches"}
DAY = {
    "notes": {"paper": "#fffdf6", "ink": "#1b1a17"},
    "texts": {"paper": "#ffffff", "ink": "#101114"},
    "post": {"paper": "#ffffff", "ink": "#0f1115"},
    "diary": {"paper": "#ffffff", "ink": "#15161a"},
    "reviews": {"paper": "#ffffff", "ink": "#15161a"},
    "switches": {"paper": "#ffffff", "ink": "#15161a"},
}
NIGHT = {"paper": "#0c0d10", "ink": "#f4f4f6"}
MOVING = ["glow", "grid", "dots", "waves", "rays"]


@lru_cache(maxsize=1)
def screens() -> dict[str, dict[str, Any]]:
    return {s["id"]: s for s in json.loads((KIT / "screens.json").read_text(encoding="utf-8"))}


@lru_cache(maxsize=1)
def palettes() -> list[dict[str, str]]:
    return json.loads((KIT / "palettes.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def starters() -> list[dict[str, Any]]:
    """The ready designs shown when someone starts a new template."""

    rows = json.loads((KIT / "starters.json").read_text(encoding="utf-8"))
    return [row["deck"] for row in rows]


# Which looks suit a topic, best first. The looks that dress words up as something else (a
# departure board, a computer, a receipt, a settings page) only suit topics from ordinary life:
# on anything else the viewer has to decode them.
PLAIN = ("paper", "marker", "comment", "post", "magazine", "slam")
STORY = ("notes", "texts", "lockscreen", "search", "lyrics", "sticky", "diary")
DRESSED = ("flap", "terminal", "receipt", "switches", "reviews")
SHAPES = (
    (r"\brank(?:s|ed|ing|ings)?\b|\bworst to best\b|\bbest to worst\b|\btier list\b|\btop \d+\b",
     ("ranking",)),
    (r"\bvs\b|\bversus\b|\bwould you rather\b|\bthis or that\b|\bwhich is better\b|\bpick a side\b",
     ("versus",)),
    (r"\bquiz\b|\btrivia\b|\btest your\b|\bguess the\b", ("quiz",)),
    (r"\breview(?:s|ed|ing)?\b", ("reviews",)),
)  # fmt: skip
EVERYDAY = (
    r"\b(?:i|i'm|im|me|my|we|our|you|your|mum|mom|dad|flatmates?|housemates?|roommates?|"
    r"neighbours?|neighbors?|boss|coworkers?|landlords?|partner|mornings?|bedtime|sleep|"
    r"mondays?|sundays?|weekends?|chores?|laundry|commut(?:e|ing)|overthinking|procrastinat\w+|"
    r"adulthood|hangovers?|groceries|gym)\b"
)
EXPLAINS = (
    r"^(?:why|how|what|when|where|who|is|are|can|could|does|do|did)\b|"
    r"\b(?:trick|tricks|mistakes?|tips?|reasons?|myths?|facts?|explained|guide|rules?|history|"
    r"truth about|secrets?)\b"
)


def suiting(topic: str) -> list[tuple[str, ...]]:
    """Groups of looks that suit a topic, the best group first. Free and always the same, so the
    preview on Create shows what will be made."""

    said = gist(topic).casefold().replace("’", "'")
    for pattern, best in SHAPES:
        if re.search(pattern, said):
            return [best, PLAIN]
    if re.search(EXPLAINS, said) and not re.search(r"\b(?:i|i'm|im|my|me|we|our)\b", said):
        return [PLAIN]
    if re.search(EVERYDAY, said):
        return [PLAIN + STORY + DRESSED]
    return [PLAIN + STORY]


def bare(text: str) -> str:
    """The words without the stars that mark an emphasised word."""

    return text.replace("*", "")


def _whole_words(text: str, room: int = EXTRA_LENGTH) -> str:
    """Shortened between words, never in the middle of one."""

    if len(text) <= room:
        return text
    cut = text[: room + 1].rsplit(None, 1)[0]
    return cut if len(cut) <= room else text[:room]


def _ending(typed: str, suggestion: str) -> str:
    """A search suggestion without the words already in the search bar."""

    words, before = suggestion.split(), typed.casefold().split()
    if len(words) > len(before) and [w.casefold() for w in words[: len(before)]] == before:
        return " ".join(words[len(before) :])
    return suggestion


def _folded(words: list[str]) -> list[str]:
    return [w.casefold() for w in words]


def fitted_extras(
    screen: str, line: str, given: list[str], wanted: int
) -> tuple[list[str], list[str], list[str]]:
    """A scene's small words, tidied to what its look can draw. Also returns what makes them
    unusable and what is only worth another go."""

    broken: list[str] = []
    weak: list[str] = []
    words = [bare(e).strip() for e in given]
    words = [w for w in words if w]
    if screen == "search":
        # One that can't be drawn whole is left out: its ending is the point of it.
        words = [w for w in (_ending(line, w) for w in words) if len(w) <= SUGGESTION_LENGTH]
        words = [w for i, w in enumerate(words) if w.casefold() not in _folded(words[:i])]
        if len(words) < wanted:
            weak.append(f"give {wanted} suggestions, all different and only a few words each")
        return words[:wanted], broken, weak
    if any(len(w) > EXTRA_LENGTH for w in words[:wanted]):
        weak.append("an extra is too long: at most 40 characters")
    # Shortened first, so two that only differ at the end can't slip through as the same words.
    words = [_whole_words(w) for w in words]
    if screen in ("quiz", "versus") and len(set(_folded(words[:wanted]))) < len(words[:wanted]):
        broken.append("the extras must all be different")
    if screen == "reviews" and words:
        stars = re.search(r"[1-5]", words[0])
        if stars:
            words[0] = stars.group()
        else:
            broken.append("the first extra must be a number of stars from 1 to 5")
    if screen == "switches" and words:
        state = words[0].casefold().rstrip(".")
        if state in ("on", "off"):
            words[0] = state.capitalize()
        else:
            broken.append("the first extra must be exactly On or Off")
    return words[:wanted], broken, weak


def _money(price: str) -> tuple[str, float] | None:
    found = re.fullmatch(r"(-?)([£$€])(\d+(?:\.\d\d)?)", price.strip())
    return (found[2], float(found[1] + found[3])) if found else None


def add_up(scenes: list[CardScene]) -> None:
    """A receipt's money total is the sum of its money prices. Joke totals are left alone."""

    last = scenes[-1]
    total = _money(last.extras[0]) if last.extras else None
    if last.fixed or not total or not bare(last.text).casefold().startswith("total"):
        return
    prices = [m for s in scenes[:-1] if s.extras and (m := _money(s.extras[0]))]
    if len(prices) > 1 and {sign for sign, _ in prices} == {total[0]}:
        right = sum(amount for _, amount in prices)
        if right >= 0 and abs(right - total[1]) > 0.004:
            last.extras[0] = f"{total[0]}{right:.2f}"


def diary_faults(times: list[str]) -> list[str]:
    """Entries in a day must be real times that run forward (a last one may pass midnight)."""

    minutes = []
    for time in times:
        found = re.fullmatch(r"(\d{1,2})[:.](\d\d)", time)
        if not found or int(found[1]) > 23 or int(found[2]) > 59:
            return [f"Write every time like 7:00 or 14:05, not {time!r}."]
        minutes.append(int(found[1]) * 60 + int(found[2]))
    for before, after in pairwise(minutes):
        if after <= before and not (before >= 18 * 60 and after < 6 * 60):
            return ["The times must run forward through the day."]
    return []


def rethink_seconds(scene: CardScene) -> float:
    """Text messages: how long someone types a first go, deletes it and writes the real one
    (the same sums as rethink() in kit.ts)."""

    draft = bare(scene.extras[0]) if scene.side == "me" and scene.extras else ""
    if not draft:
        return 0.7 + 0.45 + 0.6
    return 0.15 + len(draft) / 24 + 0.4 + 0.12 + len(draft) / 70 + 0.55


def _weight(text: str) -> float:
    """Words to read. Long words and numbers (names, amounts) take half as long again."""

    return sum(
        1.5 if len(w) >= 8 or any(c.isdigit() for c in w) else 1.0
        for w in re.findall(r"\S+", bare(text))
    )


def reading_seconds(scene: CardScene, screen: str, first: bool = False) -> float:
    """How long this scene needs to be read once, comfortably, after its words have settled.
    The first scene is already in place on the opening frame."""

    words = _weight(scene.text)
    settle = 0.0 if first else float(screens()[screen]["settle"])
    need = 0.5 + words / WORDS_A_SECOND
    if screen == "quiz" and scene.extras:
        # Read the question and the answers, guess, then see the right one (at 68%).
        words += sum(_weight(e) for e in scene.extras)
        need = (0.8 + words / WORDS_A_SECOND) / 0.68
    elif scene.extras:
        need += sum(_weight(e) for e in scene.extras) / (WORDS_A_SECOND * 2)
    if screen == "texts" and scene.act == "rethink":
        # The first go is read while it is typed.
        need = 0.5 + words / WORDS_A_SECOND + rethink_seconds(scene)
    elif screen == "texts":
        need += 0.35  # the typing dots
    elif screen in ("notes", "terminal", "search"):
        need += min(0.5, len(bare(scene.text)) / 100)  # typed as you read
    return min(LONGEST, need + settle)


def paced(deck: CardDeck) -> CardDeck:
    """A copy whose scenes stay up at least long enough to read this reel's own words."""

    out = deck.model_copy(deep=True)
    for i, scene in enumerate(out.scenes):
        scene.seconds = round(max(scene.seconds, reading_seconds(scene, deck.screen, i == 0)), 1)
    return out


def _light(colour: str) -> float:
    parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    x, y = _light(a), _light(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


def recoloured(deck: CardDeck, turn: int, batch: str) -> CardDeck:
    """The same design with fresh colours, lettering and backdrop, and apps switching between
    day and night (the builder shows examples with variation() in edit.ts). Turn 0 keeps the
    template's own; the rest walk through the choices from a starting point that differs from
    batch to batch."""

    if not deck.vary or turn <= 0:
        return deck
    start = zlib.crc32(batch.encode())
    if deck.screen in APP_LOOKS:
        page = {"paper": deck.paper, "ink": deck.ink}
        if deck.screen in DAY and turn % 2:
            page = DAY[deck.screen] if _light(deck.paper) < 0.22 else NIGHT
        choices = [
            page | {"accent": p["accent"]}
            for p in palettes()
            if contrast(p["accent"], page["paper"]) >= 3
        ]
    else:
        choices = [p for p in palettes()]
    choices = [c for c in choices if (c["paper"], c["accent"]) != (deck.paper, deck.accent)]
    if not choices:
        return deck
    pick = choices[(start + turn * 5) % len(choices)]
    update = {k: pick[k] for k in ("paper", "ink", "accent")}
    fonts = screens()[deck.screen]["fonts"]
    if fonts:
        update["font"] = _next([deck.font, *fonts], turn)
    if deck.backdrop != "plain":
        update["backdrop"] = _next([deck.backdrop, *MOVING], turn)
    return deck.model_copy(update=update, deep=True)


def _next(choices: list[str], turn: int) -> str:
    distinct = list(dict.fromkeys(choices))
    return distinct[turn % len(distinct)]


def catalogue_for_chat() -> str:
    """One line per look, for the assistant that edits templates."""

    lines = []
    for s in screens().values():
        extras = (
            f" extras = {s['extras']} ({s['extras_min']}-{s['extras_max']} per scene)."
            if s["extras_max"]
            else ""
        )
        title = f" title = {s['title']}." if s["title"] else ""
        lines.append(f"- {s['id']}: {s['hint']}{title}{extras} Voice: {s['voice']}")
    return "\n".join(lines)
