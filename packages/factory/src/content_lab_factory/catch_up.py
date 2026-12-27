"""A one-off run that compares many hits with ordinary videos at once.

Three pairs a day would take weeks to show whether comparing teaches anything. This collects up to
PAIRS for every NPC in two stages the owner starts with a button. The first is a small batch, to
check that the matching and the scores make sense. The second does the rest and then says, once,
whether the app guesses a hit better than luck. YouTube's free searches run out long before that,
so the second stage carries on by itself on the next days. The money is separate from the daily
learning limit, approved by those buttons and never renewed (see SpendGuard.CATCH_UP_GBP).
"""

from __future__ import annotations

import random
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from content_lab_factory import feed, scrollers, winners
from content_lab_factory.factory import Factory
from content_lab_factory.providers import gemini
from content_lab_factory.providers.llm import WriterUnavailable
from content_lab_factory.spend import SpendBlocked

STATE, APPROVED = "catch_up", "catch_up_approved"
FIRST, REST = "first", "rest"
FIRST_PAIRS = 5  # new ones for each NPC
PAIRS = 40  # for each NPC, those it already had included
BATCH = 8
SEARCHES = 4  # for one batch
SEARCHES_A_DAY = 24  # for each NPC: YouTube gives 100 in all, and the daily scroll needs some
MOST_DAYS = 5  # then it answers with the pairs it has
TOMORROW = "YouTube's free searches for today are used. It carries on by itself tomorrow."
YOUTUBE_DAY = ZoneInfo("America/Los_Angeles")  # where the free searches start again at midnight
DEAREST_VIDEO_GBP = 0.004
LIMIT = "It reached the price limit you approved."


class NotNow(Exception):
    """Why it can't start, for the owner."""


def _state(f: Factory) -> dict[str, Any]:
    return dict(f.db.get_setting(STATE) or {})


def _have(f: Factory, npc: dict[str, Any]) -> int:
    return len(winners.pairs(f.db, npc["id"]))


def _today(now: datetime) -> str:
    return f"{now.astimezone(YOUTUBE_DAY):%F}"


def due(f: Factory, now: datetime | None = None) -> bool:
    """True when the approved second stage has a new day's searches to carry on with."""

    state = _state(f)
    return (
        state.get("stage") == REST
        and state.get("finished") != REST
        and state.get("day") != _today(now or datetime.now(UTC))
        and winners.is_on(f.db)
        and not f.spend.paused
        and feed.ready(f)
        and f.writer.enabled
    )


def approve(f: Factory, stage: str) -> None:
    """The owner pressed the button for this stage, which shows its price limit."""

    state = _state(f)
    done = state.get("finished")
    if feed.busy():
        raise NotNow("An NPC is scrolling. Try again in a few minutes.")
    if not (feed.ready(f) and f.writer.enabled):
        raise NotNow("It needs the YouTube, Gemini and Claude keys first.")
    if f.spend.paused:
        raise NotNow("Everything is paused.")
    if not winners.is_on(f.db):
        raise NotNow("Turn on comparing first.")
    if done == REST or (stage == FIRST and done) or (stage == REST and not done):
        raise NotNow("That part can't be started now.")
    if state.get("stage") != stage:
        goals = {
            n["id"]: PAIRS if stage == REST else min(PAIRS, _have(f, n) + FIRST_PAIRS)
            for n in scrollers.npcs(f.db)
        }
        state.update(stage=stage, goals=goals)
    f.db.set_setting(STATE, {**state, "error": None})
    f.db.set_setting(APPROVED, stage)


def run(
    f: Factory,
    *,
    now: datetime | None = None,
    watcher: feed.Watcher | None = None,
    rng: random.Random | None = None,
) -> set[str]:
    """Do the approved stage, or carry on with it. Returns the NPCs that have new lessons."""

    now, rng = now or datetime.now(UTC), rng or random.Random()
    state, learned = _state(f), set()
    if not state.get("stage") or state.get("finished") == state["stage"]:
        return learned
    if not feed._BUSY.acquire(blocking=False):
        return learned
    try:
        watcher = watcher or feed.watcher_for(f)
        if state.get("day") != _today(now):  # new videos appear, so every search is fresh again
            state.update(day=_today(now), searched={}, days=int(state.get("days") or 0) + 1)
        state["error"] = None
        everyone = [{**n, "purse": "CATCHUP"} for n in scrollers.npcs(f.db)]
        goals, turn, finished, short = state["goals"], 0, True, False
        waiting = [n for n in everyone if _have(f, n) < goals.get(n["id"], 0)]
        try:
            try:
                while waiting:
                    for npc in list(waiting):
                        if not winners.is_on(f.db):
                            raise feed.FeedError("Comparing was turned off.")
                        found_any = _batch(f, npc, state, turn, now, watcher, rng)
                        short |= not found_any
                        if not found_any or _have(f, npc) >= goals[npc["id"]]:
                            waiting.remove(npc)
                        f.db.set_setting(STATE, state)
                    turn += 1
            except SpendBlocked as exc:
                if exc.reason != "learning":
                    raise
                state["error"], short = LIMIT, False  # what it collected still becomes lessons
            if short and state["stage"] == REST and int(state.get("days") or 0) < MOST_DAYS:
                state["error"], finished = TOMORROW, False
            elif state["stage"] == REST:
                for npc in everyone:
                    learned.add(npc["id"])
                    feed.refresh_lessons(f, npc)
        except SpendBlocked as exc:
            state["error"] = LIMIT if exc.reason == "learning" else str(exc)[:300]
            # Out of its own money is an ending. A pause or the monthly limit is not.
            finished = exc.reason == "learning"
        except (feed.FeedError, WriterUnavailable) as exc:
            state["error"], finished = str(exc)[:300], False
        except Exception:  # noqa: BLE001 - say something safe; details could contain a key
            state["error"], finished = "It stopped early. You can carry on from here.", False
        if finished:
            state["finished"] = state["stage"]
            state["result"] = winners.verdict(f.db, [n["id"] for n in everyone])
        f.db.set_setting(STATE, state)
        return learned
    finally:
        feed._NOW.clear()
        feed._BUSY.release()


def _keep_for_lessons(f: Factory, state: dict[str, Any]) -> None:
    """Stop collecting while every NPC's lessons can still be paid for."""

    if state["stage"] == REST:
        keep = feed.LESSONS_RESERVE_GBP * len(state["goals"]) + DEAREST_VIDEO_GBP
        if f.spend.catch_up_left() < keep:
            raise SpendBlocked(LIMIT, reason="learning")


def _batch(
    f: Factory,
    npc: dict[str, Any],
    state: dict[str, Any],
    turn: int,
    now: datetime,
    watcher: feed.Watcher,
    rng: random.Random,
) -> bool:
    """Look for some pairs and watch them. False when this NPC has nothing left to search."""

    _keep_for_lessons(f, state)
    used = state["searched"].setdefault(npc["id"], [])
    pages = npc["pages"][turn % len(npc["pages"]) :] + npc["pages"][: turn % len(npc["pages"])]
    for page in pages:
        fresh = [x for x in feed.interests(f, npc, page, now) if x not in used]
        own = fresh[: min(SEARCHES, SEARCHES_A_DAY - len(used))]
        if own:
            break
    else:
        return False
    key, region = f.config.env["YOUTUBE_API_KEY"], rng.choice(feed.REGIONS)
    found: dict[str, dict[str, Any]] = {}
    for x in own:
        used.append(x)
        f.db.set_setting(STATE, state)  # first, so a restart can't forget a search it made
        for v in feed.find(f, key, x, region, now, feed.OWN_REACH, "relevance"):
            found.setdefault(v["id"], v)
    want = min(BATCH, state["goals"][npc["id"]] - _have(f, npc))
    chosen = feed.pick(f, npc, page, list(found.values())[: feed.CHOOSE_FROM], 3 * BATCH)
    mine = [{**v, "outside": False} for v in chosen]
    queue = feed.in_pairs(f, npc, key, mine, now, want)
    feed._NOW.update(npc_id=npc["id"], done=0, total=len(queue))
    failures = 0
    for video in queue:
        if video["did"] == winners.ORDINARY and not feed._worth_comparing(f, video):
            continue
        _keep_for_lessons(f, state)
        try:
            feed._watch(f, watcher, npc, page, video)
        except feed.FeedError:  # the dearest this video could cost no longer fits
            raise SpendBlocked(LIMIT, reason="learning") from None
        except SpendBlocked:
            raise
        except Exception as exc:  # noqa: BLE001 - one unwatchable video never stops the run
            failures += 1
            if not isinstance(exc, gemini.SlotsBusy):
                feed._skip(f, npc["id"], video)
            if failures >= 3:
                raise feed.FeedError("Gemini isn't answering well. Carry on later.") from None
        feed._NOW["done"] = feed._NOW.get("done", 0) + 1
    return True


def overview(f: Factory) -> dict[str, Any]:
    state = _state(f)
    done = state.get("finished")
    return {
        "next": None if done == REST else REST if done == FIRST else FIRST,
        "started": bool(state.get("stage")) and state.get("stage") != done,
        "waiting": state.get("error") == TOMORROW and state.get("day") == _today(datetime.now(UTC)),
        "error": state.get("error"),
        "spent_gbp": round(f.spend.catch_up_spent(), 5),
        "limits_gbp": f.spend.CATCH_UP_GBP,
        "first_pairs": FIRST_PAIRS,
        "pairs": PAIRS,
        "result": state.get("result") if done else None,
    }
