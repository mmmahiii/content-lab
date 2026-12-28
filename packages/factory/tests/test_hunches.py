from datetime import UTC, datetime, timedelta

import pytest

from content_lab_factory import hunches, scrollers, winners
from content_lab_factory.db import dumps, now_iso

NPC = "NPC_001"


@pytest.fixture
def db(factory):
    factory.db.set_setting(winners.SWITCH, True)
    return factory.db


def idea(n):
    return hunches.Hunch(about=f"part {n}", question=f"How much {n}?", hits=f"Hits do more {n}.")


def add(db, count, hit, plain, channel=None):
    """Pairs scored on every question being asked now."""

    start, own = db.scalar("SELECT COUNT(*) FROM sightings"), hunches.asking(db, NPC)
    for n in range(start, start + count):
        for did, score in ((winners.HIT, hit), (winners.ORDINARY, plain)):
            reading = {
                "npc": NPC,
                "pair": f"P{n}",
                "did": did,
                "page_handle": channel or f"@{n}",
                "own": {h["id"]: score for h in own},
            }
            db.execute(
                "INSERT INTO sightings(id, source, status, reading, created_at, updated_at)"
                " VALUES (?, 'feed', 'read', ?, ?, ?)",
                (f"FEED_{n:04}_{did}", dumps(reading), now_iso(), now_iso()),
            )


def test_an_idea_is_used_only_once_it_holds_up_on_new_videos(db):
    add(db, 20, 5, 1)  # seen before it had the idea, so they prove nothing
    hunches.update(db, NPC, [idea(1)])
    (new,) = hunches.report(db, NPC)["asking"]
    assert new["hits"] == "do more 1" and new["of"] == 0 and not hunches.advice(db, NPC)
    add(db, 9, 5, 2)
    (line,) = hunches.advice(db, NPC)
    assert line.startswith("part 1: hits do more 1") and "9 of the 9" in line


def test_one_channel_is_not_proof(db):
    hunches.update(db, NPC, [idea(1)])
    add(db, 20, 5, 1, channel="@same")
    assert not hunches.advice(db, NPC)


def test_what_does_not_hold_up_is_dropped_and_never_asked_again(db):
    hunches.update(db, NPC, [idea(1)])
    add(db, 8, 1, 4)
    left = hunches.update(db, NPC, [idea(1), idea(2)])
    assert [h["about"] for h in left] == ["part 2"] and left[0]["id"] == "own2"
    assert hunches.report(db, NPC)["dropped"] == ["do more 1"]
    later = datetime.now(UTC) + hunches.GIVE_UP + timedelta(days=1)
    assert not hunches.update(db, NPC, [], now=later)  # never enough evidence either way


def test_ideas_that_hold_up_make_room_for_new_ones(db):
    assert len(hunches.update(db, NPC, [idea(n) for n in range(9)])) == hunches.TESTING
    add(db, 9, 5, 1)
    assert len(hunches.update(db, NPC, [idea(n) for n in range(20, 40)])) == hunches.MOST


def test_switched_off_nothing_is_asked_shown_or_used(db):
    hunches.update(db, NPC, [idea(1)])
    add(db, 9, 5, 1)
    db.set_setting(winners.SWITCH, False)
    assert not hunches.asking(db, NPC) and not hunches.advice(db, NPC)
    assert hunches.report(db, NPC) == {"asking": [], "dropped": []}
    assert scrollers.advice(db, None) == []
