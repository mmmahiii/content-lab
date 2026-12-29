import random
import re
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_feed import live  # noqa: F401

from content_lab_factory import feed, full_test, hunches, scrollers, server, winners
from content_lab_factory.db import dumps, now_iso
from content_lab_factory.providers import gemini

CHEAP = {"input": 300, "output": 200, "thought": 0}
NOTICE = {"about": "a pause", "what": "nobody speaks", "effect": "you lean in"}


@pytest.fixture
def ready(factory, live, monkeypatch):  # noqa: F811
    """Forty pairs from twenty channels for every NPC, and a Claude that always has ten ideas."""

    factory.db.set_setting(winners.SWITCH, True)
    monkeypatch.setattr(type(factory.writer), "enabled", property(lambda self: True))
    monkeypatch.setattr(feed, "refresh_lessons", lambda f, npc: [])
    for npc in scrollers.npcs(factory.db):
        for n in range(40):
            for did in (winners.HIT, winners.ORDINARY):
                name = f"{npc['id']}-{n}-{did}"
                reading = {
                    "npc": npc["id"],
                    "pair": f"{npc['id']}-{n}",
                    "did": did,
                    "page_handle": f"@{npc['id']}-{n % 20}",
                }
                factory.db.execute(
                    "INSERT INTO sightings(id, source, link, status, reading, created_at, updated_at)"
                    " VALUES (?, 'feed', ?, 'read', ?, ?, ?)",
                    (name, f"https://y/shorts/{name}", dumps(reading), now_iso(), now_iso()),
                )
    prompts = []

    def structured(**kw):
        prompts.append(kw["prompt"])
        start = 100 * len(prompts)
        ideas = [
            {"about": f"part {i}", "question": f"How much {i}?", "hits": f"do more {i}"}
            for i in range(start, start + 10)
        ]
        return full_test.Ideas(ideas=ideas)

    monkeypatch.setattr(factory.writer, "structured", structured)
    factory.prompts = prompts
    return factory


def eyes(strength=0.0, seed=1, break_on=lambda name, text: False):
    """A watcher that scores a hit higher that often, when the two differ."""

    asked = []

    def ask(name, text, output, pool=None):
        # Videos are watched in no fixed order: each has its own dice, so a run can be repeated.
        dice = random.Random(f"{seed} {name}")
        asked.append((name, text))
        if break_on(name, text):
            raise ValueError("can't be watched")
        if output is full_test.Notes:
            return full_test.Notes(notices=[NOTICE]), CHEAP
        numbers = re.findall(r"^(\d+)\. ", text, re.MULTILINE)
        up = name.endswith(winners.HIT) and dice.random() < strength
        own = [{"question": n, "score": dice.choice((2, 3, 4)) + up} for n in numbers]
        return full_test.Scores(own=own), CHEAP

    return SimpleNamespace(ask=ask, asked=asked)


def start(f, watcher):
    full_test.approve(f)
    full_test.run(f, watcher=watcher)
    return full_test.overview(f)


def test_nothing_runs_or_costs_before_the_button(ready):
    w = eyes()
    assert not full_test.run(ready, watcher=w) and not w.asked
    assert ready.spend.purse_left("FULLTEST_X") == 0
    view = full_test.overview(ready)
    assert view["pairs"] == 120 and view["limit_gbp"] == 0.85 and not view["started"]


def test_real_differences_pass_and_the_daily_limit_is_untouched(ready):
    w = eyes(strength=0.9)
    view = start(ready, w)
    assert view["finished"] and view["result"]["better"] and view["result"]["tried"] == 120
    assert len(w.asked) == 480 and 0 < view["spent_gbp"] < 0.85
    assert ready.spend.learning_today() == 0
    # The watcher is never told which one was the hit, or what the idea about hits is.
    assert not any(re.search(r"\bhits?\b|ordinary|do more", text) for _, text in w.asked)
    with pytest.raises(full_test.NotNow):
        full_test.approve(ready)


@pytest.mark.parametrize("same_ideas", [False, True])
def test_luck_rarely_passes(ready, same_ideas):
    start(ready, eyes())
    state = full_test._state(ready)
    passed = 0
    for seed in range(40):
        dice = random.Random(seed)
        for npc_id, pairs in state["pairs"].items():
            halves = [[i["id"] for i in state["ideas"][npc_id][h]] for h in "01"]
            for p in pairs:
                for did in (winners.HIT, winners.ORDINARY):
                    scores = [[dice.choice((2, 3, 4)) for _ in half] for half in halves]
                    if same_ideas:  # both halves came up with the same ones
                        scores[1] = scores[0]
                    full_test._keep(
                        ready,
                        p[did],
                        test_scores={
                            n: x
                            for names, half in zip(halves, scores, strict=True)
                            for n, x in zip(names, half, strict=True)
                        },
                    )
        passed += full_test.verdict(ready, state, {})["better"]
    assert passed <= 6


def test_no_idea_is_tested_on_a_channel_it_came_from(ready):
    start(ready, eyes(strength=0.9))
    state = full_test._state(ready)
    for npc_id, pairs in state["pairs"].items():
        halves = [{p["channel"] for p in pairs if p["half"] == h} for h in (0, 1)]
        assert not halves[0] & halves[1] and min(map(len, halves)) == 10
        # What the daily scroll goes on counting comes only from the half an idea never saw.
        mine = {i["id"] for i in state["ideas"][npc_id]["0"]}
        for p in pairs:
            own = set(full_test._reading(ready, p[winners.HIT])["own"])
            assert bool(own & mine) == (p["half"] == 1)
        asking = hunches.asking(ready.db, npc_id)
        assert 0 < len(asking) <= hunches.MOST
    # Each request for ideas shows one half's pairs only.
    assert len(ready.prompts) == 6 and all(p.count('"pair"') == 20 for p in ready.prompts)


def test_a_restart_carries_on_without_paying_twice(ready):
    count = [0]

    def trouble(name, text):
        count[0] += 1
        return count[0] > 300  # everything fails from here on

    first = eyes(strength=0.9, break_on=trouble)
    view = start(ready, first)
    assert not view["finished"] and "tries again" in view["error"] and full_test.due(ready)
    second = eyes(strength=0.9)
    full_test.run(ready, watcher=second)
    assert full_test.overview(ready)["finished"]
    assert len(second.asked) <= 480 - 300


def test_it_stops_trying_by_itself_after_a_while(ready):
    full_test.approve(ready)
    for _ in range(full_test.TRIES + 3):
        full_test.run(ready, watcher=eyes(break_on=lambda *_: True))
    view = full_test.overview(ready)
    assert not full_test.due(ready) and not view["finished"]
    assert view["spent_gbp"] < 0.2  # an outage can't eat the money for the test
    full_test.approve(ready)
    assert full_test.due(ready)


def test_a_deleted_video_only_loses_its_own_pair(ready):
    view = start(ready, eyes(strength=0.9, break_on=lambda name, _: name.endswith("-7-hit")))
    assert view["finished"] and view["result"]["tried"] == 117


def test_a_busy_gemini_is_not_a_bad_video(ready):
    def busy(*_, **__):
        raise gemini.SlotsBusy("no slot")

    view = start(ready, SimpleNamespace(ask=busy))
    assert not view["finished"] and not full_test._state(ready).get("gone")
    assert view["spent_gbp"] == 0


def test_the_price_limit_ends_it_with_what_it_has(ready, monkeypatch):
    monkeypatch.setattr(type(ready.spend), "FULL_TEST_GBP", 0.12)
    view = start(ready, eyes(strength=0.9))
    assert view["finished"] and view["error"] == full_test.LIMIT and view["spent_gbp"] <= 0.12


def test_the_button(ready, monkeypatch):
    ran = []
    monkeypatch.setattr(full_test, "run", lambda f: ran.append(1) or set())
    client = TestClient(server.app)
    answer = client.post("/feed/full-test").json()
    assert answer["full_test"]["started"] and ran == [1]
    ready.db.set_setting(winners.SWITCH, False)
    refused = client.post("/feed/full-test")
    assert refused.status_code == 409 and "comparing" in refused.text
