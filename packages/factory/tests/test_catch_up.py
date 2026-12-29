import random
from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from test_feed import live, seen, watcher  # noqa: F401

from content_lab_factory import catch_up, feed, scrollers, server, winners
from content_lab_factory.db import dumps, now_iso
from content_lab_factory.spend import SpendBlocked


def some(count, n):
    return [next(count) for _ in range(n)]


@pytest.fixture
def ready(factory, live, monkeypatch):  # noqa: F811
    """Every search finds new hits, and each has an ordinary twin."""

    factory.db.set_setting(winners.SWITCH, True)
    monkeypatch.setattr(type(factory.writer), "enabled", property(lambda self: True))
    monkeypatch.setattr(feed, "pick", lambda f, npc, page, videos, most=8: videos[:most])
    monkeypatch.setattr(feed, "match", lambda f, npc, groups: [(h, o[0]) for h, o in groups])
    monkeypatch.setattr(feed, "interests", lambda f, npc, page, now: [f"s{n}" for n in range(24)])
    monkeypatch.setattr(feed, "refresh_lessons", lambda f, npc: [])
    monkeypatch.setattr(feed, "known_channels", lambda f, key, npc: [])
    count = iter(range(100_000))

    def find(*_):
        return [{"id": f"f{n}", "uploads": f"c{n}", "handle": f"C{n}"} for n in some(count, 12)]

    def hits_of(f, key, channel, now):
        numbers = {"seconds": 30, "title": "", "views": "1", "likes": "1", "comments": "1"}
        videos = [{**channel, **numbers, "id": f"v{n}"} for n in some(count, 5)]
        return [(v, [{**v, "id": v["id"] + "x"}]) for v in videos]

    monkeypatch.setattr(feed, "find", find)
    monkeypatch.setattr(feed, "hits_of", hits_of)
    return factory


def good():
    """Hits really are more surprising, and the watcher notices."""

    w = watcher()
    w.watch.side_effect = lambda i, _: (
        seen(surprise=2 if i.endswith("x") else 4),
        {"input": 300, "output": 200, "thought": 0},
    )
    return w


def pairs(factory):
    return [len(winners.pairs(factory.db, n["id"])) for n in scrollers.npcs(factory.db)]


def test_nothing_runs_or_costs_before_a_button_is_pressed(ready):
    w = good()
    assert catch_up.run(ready, watcher=w) == set()
    w.watch.assert_not_called()
    with pytest.raises(SpendBlocked, match="limit"):
        ready.spend.authorize(
            provider="gemini", model="m", purpose="p", estimate_gbp=0.001, subject="CATCHUP_X"
        )


def test_a_small_batch_then_the_rest_then_one_answer(ready):
    with pytest.raises(catch_up.NotNow):
        catch_up.approve(ready, "rest")  # the small batch comes first
    catch_up.approve(ready, "first")
    catch_up.run(ready, watcher=good())
    assert pairs(ready) == [catch_up.FIRST_PAIRS] * 3
    view = catch_up.overview(ready)
    assert view["next"] == "rest" and view["result"]["apart"] > 0
    assert 0 < view["spent_gbp"] <= 0.06 and ready.spend.learning_today() == 0
    with pytest.raises(catch_up.NotNow):
        catch_up.approve(ready, "first")
    catch_up.approve(ready, "rest")
    assert len(catch_up.run(ready, watcher=good())) == 3
    assert pairs(ready) == [catch_up.PAIRS] * 3
    view = catch_up.overview(ready)
    assert view["next"] is None and view["result"]["better"] and view["spent_gbp"] <= 0.45


def test_it_stops_at_the_approved_price(ready):
    dear = watcher(seen(), tokens_in=12_000, tokens_out=400)  # about the longest there is
    catch_up.approve(ready, "first")
    catch_up.run(ready, watcher=dear)
    view = catch_up.overview(ready)
    assert view["error"] == catch_up.LIMIT and view["next"] == "rest"
    assert view["spent_gbp"] < 0.07  # the last video may cost a little more than expected
    calls = dear.watch.call_count
    catch_up.run(ready, watcher=dear)
    assert dear.watch.call_count == calls


def test_a_pause_is_not_an_ending(ready):
    w = good()
    answer = w.watch.side_effect

    def pause(i, page):
        ready.spend.set_paused(True)
        return answer(i, page)

    w.watch.side_effect = pause
    catch_up.approve(ready, "first")
    catch_up.run(ready, watcher=w)
    view = catch_up.overview(ready)
    assert view["started"] and view["next"] == "first" and "paused" in view["error"]
    ready.spend.set_paused(False)
    catch_up.approve(ready, "first")
    catch_up.run(ready, watcher=good())
    assert not catch_up.overview(ready)["started"] and pairs(ready) == [5, 5, 5]


def test_searches_stay_under_youtubes_daily_limit(ready, monkeypatch):
    asked = []
    monkeypatch.setattr(feed, "find", lambda f, key, topic, *_: asked.append(topic) or [])
    catch_up.approve(ready, "first")
    catch_up.run(ready, watcher=good())
    assert len(asked) == catch_up.SEARCHES_A_DAY < 100 - 3 * (feed.MOST_SEARCHES + 1)
    assert catch_up.overview(ready)["next"] == "rest"


@pytest.mark.parametrize(("real", "better"), [(True, True), (False, False)])
def test_luck_is_not_called_learning(factory, live, real, better):  # noqa: F811
    factory.db.set_setting(winners.SWITCH, True)
    dice, npc = random.Random(3), scrollers.npcs(factory.db)[0]["id"]
    for n in range(40):
        up = real or dice.random() < 0.5
        for did, score in ((winners.HIT, 4 if up else 2), (winners.ORDINARY, 2 if up else 4)):
            reading = {"npc": npc, "pair": f"P{n}", "did": did, "scores": {"surprise": score}}
            factory.db.execute(
                "INSERT INTO sightings(id, source, status, reading, created_at, updated_at)"
                " VALUES (?, 'feed', 'read', ?, ?, ?)",
                (f"FEED_{n:03}{did}", dumps(reading), now_iso(), now_iso()),
            )
    found = winners.verdict(factory.db, [npc])
    assert found["better"] is better and found["tried"] == 40 and found["apart"] == 1


def test_the_button_starts_it_and_says_why_not(ready, monkeypatch):
    ran = []
    monkeypatch.setattr(catch_up, "run", lambda f: ran.append(1) or set())
    api = TestClient(server.app)
    assert api.get("/feed").json()["catch_up"]["next"] == "first"
    assert api.post("/feed/catch-up", json={"stage": "rest"}).status_code == 409
    assert api.post("/feed/catch-up", json={"stage": "first"}).status_code == 200
    assert ran == [1]
    ready.db.set_setting(winners.SWITCH, False)
    assert "comparing" in api.post("/feed/catch-up", json={"stage": "first"}).json()["detail"]


def test_out_of_money_still_turns_what_it_saw_into_lessons(ready, monkeypatch):
    left = []
    monkeypatch.setattr(
        feed, "refresh_lessons", lambda f, npc: left.append(f.spend.catch_up_left())
    )
    dear = watcher(seen(), tokens_in=12_000, tokens_out=400)  # about the longest there is
    for stage in ("first", "rest"):
        catch_up.approve(ready, stage)
        learned = catch_up.run(ready, watcher=dear)
    assert len(learned) == len(left) == 3
    assert min(left) >= 3 * feed.LESSONS_RESERVE_GBP
    view = catch_up.overview(ready)
    assert view["error"] == catch_up.LIMIT and view["next"] is None


def test_a_search_is_counted_before_it_is_made(ready, monkeypatch):
    def crash(f, key, topic, *_):
        used = f.db.get_setting(catch_up.STATE)["searched"]
        assert topic in next(iter(used.values()))
        raise KeyboardInterrupt

    monkeypatch.setattr(feed, "find", crash)
    catch_up.approve(ready, "first")
    with pytest.raises(KeyboardInterrupt):
        catch_up.run(ready, watcher=good())


def test_when_searches_run_out_the_rest_carries_on_the_next_day(ready, monkeypatch):
    plenty = feed.find
    now = datetime(2026, 12, 27, 20, tzinfo=UTC)
    catch_up.approve(ready, "first")
    assert not catch_up.due(ready, now + timedelta(days=1))  # only the second stage may
    catch_up.run(ready, watcher=good(), now=now)
    monkeypatch.setattr(feed, "find", lambda *_: [])
    catch_up.approve(ready, "rest")
    assert catch_up.run(ready, watcher=good(), now=now) == set()
    view = catch_up.overview(ready)
    assert view["next"] == "rest" and view["error"] == catch_up.TOMORROW
    later = now + timedelta(hours=11)  # 7:00 in London is still the same day for YouTube
    assert not catch_up.due(ready, later)
    assert catch_up.due(ready, later + timedelta(hours=2))
    ready.spend.set_paused(True)
    assert not catch_up.due(ready, now + timedelta(days=1))
    ready.spend.set_paused(False)
    monkeypatch.setattr(feed, "find", plenty)
    assert len(catch_up.run(ready, watcher=good(), now=now + timedelta(days=1))) == 3
    assert catch_up.overview(ready)["next"] is None and pairs(ready) == [catch_up.PAIRS] * 3
    assert not catch_up.due(ready, now + timedelta(days=2))


def _refused(*_):
    raise feed.FeedError("No free searches left today.")


@pytest.mark.parametrize("answer", [lambda *_: [], _refused])
def test_it_does_not_search_for_ever(ready, monkeypatch, answer):
    now = datetime(2026, 12, 27, 20, tzinfo=UTC)
    catch_up.approve(ready, "first")
    catch_up.run(ready, watcher=good(), now=now)
    monkeypatch.setattr(feed, "find", answer)
    catch_up.approve(ready, "rest")
    for day in range(catch_up.MOST_DAYS):
        assert catch_up.overview(ready)["next"] == "rest"
        catch_up.run(ready, watcher=good(), now=now + timedelta(days=day))
    assert catch_up.overview(ready)["next"] is None
    assert catch_up.overview(ready)["result"]["pairs"] > 0


def test_no_channel_gives_more_than_a_few_pairs(ready):
    for stage in ("first", "rest"):
        catch_up.approve(ready, stage)
        catch_up.run(ready, watcher=good())
    for npc in scrollers.npcs(ready.db):
        counts = Counter(hit["page_handle"] for hit, _ in winners.pairs(ready.db, npc["id"]))
        assert max(counts.values()) <= catch_up.FROM_ONE_CHANNEL
        assert len(counts) >= catch_up.PAIRS / catch_up.FROM_ONE_CHANNEL


def test_channels_it_knows_need_no_search(ready, monkeypatch):
    channels = [{"uploads": f"k{n}", "handle": f"K{n}", "page": ""} for n in range(8)]
    monkeypatch.setattr(feed, "known_channels", lambda f, key, npc: list(channels))
    monkeypatch.setattr(feed, "find", lambda *_: pytest.fail("searched"))
    catch_up.approve(ready, "first")
    catch_up.run(ready, watcher=good())
    assert pairs(ready) == [catch_up.FIRST_PAIRS] * 3


def test_a_channels_own_habit_is_not_called_learning(factory, live):  # noqa: F811
    """Three channels where the hits happen to lean one way prove nothing about a fourth."""

    factory.db.set_setting(winners.SWITCH, True)
    npc = scrollers.npcs(factory.db)[0]["id"]
    for n in range(30):
        for did, score in ((winners.HIT, 4), (winners.ORDINARY, 2)):
            reading = {"npc": npc, "pair": f"P{n}", "did": did, "scores": {"surprise": score}}
            reading["page_handle"] = f"C{n % 3}"
            factory.db.execute(
                "INSERT INTO sightings(id, source, status, reading, created_at, updated_at)"
                " VALUES (?, 'feed', 'read', ?, ?, ?)",
                (f"FEED_{n:03}{did}", dumps(reading), now_iso(), now_iso()),
            )
    found = winners.verdict(factory.db, [npc])
    assert found["right"] == 30 and found["channels"] == 3 and not found["better"]
    assert not winners.advice(factory.db, npc)
