import json
import random
import re
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_feed import live  # noqa: F401

from content_lab_factory import feed, scrollers, server, standouts, winners
from content_lab_factory.db import dumps, now_iso
from content_lab_factory.providers.llm import WriterUnavailable
from content_lab_factory.spend import SpendBlocked
from content_lab_factory.studio.npcs import NpcStore
from content_lab_factory.studio.topics import page_facts

NOW = datetime.now(UTC)
CHANNELS = 20


def short(n, views, title=None, days=None):
    posted = NOW - timedelta(days=300 - n if days is None else days)
    return {"id": f"v{n}", "title": title or f"t{n}", "views": views, "posted": posted}


def test_only_what_beats_the_videos_around_it_stands_out():
    # A channel that grew: later videos all get more views, which is not standing out.
    grew = [short(n, 10_000 if n < 60 else 100_000) for n in range(120)]
    assert standouts.pick_out(grew, NOW) == []
    grew[30] = short(30, 60_000)
    grew[90] = short(90, 400_000)  # only 4 times its neighbours
    found = standouts.pick_out(grew, NOW)
    assert [v["id"] for v in found] == ["v30"] and len(found[0]["plain"]) == 3
    assert {int(t[1:]) for t in found[0]["plain"]} <= set(range(27, 34)) - {30}
    # Too few views, too new, or nothing to compare with.
    assert standouts.pick_out([short(n, 9_000 if n == 30 else 10) for n in range(60)], NOW) == []
    new = [short(n, 50_000 if n == 30 else 100, days=(n - 60) / -20) for n in range(60)]
    assert standouts.pick_out(new, NOW) == []
    assert standouts.pick_out(grew[28:33], NOW) == []


@pytest.fixture
def ready(factory, live, monkeypatch):  # noqa: F811
    """Every NPC knows 20 channels, each with 4 standouts among 80 videos."""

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

    def shorts(key, uploads):
        factory.listed.append(uploads)
        return [
            {
                **short(n, 900_000 if n % 20 == 10 else 10_000),
                "id": f"{uploads}-{n}",
                "title": f"{uploads} {'big' if n % 20 == 10 else 'small'} {n}",
            }
            for n in range(80)
        ]

    monkeypatch.setattr(standouts, "_shorts", shorts)
    return factory


def model(f, monkeypatch, skill=0.0, seed=1, break_after=None):
    """A Claude that finds the idea in a standout that much more often than in other titles."""

    dice, asked = random.Random(seed), []

    def structured(**kw):
        asked.append(kw)
        if break_after is not None and len(asked) > break_after:
            raise WriterUnavailable("Claude is busy")
        body = json.loads(kw["prompt"])
        if kw["output"] is standouts.Ideas:
            words = {"format": "a race", "own_version": "soup against stew"}
            shared = {**words, "idea": "two sides, who wins", "seen_in": [1, 5, 9]}
            alone = {**words, "idea": "only one page did this", "seen_in": [1, 2]}
            return standouts.Ideas(ideas=[alone, shared])
        uses = [
            {"title": t["number"], "idea": int(dice.random() < 0.2 + skill * ("big" in t["title"]))}
            for t in body["titles"]
        ]
        return standouts.Uses(uses=uses)

    monkeypatch.setattr(f.writer, "structured", structured)
    return asked


def eyes():
    asked = []

    def ask(video_id, text, output, pool=None):
        asked.append(video_id)
        return output(how="starts with the finish"), {"input": 300, "output": 60, "thought": 0}

    return SimpleNamespace(ask=ask, asked=asked)


def start(f, watcher=None):
    standouts.approve(f)
    standouts.run(f, watcher=watcher or eyes())
    return standouts.overview(f)


def page_of(f):
    return scrollers.npcs(f.db)[0]["pages"][0]["id"]


def test_nothing_runs_or_costs_before_the_button(ready, monkeypatch):
    asked = model(ready, monkeypatch)
    standouts.run(ready, watcher=eyes())
    assert not asked and not ready.listed
    assert ready.spend.purse_left("STANDOUTS_X") == 0
    standouts.approve(ready)
    assert ready.spend.purse_left("STANDOUTS_X") == pytest.approx(0.40)


def test_ideas_that_carry_over_pass_and_reach_the_makers(ready, monkeypatch):
    asked, w = model(ready, monkeypatch, skill=0.3), eyes()
    view = start(ready, w)
    result = view["result"]
    assert result["better"] and result["channels"] == 30
    assert result["standouts"] == 120 and result["ordinary"] == 360
    assert result["standouts_using"] > result["ordinary_using"]
    # The ideas that are tested come from the other half only, and the labels are blind.
    halves = [a["prompt"] for a in asked if a["output"] is standouts.Ideas][:3]
    labelled = [a for a in asked if a["output"] is standouts.Uses]
    sides = [
        set(re.findall(r"up-[\w-]+", "".join(p))) for p in (halves, [a["prompt"] for a in labelled])
    ]
    assert len(sides[0]) == len(sides[1]) == 30 and not sides[0] & sides[1]
    assert not any("stood" in a["prompt"] or "ordinary" in a["prompt"] for a in labelled)
    # Only what several pages share is kept, in our own words, without titles or links.
    [idea] = view["npcs"][0]["ideas"]
    assert idea["pages"] == 3 and len(w.asked) == 3
    assert scrollers.carries_over(ready.db)
    told = scrollers.standouts(ready.db, page_of(ready))
    how = "Built like this: starts with the finish (stood out on 3 different pages)"
    assert told == [f"two sides, who wins Told as: a race {how}"]
    assert "up-" not in dumps([ready.db.get_setting(standouts.STATE), view])
    assert ready.spend.learning_today() == 0


def test_luck_rarely_passes(ready, monkeypatch):
    passed = 0
    for seed in range(60):
        dice = random.Random(seed)
        videos = [{"id": "", "title": "a", "plain": ["b", "c", "d"]}] * 4
        found = {"N": [{"channel": str(c), "half": 1, "videos": videos} for c in range(40)]}
        labels = {"N": {str(n): int(dice.random() < 0.3) for n in range(640)}}
        passed += standouts.verdict({"found": found, "labels": labels}, {})["better"]
    assert passed <= 7


def test_ideas_that_do_not_carry_over_say_so(ready, monkeypatch):
    model(ready, monkeypatch, seed=2)
    view = start(ready)
    assert view["finished"] and not view["result"]["better"] and view["npcs"]
    # They stay optional, and an idea only two pages share may be chance.
    page = page_of(ready)
    store = NpcStore(
        db=ready.db, pages=ready.pages, templates=ready.templates, line=None, spend=ready.spend
    )
    facts, _ = page_facts(store, None, ready.pages.get(page))
    assert facts["standout_ideas"] == []
    assert "two sides, who wins" in facts["optional_ideas_from_videos_that_spread"][0]
    key = f"{scrollers.STANDOUTS}:{scrollers.owner(ready.db, page)}"
    saved = ready.db.get_setting(key)
    ready.db.set_setting(key, {**saved, "ideas": [{**saved["ideas"][0], "pages": 2}]})
    assert scrollers.standouts(ready.db, page) == []


def test_a_stop_carries_on_without_paying_twice(ready, monkeypatch):
    model(ready, monkeypatch, break_after=10)
    view = start(ready)
    assert not view["finished"] and view["error"] == "Claude is busy" and standouts.due(ready)
    listed, asked = len(ready.listed), model(ready, monkeypatch)
    standouts.run(ready, watcher=eyes())
    assert standouts.overview(ready)["finished"] and len(ready.listed) == listed
    assert len(asked) == 6 + 12 - 10


def test_it_renews_itself_every_week_from_the_daily_money(ready, monkeypatch):
    model(ready, monkeypatch)
    start(ready)
    assert not standouts.due(ready)
    later, asked = NOW + timedelta(days=8), model(ready, monkeypatch)
    assert standouts.due(ready, later)
    monkeypatch.setattr(type(ready.spend), "learning_left", lambda self: 0.001)
    assert not standouts.due(ready, later)  # today's money is gone
    monkeypatch.setattr(type(ready.spend), "learning_left", lambda self: 0.03)
    standouts.run(ready, now=later)
    assert [a["subject"][:4] for a in asked] == ["FEED"] * 3
    assert all(a["model"] == feed.READER_MODEL for a in asked)
    assert not standouts.due(ready, later) and scrollers.standouts(ready.db, page_of(ready))


def test_nothing_is_used_while_comparing_is_off(ready, monkeypatch):
    model(ready, monkeypatch)
    start(ready)
    ready.db.set_setting(winners.SWITCH, False)
    assert scrollers.standouts(ready.db, page_of(ready)) == []
    assert not standouts.due(ready, NOW + timedelta(days=30))


def test_the_button_on_the_screen(ready, monkeypatch):
    model(ready, monkeypatch, skill=0.3)
    monkeypatch.setattr(feed, "watcher_for", lambda f: eyes())
    client = TestClient(server.app)
    assert client.get("/feed").json()["standouts"]["limit_gbp"] == 0.40
    assert client.post("/feed/standouts").status_code == 200
    assert client.get("/feed").json()["standouts"]["result"]["better"]
    assert client.post("/feed/standouts").status_code == 409


def test_short_videos_are_read_from_every_page_of_uploads(monkeypatch):
    def youtube(path, params, key):
        if path == "playlistItems":
            page = int(params.get("pageToken", 0))
            more = {"nextPageToken": str(page + 1)} if page < 9 else {}
            return {"items": [{"contentDetails": {"videoId": f"p{page}"}}], **more}
        long = params["id"] == "p1"
        return {
            "items": [
                {
                    "id": params["id"],
                    "snippet": {"title": "x", "publishedAt": "2026-12-01T10:00:00Z"},
                    "contentDetails": {"duration": "PT5M" if long else "PT30S"},
                    "statistics": {"viewCount": "7"},
                }
            ]
        }

    monkeypatch.setattr(feed, "_youtube", youtube)
    assert [v["id"] for v in standouts._shorts("k", "u")] == ["p0", "p2", "p3"]


def test_a_channel_two_npcs_know_is_read_once_and_teaches_both(ready, monkeypatch):
    first, second = [n["id"] for n in scrollers.npcs(ready.db)][:2]
    same = standouts._channels
    monkeypatch.setattr(
        standouts, "_channels", lambda f, key, npc: same(f, key, first if npc == second else npc)
    )
    found = standouts._collect(ready, scrollers.npcs(ready.db))
    assert len(ready.listed) == 2 * CHANNELS and len(found) == 3
    assert {c["channel"] for c in found[first]} == {c["channel"] for c in found[second]}
    assert found[first][0] is not found[second][0]


def test_a_renewal_cut_short_goes_on_with_the_others(ready, monkeypatch):
    model(ready, monkeypatch)
    start(ready)
    later = NOW + timedelta(days=8)
    monkeypatch.setattr(standouts, "now_iso", lambda: later.isoformat())
    asked = model(ready, monkeypatch)
    answer = ready.writer.structured

    def poor(**kw):
        if len(asked) >= 2:
            raise SpendBlocked("no money left today", reason="learning")
        return answer(**kw)

    monkeypatch.setattr(ready.writer, "structured", poor)
    standouts.run(ready, now=later)
    asked = model(ready, monkeypatch)
    standouts.run(ready, now=later + timedelta(days=1))
    assert [a["subject"] for a in asked] == [f"FEED_{scrollers.npcs(ready.db)[2]['id']}_STANDOUTS"]
