"""Questions an NPC makes up for itself, and whether they turn out to matter.

The fixed questions in winners.py can only find what somebody thought to ask. So after each scroll
the NPC compares hits with their ordinary twins and writes down its own hunches about anything at
all: a pause, a kind of joke, a cut, a sound. Every video watched from then on is scored on them,
by a watcher that isn't told which one was the hit. A hunch only counts pairs seen after it was
written, so it can't prove itself with the videos that suggested it. One that holds up reaches the
people making reels, one that doesn't is dropped, and a new one takes its place.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

from content_lab_factory import winners
from content_lab_factory.db import Database

TESTING = 6  # at once, for each NPC. Every one makes watching a little dearer
MOST = 12  # with the ones that held up
GIVE_UP = timedelta(days=21)
NO_BETTER = 0.70  # after enough channels, a hunch less sure than this is dropped
REMEMBERED = 30  # dropped ones, so they aren't asked again


class Hunch(BaseModel):
    about: str = Field(description="the part of a video it is about, in a word or three")
    question: str = Field(
        description="what to score from 1 to 5 by watching one video, in under 40 words, saying"
        " what 1, 3 and 5 look like. 5 is the most of it"
    )
    hits: str = Field(
        description="your guess, in under 15 words, finishing the sentence 'Hits ...' as a"
        " comparison, such as 'leave a longer silence before the funny line'"
    )


class Answer(BaseModel):
    question: int = Field(description="the question's number")
    score: winners.Score


SYSTEM = """

Also write new questions to test. Videos with the same pair number come from one channel: one \
spread, the ordinary one didn't. Videos without a pair number have no twin here: never compare \
them as if they did. Look for anything the hits do more than their twins, on any part \
of a video, however small: timing, a pause, humour, how people talk, a sound, a cut, a camera \
move, colour, words, how it builds, how it ends, or something nobody has a name for. Each question \
must be about one thing, make sense for any video on the page's subject, and be answered only by \
watching. Never ask about views or fame. Don't repeat a question already asked."""


def _saved(db: Database, npc_id: str) -> dict[str, Any]:
    return {
        "next": 1,
        "asking": [],
        "dropped": [],
        **(db.get_setting(f"feed_hunches:{npc_id}") or {}),
    }


def asking(db: Database, npc_id: str) -> list[dict[str, Any]]:
    """The questions the next videos are scored on. None while comparing is off."""

    return list(_saved(db, npc_id)["asking"]) if winners.is_on(db) else []


def asked(db: Database, npc_id: str) -> list[str]:
    """Every question so far, so that new ones are new."""

    saved = _saved(db, npc_id)
    return [h["question"] for h in saved["asking"]] + [h["question"] for h in saved["dropped"]]


def for_watcher(questions: list[dict[str, Any]]) -> str:
    if not questions:
        return ""
    return "\n\nQuestions to score from 1 to 5, in `own`:\n" + "\n".join(
        f"{n}. {h['question']}" for n, h in enumerate(questions, 1)
    )


def scores(questions: list[dict[str, Any]], answers: list[Answer]) -> dict[str, int]:
    return {
        questions[a.question - 1]["id"]: a.score
        for a in answers
        if 1 <= a.question <= len(questions)
    }


def _tested(db: Database, npc_id: str) -> list[dict[str, Any]]:
    """Each hunch with its evidence: only pairs whose two videos were both scored on it."""

    seen, out = winners.pairs(db, npc_id), []
    for hunch in asking(db, npc_id):
        key = hunch["id"]
        both = [p for p in seen if all(key in (v.get("own") or {}) for v in p)]
        ahead = [winners.lead(p, key) for p in both]
        votes = winners.channel_votes(both, key)
        chance = winners.sureness(*votes)
        out.append(
            {
                **hunch,
                "hit": ahead.count(1),
                "of": ahead.count(1) + ahead.count(-1),
                "channels": sum(votes),
                "sure": round(chance, 3),
                "held_up": chance >= winners.SURE and sum(votes) >= winners.SURE_PAIRS,
            }
        )
    return sorted(out, key=lambda h: (-h["held_up"], -h["sure"]))


def report(db: Database, npc_id: str) -> dict[str, Any]:
    dropped = _saved(db, npc_id)["dropped"] if winners.is_on(db) else []
    return {"asking": _tested(db, npc_id), "dropped": [h["hits"] for h in dropped]}


def advice(db: Database, npc_id: str) -> list[str]:
    """Only what held up on videos it hadn't seen when it had the idea."""

    held = [h for h in _tested(db, npc_id) if h["held_up"]] if npc_id else []
    return [
        f"{h['about']}: hits {h['hits']}, compared with ordinary videos from the same channel"
        f" ({h['hit']} of the {h['of']} pairs that differed; seen on: youtube)"
        for h in held[:4]
    ]


def new_ones(db: Database, npc_id: str, ideas: list[Hunch], most: int) -> list[dict[str, Any]]:
    """Tidied ideas with ids of their own, not asked yet (see full_test.py)."""

    saved, out = _saved(db, npc_id), []
    for idea in ideas:
        if len(out) >= most:
            break
        if hunch := _tidy(idea, f"own{saved['next']}", datetime.now(UTC)):
            out.append(hunch)
            saved["next"] += 1
    db.set_setting(f"feed_hunches:{npc_id}", saved)
    return out


def adopt(db: Database, npc_id: str, ideas: list[dict[str, Any]]) -> None:
    """Go on testing ideas that already have some evidence, the best ones only."""

    saved = _saved(db, npc_id)
    known = {h["id"] for h in saved["asking"]}
    saved["asking"] += [h for h in ideas if h["id"] not in known]
    db.set_setting(f"feed_hunches:{npc_id}", saved)
    update(db, npc_id, [])
    best = _tested(db, npc_id)  # those that held up come first
    held = sum(h["held_up"] for h in best)
    keep = {h["id"] for h in best[: min(MOST, held + TESTING)]}
    saved = _saved(db, npc_id)
    saved["asking"] = [h for h in saved["asking"] if h["id"] in keep]
    db.set_setting(f"feed_hunches:{npc_id}", saved)


def _tidy(idea: Hunch, name: str, now: datetime) -> dict[str, Any] | None:
    about, question, hits = (
        " ".join(x.split())[:most]
        for x, most in ((idea.about, 40), (idea.question, 400), (idea.hits, 160))
    )
    hits = hits.rstrip(".")
    if not (about and question and hits):
        return None
    return {
        "id": name,
        "about": about,
        "question": question,
        "hits": hits[5:] if hits.lower().startswith("hits ") else hits,
        "at": now.isoformat(timespec="seconds"),
    }


def update(
    db: Database, npc_id: str, new: list[Hunch], now: datetime | None = None
) -> list[dict[str, Any]]:
    """Drop what didn't hold up and take new hunches in its place. Returns what is asked next."""

    if not winners.is_on(db):
        return []
    saved, now = _saved(db, npc_id), now or datetime.now(UTC)
    keep, dropped, held = set(), [], set()
    for h in _tested(db, npc_id):
        if h["held_up"]:
            held.add(h["id"])
        enough = h["channels"] >= winners.SURE_PAIRS
        stale = now - datetime.fromisoformat(h["at"]) > GIVE_UP and h["sure"] < winners.HINT
        if not h["held_up"] and (stale or (enough and h["sure"] < NO_BETTER)):
            dropped.append({"question": h["question"], "hits": h["hits"]})
        else:
            keep.add(h["id"])
    now_asking = [h for h in saved["asking"] if h["id"] in keep]
    known = {q.lower() for q in asked(db, npc_id)}
    for idea in new:
        testing = sum(h["id"] not in held for h in now_asking)
        if testing >= TESTING or len(now_asking) >= MOST:
            break
        hunch = _tidy(idea, f"own{saved['next']}", now)
        if hunch is None or hunch["question"].lower() in known:
            continue
        known.add(hunch["question"].lower())
        now_asking.append(hunch)
        saved["next"] += 1
    db.set_setting(
        f"feed_hunches:{npc_id}",
        {
            "next": saved["next"],
            "asking": now_asking,
            "dropped": [*dropped, *saved["dropped"]][:REMEMBERED],
        },
    )
    return now_asking
