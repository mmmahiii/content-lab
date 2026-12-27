import random

import pytest

from content_lab_factory import winners
from content_lab_factory.db import dumps, now_iso


@pytest.fixture(autouse=True)
def on(request):
    if "factory" in request.fixturenames:
        request.getfixturevalue("factory").db.set_setting(winners.SWITCH, True)


def add(factory, hit, plain, npc="NPC_001"):
    n = factory.db.scalar("SELECT COUNT(*) FROM sightings")
    for did, does in ((winners.HIT, hit), (winners.ORDINARY, plain)):
        reading = {"npc": npc, "pair": f"P{n}", "did": did, "does": does}
        factory.db.execute(
            "INSERT INTO sightings(id, source, status, reading, created_at, updated_at)"
            " VALUES (?, 'feed', 'read', ?, ?, ?)",
            (f"FEED_{n:04}_{did}", dumps(reading), now_iso(), now_iso()),
        )


def test_every_habit_has_words():
    assert set(winners.SAID) == {*winners.Habits.model_fields, winners.SHORT}


def test_it_only_calls_something_sure_with_enough_pairs(factory):
    for _ in range(4):
        add(factory, ["surprise", "one_idea"], ["one_idea"])
    early = winners.report(factory.db, "NPC_001")
    assert [i["id"] for i in early["hints"]] == ["surprise"] and not early["sure"]
    assert not winners.advice(factory.db, "NPC_001")
    for _ in range(5):
        add(factory, ["surprise"], [])
    late = winners.report(factory.db, "NPC_001")
    assert [(i["id"], i["hit"], i["of"]) for i in late["sure"]] == [("surprise", 9, 9)]
    assert "viewers don't expect" in winners.advice(factory.db, "NPC_001")[0]
    assert not winners.advice(factory.db, "NPC_002") and not winners.advice(factory.db, "")


def test_what_both_do_or_only_ordinary_ones_do_is_not_a_winner(factory):
    for _ in range(20):
        add(factory, ["loops"], ["loops", "funny"])
    found = winners.report(factory.db, "NPC_001")
    assert not found["sure"] and not found["hints"]


@pytest.mark.parametrize(("real", "low", "high"), [(True, 0.65, 1.0), (False, 0.3, 0.7)])
def test_its_guesses_beat_luck_only_when_there_is_something_to_learn(real, low, high):
    dice = random.Random(4)
    keys = list(winners.SAID)

    def notes(better):
        does = [k for k in keys if dice.random() < (0.75 if better and k in keys[:4] else 0.4)]
        return {"does": does}

    right, tried = winners._guesses([(notes(real), notes(False)) for _ in range(85)])
    assert tried == 80 and low < right / tried < high


def test_half_a_pair_counts_for_nothing(factory):
    add(factory, ["surprise"], [])
    factory.db.execute("DELETE FROM sightings WHERE id LIKE '%ordinary'")
    assert winners.report(factory.db, "NPC_001")["pairs"] == 0


def test_switched_off_nothing_from_pairs_is_shown_or_used(factory):
    for _ in range(9):
        add(factory, ["surprise"], [])
    assert winners.advice(factory.db, "NPC_001")
    factory.db.set_setting(winners.SWITCH, False)
    assert not winners.advice(factory.db, "NPC_001")
    assert winners.report(factory.db, "NPC_001")["pairs"] == 0


def test_a_higher_score_counts_and_the_same_score_does_not():
    hit = {"does": ["loops"], "scores": {"surprise": 4, "one_idea": 5, "funny": 1}}
    plain = {"does": ["loops"], "scores": {"surprise": 2, "one_idea": 5, "funny": 3}}
    found = winners._tally([(hit, plain)] * 3)
    assert found["surprise"] == (3, 0) and found["funny"] == (0, 3)
    assert found["one_idea"] == found["loops"] == (0, 0)


def test_a_score_outside_the_scale_never_wastes_a_watched_video():
    marks = {k: v.annotation is bool or 9 for k, v in winners.Habits.model_fields.items()}
    kept = winners.habits(winners.Habits(**marks), 15)
    assert set(kept["scores"].values()) == {5} and winners.SHORT in kept["does"]
    assert set(winners.SAID) == {*kept["does"], *kept["scores"]}
