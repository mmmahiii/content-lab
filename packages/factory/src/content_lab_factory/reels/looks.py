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
from pathlib import Path
from typing import Any

from content_lab_factory.reels.spec import CardDeck, CardScene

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


def bare(text: str) -> str:
    """The words without the stars that mark an emphasised word."""

    return text.replace("*", "")


def rethink_seconds(scene: CardScene) -> float:
    """Text messages: how long someone types a first go, deletes it and writes the real one
    (the same sums as rethink() in kit.ts)."""

    draft = bare(scene.extras[0]) if scene.side == "me" and scene.extras else ""
    if not draft:
        return 0.7 + 0.45 + 0.6
    return 0.15 + len(draft) / 24 + 0.4 + 0.12 + len(draft) / 70 + 0.55


def reading_seconds(scene: CardScene, screen: str) -> float:
    """How long this scene needs to be read once, comfortably."""

    words = len(re.findall(r"\S+", scene.text))
    need = 0.5 + words / WORDS_A_SECOND
    if screen == "quiz" and scene.extras:
        # Read the question and the answers, guess, then see the right one (at 68%).
        words += sum(len(e.split()) for e in scene.extras)
        need = (0.8 + words / WORDS_A_SECOND) / 0.68
    elif scene.extras:
        need += sum(len(e.split()) for e in scene.extras) / (WORDS_A_SECOND * 3)
    if screen == "texts" and scene.act == "rethink":
        # The first go is read while it is typed.
        need = 0.5 + len(scene.text.split()) / WORDS_A_SECOND + rethink_seconds(scene)
    elif screen == "texts":
        need += 0.35  # the typing dots
    elif screen in ("notes", "terminal", "search"):
        need += min(0.5, len(bare(scene.text)) / 100)  # typed as you read
    return min(LONGEST, need)


def paced(deck: CardDeck) -> CardDeck:
    """A copy whose scenes stay up at least long enough to read this reel's own words."""

    out = deck.model_copy(deep=True)
    for scene in out.scenes:
        scene.seconds = round(max(scene.seconds, reading_seconds(scene, deck.screen)), 1)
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
