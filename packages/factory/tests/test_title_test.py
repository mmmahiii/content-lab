import random
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from test_feed import live  # noqa: F401

from content_lab_factory import feed, scrollers, server, title_test, winners
from content_lab_factory.db import dumps, now_iso
from content_lab_factory.providers.llm import WriterUnavailable

CHANNELS = 25


@pytest.fixture
def ready(factory, live, monkeypatch):  # noqa: F811
    """Every NPC watched 25 channels, each with 30 Shorts whose titles say how watched they are."""

    factory.db.set_setting(winners.SWITCH, True)
    monkeypatch.setattr(type(factory.writer), "enabled", property(lambda self: True))
    for npc in scrollers.npcs(factory.db):
        for n in range(CHANNELS):
            name = f"{npc['id']}-{n}"
            factory.db.execute(
                "INSERT INTO sightings(id, source, link, status, reading, created_at, updated_at)"
                " VALUES (?, 'feed', ?, 'read', ?, ?, ?)",
                (name, f"https://y/{name}", dumps({"npc": npc["id"]}), now_iso(), now_iso()),
            )

    def youtube(path, params, key):
        ids = params["id"].split(",")
        if path == "videos":
            return {"items": [{"id": i, "snippet": {"channelId": f"ch-{i}"}} for i in ids]}
        lists = [{"relatedPlaylists": {"uploads": f"up-{i}"}} for i in ids]
        return {"items": [{"id": i, "contentDetails": x} for i, x in zip(ids, lists, strict=True)]}

    monkeypatch.setattr(feed, "_youtube", youtube)
    factory.listed = []

    def shorts(key, channel):
        factory.listed.append(channel["uploads"])
        old = datetime.now(UTC) - timedelta(days=30)
        return [
            {
                "title": f"{channel['uploads']} {'big' if n < 6 else 'small'} {n}",
                "views": str(900_000 - n * 1000),
                "posted": old - timedelta(days=n * 7 % 30),
            }
            for n in range(30)
        ]

    monkeypatch.setattr(feed, "_shorts_of", shorts)
    return factory


def model(f, monkeypatch, skill=0.0, seed=1, first=False, break_after=None):
    """A Claude that knows the hit that often, but only when it is given the rules."""

    dice, asked = random.Random(seed), []

    def structured(**kw):
        asked.append(kw)
        if break_after is not None and len(asked) > break_after:
            raise WriterUnavailable("Claude is busy")
        if kw["output"] is title_test.Rules:
            return title_test.Rules(rules=[{"rule": "say big", "example": "big soup"}])
        import json

        body, picks = json.loads(kw["prompt"]), []
        for p in body["pairs"]:
            right = 1 if " big " in p["1"] else 2
            knows = "rules" in body and dice.random() < skill
            picks.append(
                {"pair": p["pair"], "hit": 1 if first else right if knows else dice.choice((1, 2))}
            )
        return title_test.Picks(picks=picks)

    monkeypatch.setattr(f.writer, "structured", structured)
    return asked


def start(f):
    title_test.approve(f)
    title_test.run(f)
    return title_test.overview(f)


def test_nothing_runs_or_costs_before_the_button(ready, monkeypatch):
    asked = model(ready, monkeypatch)
    title_test.run(ready)
    assert not asked and not ready.listed
    assert ready.spend.purse_left("TITLETEST_X") == 0
    title_test.approve(ready)
    assert ready.spend.purse_left("TITLETEST_X") == pytest.approx(0.20)


def test_rules_that_work_pass_and_reach_the_topic_choice(ready, monkeypatch):
    asked = model(ready, monkeypatch, skill=0.6)
    result = start(ready)["result"]
    assert result["better"] and result["channels"] == 45 and result["tried"] == 270
    assert result["right"] > result["without"] and result["added_luck"] < 0.05
    # No channel is both learned from and tested on.
    learned = "".join(a["prompt"] for a in asked if a["output"] is title_test.Rules)
    tested = "".join(a["prompt"] for a in asked if a["output"] is title_test.Picks)
    sides = [{c for c in ready.listed if f"{c} big" in text} for text in (learned, tested)]
    assert not sides[0] & sides[1] and len(sides[0]) == 30 and len(sides[1]) == 45
    page = scrollers.npcs(ready.db)[0]["pages"][0]["id"]
    assert scrollers.title_rules(ready.db, page) == ["say big (seen on: youtube)"]
    assert " big " not in dumps(ready.db.get_setting(title_test.STATE))  # no titles are kept
    with pytest.raises(title_test.NotNow):
        title_test.approve(ready)


def test_always_choosing_the_first_is_exactly_luck(ready, monkeypatch):
    model(ready, monkeypatch, first=True)
    result = start(ready)["result"]
    assert result["right"] == result["tried"] / 2 and not result["better"]
    page = scrollers.npcs(ready.db)[0]["pages"][0]["id"]
    assert scrollers.title_rules(ready.db, page) == []


def test_luck_rarely_passes(ready):
    dice, passed = random.Random(4), 0
    for _ in range(100):
        pairs = {
            "N": [{"channel": str(c), "learn": False, "pairs": [["a", "b"]] * 5} for c in range(45)]
        }
        picks = {
            f"{way}{t}": {str(n): dice.random() < 0.5 for n in range(225)}
            for way in ("rules", "plain")
            for t in (0, 1)
        }
        passed += title_test.verdict({"pairs": pairs, "picks": {"N": picks}}, {})["better"]
    assert passed <= 11


def test_a_stop_carries_on_without_paying_twice(ready, monkeypatch):
    whole = len(model(ready, monkeypatch, break_after=20))
    view = start(ready)
    assert not view["finished"] and view["error"] == "Claude is busy" and title_test.due(ready)
    listed = len(ready.listed)
    asked = model(ready, monkeypatch)
    title_test.run(ready)
    assert title_test.overview(ready)["finished"] and len(ready.listed) == listed
    assert whole == 0 and len(asked) == 3 + 60 - 20


def test_the_button_on_the_screen(ready, monkeypatch):
    model(ready, monkeypatch, skill=0.6)
    client = TestClient(server.app)
    assert client.get("/feed").json()["title_test"]["limit_gbp"] == 0.20
    assert client.post("/feed/title-test").status_code == 200
    assert client.get("/feed").json()["title_test"]["result"]["better"]
    assert client.post("/feed/title-test").status_code == 409
