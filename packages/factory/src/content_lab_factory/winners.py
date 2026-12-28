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
from typing import Annotated, Any

import numpy as np
from pydantic import BaseModel, BeforeValidator, Field

from content_lab_factory.db import Database

SWITCH = "feed_compare"
HIT, ORDINARY = "hit", "ordinary"
MEMORY = timedelta(days=30)
SURE, SURE_PAIRS = 0.99, 8  # reaches scripts. With 17 things checked, 0.95 would fool us often
HINT, HINT_PAIRS = 0.90, 4  # only shown on the Learning page
WARM_UP = 5  # pairs seen before its guesses count


def _one_to_five(value: Any) -> Any:
    """A stray 0 or 7 is pulled into range: the video has been paid for by then."""

    return min(5, max(1, value)) if isinstance(value, int) else value


Score = Annotated[int, BeforeValidator(_one_to_five)]


class Habits(BaseModel):
    """About the video itself. The watcher never learns how the video did.

    Plain facts are yes or no. The rest are scores from 1 to 5: nearly every short video "has"
    one idea or changes fast, so a yes or no could hardly ever tell a hit from its twin."""

    starts_in_action: bool = Field(description="something is already happening in the first frame")
    result_first: bool = Field(description="the finished result is shown in the first 3 seconds")
    words_at_start: bool = Field(description="big words are on screen in the first 2 seconds")
    talks_at_once: bool = Field(description="a voice speaks within the first second")
    someone_at_start: bool = Field(description="a face or a character is in the first frame")
    loops: bool = Field(description="the last frame runs into the first")
    clear_at_once: Score = Field(
        description="1 to 5: how sure a stranger is after 2 seconds what the video is about."
        " 1 no idea, 3 a rough guess, 5 could say it exactly"
    )
    open_question: Score = Field(
        description="1 to 5: how much the start makes you want an answer that only comes near the"
        " end. 1 nothing to wait for, 3 mildly curious, 5 you can't leave without it"
    )
    problem_early: Score = Field(
        description="1 to 5: how serious a problem or mistake is in the first 5 seconds. 1 none,"
        " 3 a small one, 5 everything is at stake"
    )
    changes_fast: Score = Field(
        description="1 to 5: how often the picture changes. 1 one long shot, 3 about every 3"
        " seconds, 5 every second or faster"
    )
    one_idea: Score = Field(
        description="1 to 5: how tightly it sticks to one thing. 1 several topics, 3 one topic"
        " with side points, 5 nothing could be cut"
    )
    familiar: Score = Field(
        description="1 to 5: how many people have lived this situation. 1 almost nobody, 3 fans"
        " or hobbyists, 5 nearly everyone"
    )
    surprise: Score = Field(
        description="1 to 5: how unexpected its biggest moment is. 1 you saw it coming, 3 a small"
        " twist, 5 nobody would guess it"
    )
    strong_feeling: Score = Field(
        description="1 to 5: how strongly it makes a viewer feel something. 1 nothing, 3 pleasant"
        " or interesting, 5 it stays with you"
    )
    funny: Score = Field(description="1 to 5: how funny it is. 1 not meant to be, 5 laugh aloud")
    clear_ending: Score = Field(
        description="1 to 5: how well the end pays off the start. 1 it just stops, 3 it finishes,"
        " 5 a result or answer worth the wait"
    )
    works_silent: Score = Field(
        description="1 to 5: how much a viewer gets with the sound off. 1 nothing, 3 the gist,"
        " 5 all of it"
    )


SHORT = "short"  # the only one we measure ourselves
SHORT_SECONDS = 20

# How each one reads after "Hits ...". A score only says that one video did it more than the
# other, so its words must never promise an amount.
SAID = {
    "starts_in_action": "more often start with something already happening",
    "result_first": "more often show the finished result in the first 3 seconds",
    "words_at_start": "more often put big words on screen straight away",
    "talks_at_once": "more often start talking within the first second",
    "someone_at_start": "more often have a face or character in the first frame",
    "loops": "more often loop from the last frame into the first",
    "clear_at_once": "make it clearer from the start what they are about",
    "open_question": "open with a stronger question that is only answered near the end",
    "problem_early": "show a more serious problem in the first 5 seconds",
    "changes_fast": "change the picture more often",
    "one_idea": "stick more tightly to one idea",
    "familiar": "show situations that more people know from their own life",
    "surprise": "have a bigger surprise that viewers don't expect",
    "strong_feeling": "make viewers feel something more strongly",
    "funny": "are funnier",
    "clear_ending": "end with a more satisfying result or answer",
    "works_silent": "make more sense with the sound off",
    SHORT: f"more often last {SHORT_SECONDS} seconds or less",
}

Pair = tuple[dict[str, Any], dict[str, Any]]  # the hit's notes, its ordinary twin's notes


def is_on(db: Database) -> bool:
    return bool(db.get_setting(SWITCH, False))


def habits(seen: Habits, seconds: int) -> dict[str, Any]:
    """The two notes kept with a video: what it does, and how strongly."""

    marks = {k: getattr(seen, k) for k in Habits.model_fields}
    return {
        "does": [k for k, v in marks.items() if v is True]
        + ([SHORT] if seconds <= SHORT_SECONDS else []),
        "scores": {k: v for k, v in marks.items() if not isinstance(v, bool)},
    }


def _marks(reading: dict[str, Any]) -> dict[str, int]:
    """Yes counts as 1 and no as 0. Only ever compared within a pair, whose two videos were
    noted the same way, so pairs from before there were scores still count."""

    return {
        **dict.fromkeys(reading.get("does") or [], 1),
        **(reading.get("scores") or {}),
        **(reading.get("own") or {}),  # the NPC's own questions (hunches.py)
    }


def lead(pair: Pair, key: str) -> int:
    """1 if the hit did this more than its twin, -1 if less, 0 if there was no difference."""

    hit, plain = (_marks(v).get(key, 0) for v in pair)
    return (hit > plain) - (hit < plain)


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
    """For each habit: pairs where the hit did it more, and where the ordinary one did."""

    ahead = {k: [lead(p, k) for p in seen] for k in SAID}
    return {k: (v.count(1), v.count(-1)) for k, v in ahead.items()}


def sureness(hit_only: int, plain_only: int) -> float:
    """The chance that this habit really goes with hits, starting from "no idea" and counting
    only the pairs that differ (a Beta(1, 1) belief, above one half)."""

    n = hit_only + plain_only + 1
    return float(sum(math.comb(n, k) for k in range(hit_only + 1)) / 2**n)


def _channels(seen: list[Pair]) -> list[str]:
    """Whose videos each pair compares. Pairs from one channel say much the same thing, so they
    never count as independent proof."""

    return [str(hit.get("page_handle") or f"pair {n}") for n, (hit, _) in enumerate(seen)]


def channel_votes(seen: list[Pair], key: str) -> tuple[int, int]:
    """One vote a channel: did its hits do this more than its ordinary ones, or less?"""

    leans: dict[str, int] = {}
    for channel, pair in zip(_channels(seen), seen, strict=True):
        leans[channel] = leans.get(channel, 0) + lead(pair, key)
    return sum(v > 0 for v in leans.values()), sum(v < 0 for v in leans.values())


def _guesses(seen: list[Pair]) -> tuple[float, int]:
    """How many hits it would have picked out of the two, each time knowing only the pairs that
    came before, from other channels. Half of them is luck, so this says whether it is really
    getting smarter."""

    right, channels = 0.0, _channels(seen)
    for n in range(WARM_UP, len(seen)):
        earlier = [p for p, c in zip(seen[:n], channels, strict=False) if c != channels[n]]
        pull = {k: math.log((a + 1) / (b + 1)) for k, (a, b) in _tally(earlier).items()}
        lean = sum(weight * lead(seen[n], k) for k, weight in pull.items())
        right += 0.5 if math.isclose(lean, 0, abs_tol=1e-9) else float(lean > 0)
    return right, max(0, len(seen) - WARM_UP)


def report(db: Database, npc_id: str) -> dict[str, Any]:
    seen = pairs(db, npc_id)
    sure, hints = [], []
    for key, (a, b) in _tally(seen).items():
        votes = channel_votes(seen, key)
        chance, differ = sureness(*votes), sum(votes)
        item = {"id": key, "text": SAID[key], "hit": a, "of": a + b, "sure": round(chance, 3)}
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
        f"Hits {i['text']} than ordinary videos from the same channel"
        f" ({i['hit']} of the {i['of']} pairs that differed; seen on: youtube)"
        for i in (report(db, npc_id)["sure"][:3] if npc_id else [])
    ]


SWAPS = 2000


def _hits_picked(seen: list[Pair], dice: np.random.Generator) -> np.ndarray:
    """How many hits it picks when each pair is guessed from the pairs of every other channel.
    First for the truth, then for SWAPS made-up worlds where, for whole channels at random, the
    ordinary videos had been the hits. Those show what luck alone does."""

    names = _channels(seen)
    index = {c: n for n, c in enumerate(dict.fromkeys(names))}
    owner = np.array([index[c] for c in names])
    ahead = np.array([[lead(p, k) for k in SAID] for p in seen])
    picked = np.zeros(SWAPS + 1)
    for world in range(SWAPS + 1):
        swap = dice.choice([-1, 1], len(index)) if world else np.ones(len(index), int)
        real = ahead * swap[owner][:, None]
        more, less = np.zeros((2, len(index), len(SAID)))
        np.add.at(more, owner, real > 0)
        np.add.at(less, owner, real < 0)
        pull = np.log((more.sum(0) - more + 1) / (less.sum(0) - less + 1))
        lean = (pull[owner] * real).sum(1)
        picked[world] = np.where(np.abs(lean) < 1e-9, 0.5, lean > 0).sum()
    return picked


def verdict(db: Database, npc_ids: list[str]) -> dict[str, Any]:
    """Does it guess the hit better than luck, over every NPC together? Every pair is guessed
    without having learned from it or from any other video of its channel."""

    seen = [pairs(db, npc_id) for npc_id in npc_ids]
    dice = np.random.default_rng(1)  # the same pairs always give the same answer
    picked = sum((_hits_picked(p, dice) for p in seen if p), np.zeros(SWAPS + 1))
    tried = sum(map(len, seen))
    luck = float((picked >= picked[0] - 1e-9).mean())  # how often luck does at least this well
    scored = [p for some in seen for p in some if all(v.get("scores") for v in p)]
    apart = [lead(p, k) != 0 for p in scored for k in p[0]["scores"]]
    return {
        "pairs": tried,
        "channels": sum(len(set(_channels(p))) for p in seen),
        "right": float(picked[0]),
        "tried": tried,
        "luck": round(luck, 4),
        "better": tried > 0 and luck < 0.05,
        # Scores that are always the same can't teach anything, however many pairs there are.
        "apart": round(sum(apart) / len(apart), 3) if apart else None,
    }
