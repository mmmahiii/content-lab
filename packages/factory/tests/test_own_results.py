import sqlite3
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import own_results, server
from content_lab_factory.db import Database, now_iso
from content_lab_factory.reels.outcomes import ideas

TOKEN = "fake-page-token-" * 4
ROOT = "/instagram/pages"


@pytest.fixture
def api(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    return TestClient(server.app)


@pytest.fixture
def page(factory):
    return factory.pages.create("@Rice.Pan")["id"]


class Instagram:
    """Stands in for graph.instagram.com."""

    def __init__(self):
        self.calls = []
        self.insights = {
            "views": 1000,
            "shares": 30,
            "saved": 12,
            "ig_reels_avg_watch_time": 4200,
            "reels_skip_rate": 35.5,
        }
        self.no_skip = False

    def __call__(self, path, params, token):
        self.calls.append((path, token))
        if path.endswith("/me"):
            return {"username": "rice.pan"}
        if path == "/refresh_access_token":
            return {"access_token": "renewed-token-" * 4}
        if path.endswith("/me/media"):
            links = ("reel/AAA", "rice.pan/reel/BBB", "p/other")
            return {
                "data": [
                    {"id": str(i), "permalink": f"https://www.instagram.com/{x}/"}
                    for i, x in enumerate(links)
                ]
            }
        if self.no_skip and "skip" in params["metric"]:
            return {"error": {"code": 100}}
        return {
            "data": [
                {"name": k, "values": [{"value": v}]}
                for k, v in self.insights.items()
                if k in params["metric"]
            ]
        }


@pytest.fixture
def instagram(monkeypatch):
    fake = Instagram()
    monkeypatch.setattr(own_results, "_get", fake)
    return fake


def shown(res):
    return next(p for p in res.json()["pages"] if p["handle"] == "@rice.pan")


def posted(factory, page, reel, code, hours):
    at = (datetime.now(UTC) - timedelta(hours=hours)).isoformat(timespec="seconds")
    url = f"https://www.instagram.com/reel/{code}/?igsh=x" if code else None
    factory.db.execute(
        "INSERT INTO reels(id,page_id,status,posted_at,post_url,created_at,updated_at)"
        " VALUES(?,?,'posted',?,?,?,?)",
        (reel, page, at, url, now_iso(), now_iso()),
    )


def connect(api, page, token=TOKEN):
    return api.put(f"{ROOT}/{page}", json={"token": token})


def test_numbers_arrive_once_after_two_days(api, factory, page, instagram):
    posted(factory, page, "REEL_1", "AAA", 60)
    posted(factory, page, "REEL_2", "BBB", 5)
    posted(factory, page, "REEL_3", None, 60)
    res = connect(api, page)
    assert res.status_code == 200 and TOKEN not in res.text
    assert TOKEN not in str(factory.db.all("SELECT * FROM settings"))
    row = shown(api.post(ROOT + "/check"))
    assert (row["connected"], row["posted"], row["measured"]) == (True, 3, 1)
    assert row["missing_link"] == 1 and not row["error"]
    result = factory.pilot.latest_result("REEL_1")
    assert (result["views"], result["saves"], result["shares"]) == (1000, 12, 30)
    assert result["avg_watch_seconds"] == 4.2 and result["skip_pct"] == 35.5
    count = len(instagram.calls)
    api.post(ROOT + "/check")
    assert len(instagram.calls) == count  # once a day
    later = datetime.now(UTC) + timedelta(days=2)
    assert own_results.check_due(factory, now=later) == 1  # only the reel now old enough
    assert factory.db.scalar("SELECT COUNT(*) FROM results") == 2


def test_typed_numbers_are_never_replaced(api, factory, page, instagram):
    posted(factory, page, "REEL_1", "AAA", 60)
    factory.pilot.add_result("REEL_1", {"views": 5})
    connect(api, page)
    api.post(ROOT + "/check")
    assert factory.pilot.latest_result("REEL_1")["views"] == 5


def test_missing_metrics_are_unknown_not_zero(api, factory, page, instagram):
    posted(factory, page, "REEL_1", "AAA", 60)
    connect(api, page)
    instagram.insights = {}
    assert own_results.check_due(factory) == 0
    instagram.insights = {"views": 7}
    instagram.no_skip = True
    assert own_results.check_due(factory, now=datetime.now(UTC) + timedelta(days=1)) == 1
    result = factory.pilot.latest_result("REEL_1")
    assert result["views"] == 7 and result["skip_pct"] is None and result["shares"] is None


def test_wrong_account_and_errors_do_not_leak(api, factory, page, instagram, monkeypatch):
    other = factory.pages.create("@other")["id"]
    res = connect(api, other)
    assert res.status_code == 422 and "@rice.pan, not @other" in res.text
    assert connect(api, "PAGE_404").status_code == 404
    connect(api, page)
    posted(factory, page, "REEL_1", "AAA", 60)
    monkeypatch.setattr(own_results, "_get", Mock(side_effect=RuntimeError(TOKEN)))
    res = api.post(ROOT + "/check")
    assert shown(res)["error"] and TOKEN not in res.text
    assert shown(connect(api, page, ""))["connected"] is False


def test_token_renews_weekly(api, factory, page, instagram):
    connect(api, page)
    own_results.check_due(factory)
    assert not any(p == "/refresh_access_token" for p, _ in instagram.calls)
    posted(factory, page, "REEL_1", "AAA", 60)
    own_results.check_due(factory, now=datetime.now(UTC) + timedelta(days=8))
    assert instagram.calls[-1][1].startswith("renewed-token-")


def test_paused_factory_does_not_look(api, factory, page, instagram):
    connect(api, page)
    count = len(instagram.calls)
    factory.spend.set_paused(True)
    api.post(ROOT + "/check")
    assert len(instagram.calls) == count


def test_older_databases_gain_the_skip_column(tmp_path):
    path = tmp_path / "old.db"
    Database(path).close()
    with sqlite3.connect(path) as conn:
        conn.execute("ALTER TABLE results DROP COLUMN skip_pct")
    db = Database(path)
    assert "skip_pct" in {r["name"] for r in db.all("PRAGMA table_info(results)")}
    db.close()


def test_fewer_skips_count_as_better():
    db = Mock()
    db.all.return_value = [
        {"plan": {"subject": "dogs" if i < 5 else "cats"}, "views": 100, "skip_pct": 20 + 5 * i}
        for i in range(10)
    ]
    found = ideas(db, "page")
    assert len(found) == 1 and "dogs" in found[0] and "30.0% skipped" in found[0]


def test_access_is_kept_alive_while_spending_is_paused(api, factory, page, instagram):
    connect(api, page)
    factory.spend.set_paused(True)
    later = datetime.now(UTC) + timedelta(days=8)
    own_results.check_due(factory, now=later)
    own_results.check_due(factory, now=later)
    assert [p for p, _ in instagram.calls].count("/refresh_access_token") == 1
    assert not any(p.endswith("/me/media") for p, _ in instagram.calls)
