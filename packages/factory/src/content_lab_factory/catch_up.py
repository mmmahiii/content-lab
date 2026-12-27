"""A one-off run that compares many hits with ordinary videos at once.

Three pairs a day would take weeks to show whether comparing teaches anything. This collects up to
PAIRS for every NPC in two stages the owner starts with a button. The first is a small batch, to
check that the matching and the scores make sense. The second does the rest and then says, once,
whether the app guesses a hit better than luck. Searches are what YouTube gives
least of, so it takes several pairs from every good channel, starting with the ones it knows. If
the searches still run out, the second stage carries on by itself the next day. The money is separate from the daily
learning limit, approved by those buttons and never renewed (see SpendGuard.CATCH_UP_GBP).
"""

from __future__ import annotations

import random
from collections import Counter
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
FROM_ONE_CHANNEL = 3  # more would only show what that channel does
CHANNELS = 10  # looked through for one batch, about 2 of YouTube's 10,000 free units each
SEARCHES = 4  # for one batch
SEARCHES_A_DAY = 72  # for all NPCs: YouTube gives 100, and the daily scroll needs some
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
            state.update(
                day=_today(now),
                searched={},
                known={},
                waiting={},
                days=int(state.get("days") or 0) + 1,
            )
        state["error"] = None
        everyone = [{**n, "purse": "CATCHUP"} for n in scrollers.npcs(f.db)]
        goals, turn, finished, short = state["goals"], 0, True, False
        last_day = state["stage"] == REST and int(state.get("days") or 0) >= MOST_DAYS
        waiting = [n for n in everyone if _have(f, n) < goals.get(n["id"], 0)]
        try:
            try:
                while waiting:
                    for npc in list(waiting):
                        if not winners.is_on(f.db):
                            raise NotNow("Comparing was turned off.")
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
            except feed.FeedError as exc:  # such as no free searches left: tomorrow may be better
                if not last_day:
                    raise
                state["error"] = str(exc)[:300]
            if short and state["stage"] == REST and not last_day:
                state["error"], finished = TOMORROW, False
            elif state["stage"] == REST:
                for npc in everyone:
                    learned.add(npc["id"])
                    feed.refresh_lessons(f, npc)
        except SpendBlocked as exc:
            state["error"] = LIMIT if exc.reason == "learning" else str(exc)[:300]
            # Out of its own money is an ending. A pause or the monthly limit is not.
            finished = exc.reason == "learning"
        except (feed.FeedError, WriterUnavailable, NotNow) as exc:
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


def _search(
    f: Factory,
    npc: dict[str, Any],
    state: dict[str, Any],
    turn: int,
    now: datetime,
    rng: random.Random,
) -> list[dict[str, Any]] | None:
    """New channels that make this page's kind of video. None when there is nothing to search."""

    searched = state["searched"]
    used = searched.setdefault(npc["id"], [])
    left = SEARCHES_A_DAY - sum(map(len, searched.values()))
    first = turn % len(npc["pages"])
    for page in npc["pages"][first:] + npc["pages"][:first]:
        words = feed.interests(f, npc, page, now)
        # Once every search was made, the same words by views bring up other channels.
        ways = [(x, x, "relevance") for x in words]
        ways += [(f"{x} (most watched)", x, "viewCount") for x in words]
        own = [w for w in ways if w[0] not in used][: max(0, min(SEARCHES, left))]
        if own:
            break
    else:
        return None
    key, region = f.config.env["YOUTUBE_API_KEY"], rng.choice(feed.REGIONS)
    found: dict[str, dict[str, Any]] = {}
    for name, words, order in own:
        used.append(name)
        f.db.set_setting(STATE, state)  # first, so a restart can't forget a search it made
        for v in feed.find(f, key, words, region, now, feed.OWN_REACH, order):
            if v.get("uploads"):
                found.setdefault(v["uploads"], v)
    videos = [v for v in found.values() if v["uploads"] not in state["known"][npc["id"]]]
    chosen = feed.pick(f, npc, page, videos[: feed.CHOOSE_FROM], 2 * CHANNELS)
    return [{"uploads": v["uploads"], "handle": v["handle"], "page": page["id"]} for v in chosen]


def _pairs_from(
    f: Factory,
    npc: dict[str, Any],
    page: dict[str, Any],
    channels: list[dict[str, Any]],
    want: int,
    now: datetime,
) -> list[dict[str, Any]]:
    """Hits followed by their ordinary twins, a few from each channel, taking turns."""

    key = f.config.env["YOUTUBE_API_KEY"]
    have = Counter(hit.get("page_handle") for hit, _ in winners.pairs(f.db, npc["id"]))
    groups = []
    for channel in channels:
        room = FROM_ONE_CHANNEL - have[channel["handle"]]
        if room > 0:
            try:
                groups += feed.hits_of(f, key, {**channel, "outside": False}, now)[: room + 1]
            except feed.FeedError:
                continue  # a channel that hides its videos
    ours = {
        v["id"] for v in feed.pick(f, npc, page, [hit for hit, _ in groups], max(1, len(groups)))
    }
    out: list[list[dict[str, Any]]] = []
    taken: set[str] = set()
    turns: Counter[str] = Counter()
    for hit, twin in feed.match(f, npc, [g for g in groups if g[0]["id"] in ours]):
        n, handle = turns[hit["handle"]], hit["handle"]
        if twin["id"] in taken or n >= FROM_ONE_CHANNEL - have[handle]:
            continue
        taken.add(twin["id"])
        turns[handle] += 1
        pair = feed.sighting_id(hit["id"])
        while len(out) <= n:
            out.append([])
        out[n] += [
            {**hit, "pair": pair, "did": winners.HIT},
            {**twin, "pair": pair, "did": winners.ORDINARY},
        ]
    # Everyone's first pair, then everyone's second: whatever is cut off, many channels remain.
    return [v for turn in out for v in turn][: 2 * want]


def _batch(
    f: Factory,
    npc: dict[str, Any],
    state: dict[str, Any],
    turn: int,
    now: datetime,
    watcher: feed.Watcher,
    rng: random.Random,
) -> bool:
    """Look for some pairs and watch them. False when this NPC has nothing left to look through."""

    _keep_for_lessons(f, state)
    known = state.setdefault("known", {})
    waiting = state.setdefault("waiting", {})
    if npc["id"] not in known:
        known[npc["id"]] = []
        waiting[npc["id"]] = feed.known_channels(f, f.config.env["YOUTUBE_API_KEY"], npc)
    if not waiting[npc["id"]]:
        found = _search(f, npc, state, turn, now, rng)
        if found is None:
            return False
        waiting[npc["id"]] = found
    todo = waiting[npc["id"]]
    if not todo:
        return True  # nothing new this time; other searches may do better
    page_id = todo[0]["page"]
    page = next((p for p in npc["pages"] if p["id"] == page_id), npc["pages"][0])
    now_ones = [c for c in todo if c["page"] == page_id][:CHANNELS]
    waiting[npc["id"]] = [c for c in todo if c not in now_ones]
    known[npc["id"]] += [c["uploads"] for c in now_ones]
    want = state["goals"][npc["id"]] - _have(f, npc)
    queue = _pairs_from(f, npc, page, now_ones, want, now)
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
