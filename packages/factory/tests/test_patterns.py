from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.db import dumps, now_iso
from content_lab_factory.reels.patterns import capture, get_patterns, library
from content_lab_factory.studio.hookdrop import HookDrop


def quiz():
    return {
        "hook": "Why does bread rise?",
        "beats": [
            {"role": "hook", "text": "Why does bread rise?", "seconds": 1.5},
            {"role": "clue", "text": "Look for bubbles.", "seconds": 1.5},
            {"role": "reveal", "text": "Yeast gives off gas.", "seconds": 2},
        ],
    }


def test_patterns_by_page_and_kind(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    client = TestClient(server.app)
    page = client.get("/npcs").json()["npcs"][0]["pages"][0]["id"]
    assert get_patterns(page, "all", 5) == []
    drop = HookDrop(factory.db)
    drop.drop(
        "Why do eggs float?\nWhy is my rice sticky?\nStop doing this with garlic", niche="cooking"
    )
    drop.drop("3 villains ranked worst to best", niche="comics")
    picks = get_patterns(page, "animation", 4)
    assert [p["kind"] for p in picks] == ["hook", "pacing", "payoff", "retention"]
    assert picks[0]["count"] == 2
    assert picks[0]["id"] == "hook:question"
    assert "villains" not in str(picks)
    assert get_patterns({"id": page}, "hook", 1) == picks[:1]
    assert get_patterns(page, "hook", 0) == []
    assert get_patterns("missing", "hook", 3) == []
    assert get_patterns(page, "unknown", 4) == []
    assert client.get("/studio/patterns?page_id=missing").status_code == 404
    items = client.get(f"/studio/patterns?page_id={page}").json()["patterns"]
    assert items == library(factory.db, page)
    assert not factory.db.all("SELECT * FROM spend")


def test_screenshot_evidence_and_retention(factory):
    db = factory.db
    stamp = now_iso()
    for i, status in enumerate(["read", "read", "failed"]):
        reading = {
            "hook_text": "My kitchen makeover" if i < 2 else "Wrong one",
            "format": "then_vs_now",
        }
        db.execute(
            "INSERT INTO sightings(id,source,status,reading,created_at,updated_at) "
            "VALUES (?, 'screenshot', ?, ?, ?, ?)",
            (str(i), status, dumps(reading), stamp, stamp),
        )
    direct = {p["id"]: p for p in library(db, None)}
    assert direct["retention:contrast"]["count"] == 1
    assert direct["payoff:change"]["examples"] == ["My kitchen makeover"]
    assert "pacing:quick" not in direct
    db.execute(
        "INSERT INTO reels(id,page_id,status,plan,created_at,updated_at) "
        "VALUES ('R','P','posted',?,?,?)",
        (dumps(quiz()), stamp, stamp),
    )
    db.set_setting("page_niche:P", "cooking")
    for pct in [10, 75]:
        db.execute(
            "INSERT INTO results(reel_id,retention_pct,entered_at) VALUES ('R',?,?)", (pct, stamp)
        )
    items = {p["id"]: p for p in library(db, "P")}
    assert items["pacing:quick"]["posted"] == 1
    assert items["pacing:quick"]["score"] == 2.5
    assert "Yeast" in items["payoff:answer"]["examples"][0]
    assert "hook:question" not in {p["id"] for p in library(db, {"niche": "comics"})}


def test_only_matches_are_saved_and_workers_cannot_share_selections(factory):
    db = factory.db
    HookDrop(db).drop("Why do eggs float?\nStop doing this with garlic")

    def plan(kind):
        with capture(db) as selected:
            get_patterns(None, kind, 10)
            return selected.matches(None, quiz())

    with ThreadPoolExecutor(2) as pool:
        hook, payoff = pool.map(plan, ["hook", "payoff"])
    assert [p["id"] for p in hook if p["supplied"]] == ["hook:question"]
    assert [p["id"] for p in payoff if p["supplied"]] == ["payoff:answer"]
    assert "payoff:fix" not in {p["id"] for p in payoff}
    assert next(p["cue"] for p in hook if p["kind"] == "retention") == "Look for bubbles."
    with capture(db) as selected:
        assert not any(p["supplied"] for p in selected.matches(None, quiz()))
    db.execute("DELETE FROM sightings")
    assert not library(db, None)
    assert hook[0]["examples"]
