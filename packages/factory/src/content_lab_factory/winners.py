"""What makes one short video beat the others from the same channel.

Watching only hits can't teach this: ordinary videos open with big words too. So the scroller
(feed.py) watches in pairs, a channel's hit and one of its ordinary videos, without telling the
watcher which is which. Same people, same followers, same subject: what differs is the video.
This module counts, over all pairs, which things the hits do and their ordinary twins don't, how
sure that is, and how often it would have guessed the hit before being told. Every new pair
sharpens it.

It is OFF until the owner turns it on, because YouTube's rules leave it unclear. They accept
sorting videos by views and forbid making new "derived data" from its numbers without an audit.
We only sort: no score or ratio is made, which twin was the hit is forgotten after 30 days with
the rest of YouTube's data (see feed.forget_old), and the counts are never stored. Still, "this
one was the hit" could be read as derived data.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

from content_lab_factory.db import Database

SWITCH = "feed_compare"
HIT, ORDINARY = "hit", "ordinary"
MEMORY = timedelta(days=30)
SURE, SURE_PAIRS = 0.99, 8  # reaches scripts. With 17 things checked, 0.95 would fool us often
HINT, HINT_PAIRS = 0.90, 4  # only shown on the Learning page
WARM_UP = 5  # pairs seen before its guesses count


class Habits(BaseModel):
    """Yes or no, about the video itself. The watcher never learns how the video did."""

    clear_at_once: bool = Field(
        description="after 2 seconds a stranger could say what the video is about"
    )
    starts_in_action: bool = Field(description="something is already happening in the first frame")
    result_first: bool = Field(description="the finished result is shown in the first 3 seconds")
    open_question: bool = Field(
        description="the start makes you want an answer that only comes near the end"
    )
    problem_early: bool = Field(description="a problem or mistake appears in the first 5 seconds")
    words_at_start: bool = Field(description="big words are on screen in the first 2 seconds")
    talks_at_once: bool = Field(description="a voice speaks within the first second")
    someone_at_start: bool = Field(description="a face or a character is in the first frame")
    changes_fast: bool = Field(description="the picture changes at least every 2 seconds")
    one_idea: bool = Field(description="the whole video is about one single thing")
    familiar: bool = Field(description="it shows a situation most people know from their own life")
    surprise: bool = Field(description="something happens that viewers would not have expected")
    strong_feeling: bool = Field(description="it plainly aims for one strong feeling")
    funny: bool = Field(description="it is meant to make people laugh")
    clear_ending: bool = Field(description="the end gives a clear result or answer")
    loops: bool = Field(description="the last frame runs into the first")
    works_silent: bool = Field(description="it makes full sense with the sound off")


SHORT = "short"  # the only one we measure ourselves
SHORT_SECONDS = 20

# How each one reads after "The hits more often ...".
SAID = {
    "clear_at_once": "make plain what they are about within 2 seconds",
    "starts_in_action": "start with something already happening",
    "result_first": "show the finished result in the first 3 seconds",
    "open_question": "open with a question that is only answered near the end",
    "problem_early": "show a problem in the first 5 seconds",
    "words_at_start": "put big words on screen straight away",
    "talks_at_once": "start talking within the first second",
    "someone_at_start": "have a face or character in the first frame",
    "changes_fast": "change the picture at least every 2 seconds",
    "one_idea": "stick to one single idea",
    "familiar": "show a situation most people know from their own life",
    "surprise": "contain something viewers don't expect",
    "strong_feeling": "aim for one strong feeling",
    "funny": "try to be funny",
    "clear_ending": "end with a clear result or answer",
    "loops": "loop from the last frame into the first",
    "works_silent": "make sense with the sound off",
    SHORT: f"last {SHORT_SECONDS} seconds or less",
}

Pair = tuple[dict[str, Any], dict[str, Any]]  # the hit's notes, its ordinary twin's notes


def is_on(db: Database) -> bool:
    return bool(db.get_setting(SWITCH, False))


def habits(seen: Habits, seconds: int) -> list[str]:
    return [k for k in Habits.model_fields if getattr(seen, k)] + (
        [SHORT] if seconds <= SHORT_SECONDS else []
    )


def pairs(db: Database, npc_id: str, now: datetime | None = None) -> list[Pair]:
    """Every complete pair this NPC watched in the last 30 days, oldest first. None while off,
    so nothing learned from pairs is shown or used."""

    if not is_on(db):
        return []
    cut = ((now or datetime.now(UTC)) - MEMORY).isoformat(timespec="seconds")
    found: dict[str, dict[str, Any]] = {}
    for row in db.all(
        "SELECT reading FROM sightings WHERE source='feed' AND created_at > ?"
        " AND json_extract(reading, '$.npc') = ? AND json_extract(reading, '$.pair') != ''"
        " ORDER BY created_at, id",
        (cut, npc_id),
    ):
        reading = row["reading"]
        found.setdefault(reading["pair"], {})[reading.get("did")] = reading
    return [(p[HIT], p[ORDINARY]) for p in found.values() if HIT in p and ORDINARY in p]


def _tally(seen: list[Pair]) -> dict[str, tuple[int, int]]:
    """For each habit: pairs where only the hit had it, and where only the ordinary one did."""

    does = [(set(hit.get("does") or []), set(plain.get("does") or [])) for hit, plain in seen]
    return {
        k: (
            sum(k in h and k not in o for h, o in does),
            sum(k in o and k not in h for h, o in does),
        )
        for k in SAID
    }


def _sureness(hit_only: int, plain_only: int) -> float:
    """The chance that this habit really goes with hits, starting from "no idea" and counting
    only the pairs that differ (a Beta(1, 1) belief, above one half)."""

    n = hit_only + plain_only + 1
    return float(sum(math.comb(n, k) for k in range(hit_only + 1)) / 2**n)


def _guesses(seen: list[Pair]) -> tuple[float, int]:
    """How many hits it would have picked out of the two, each time knowing only the pairs that
    came before. Half of them is luck, so this says whether it is really getting smarter."""

    right = 0.0
    for n in range(WARM_UP, len(seen)):
        pull = {k: math.log((a + 1) / (b + 1)) for k, (a, b) in _tally(seen[:n]).items()}
        hit, plain = (sum(pull.get(k, 0.0) for k in v.get("does") or []) for v in seen[n])
        right += 0.5 if math.isclose(hit, plain, abs_tol=1e-9) else float(hit > plain)
    return right, max(0, len(seen) - WARM_UP)


def report(db: Database, npc_id: str) -> dict[str, Any]:
    seen = pairs(db, npc_id)
    sure, hints = [], []
    for key, (a, b) in _tally(seen).items():
        chance, differ = _sureness(a, b), a + b
        item = {"id": key, "text": SAID[key], "hit": a, "of": differ, "sure": round(chance, 3)}
        if chance >= SURE and differ >= SURE_PAIRS:
            sure.append(item)
        elif chance >= HINT and differ >= HINT_PAIRS:
            hints.append(item)
    right, tried = _guesses(seen)
    return {
        "pairs": len(seen),
        "sure": sorted(sure, key=lambda i: -i["sure"]),
        "hints": sorted(hints, key=lambda i: -i["sure"])[:4],
        "guessed": right,
        "guesses": tried,
    }


def advice(db: Database, npc_id: str) -> list[str]:
    """Only what is well supported reaches the script writer."""

    return [
        f"Hits more often {i['text']} than ordinary videos from the same channel"
        f" ({i['hit']} of the {i['of']} pairs that differed; seen on: youtube)"
        for i in (report(db, npc_id)["sure"][:3] if npc_id else [])
    ]
