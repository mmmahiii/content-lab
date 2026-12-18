from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import instagram, server

TOKEN = "fake-meta-token-" * 32
ROOT = "/eyes/watchlist"
HOOK = "Why did the rice stick?"


@pytest.fixture
def api(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    monkeypatch.setattr(instagram.http.client, "HTTPSConnection", Mock(side_effect=AssertionError))
    return TestClient(server.app)


def add(api, handle="@Rice.Pan", niche="cooking"):
    return api.post(ROOT + "/pages", json={"handle": handle, "niche": niche})


def connect(api):
    res = api.put(ROOT + "/connection", json={"account_id": "1234", "token": TOKEN})
    assert res.status_code == 200 and res.json()["token_set"]
    assert TOKEN not in res.text


def media():
    return [
        dict(
            id=str(i),
            media_product_type="REELS",
            timestamp=f"2026-11-0{i}",
            caption=HOOK + "\nRecipe below" if i == 4 else "plain",
            like_count=100 * n,
            comments_count=n * 5,
            views=1000 * n,
        )
        for i, n in enumerate((1, 1, 1, 3), 1)
    ]


def test_graph_request_and_unavailable_views(monkeypatch):
    connection = Mock()
    monkeypatch.setattr(instagram.http.client, "HTTPSConnection", connection)
    connection.return_value.getresponse.return_value.read.side_effect = [
        b'{"error":{"code":100}}',
        b'{"business_discovery":{"username":"rice.pan","media":{"data":[{"id":"42"}]}}}',
    ]
    assert instagram.discover("1234", TOKEN, "rice.pan") == [{"id": "42"}]
    connection.assert_called_with("graph.facebook.com", timeout=20)
    calls = connection.return_value.request.call_args_list
    assert len(calls) == 2
    for i, call in enumerate(calls):
        method, url = call.args
        assert method == "GET" and TOKEN not in url and url.startswith("/v24.0/1234?")
        fields = parse_qs(urlsplit(url).query)["fields"][0]
        assert "business_discovery.username(rice.pan)" in fields
        assert "like_count,comments_count" in fields
        assert ("views" in fields) == (i == 0)
        assert call.kwargs["headers"] == {"Authorization": f"Bearer {TOKEN}"}


def test_daily_learning_and_removal(api, factory, monkeypatch):
    fetch = Mock(
        return_value=media() + [dict(id="55", media_product_type="FEED", like_count=99999)]
    )
    monkeypatch.setattr(instagram, "discover", fetch)
    assert add(api).status_code == 201
    assert len(add(api, "rice.pan").json()["pages"]) == 1
    assert add(api, "bad){media").status_code == 422
    api.post(ROOT + "/check")
    fetch.assert_not_called()
    connect(api)
    assert TOKEN not in api.get("/settings/keys").text
    assert TOKEN not in str(factory.db.all("SELECT * FROM settings"))
    factory.spend.set_paused(True)
    api.post(ROOT + "/check")
    fetch.assert_not_called()
    factory.spend.set_paused(False)
    page = api.post(ROOT + "/check").json()["pages"][0]
    assert not page["error"] and len(page["reels"]) == 4
    top = page["reels"][0]
    assert top["score"] == 3 and top["learned"] and top["views"] == 3000
    api.post(ROOT + "/check")
    fetch.assert_called_once_with("1234", TOKEN, "rice.pan")
    assert factory.eyes.hooks_for("x", niche="cooking") == [HOOK]
    assert not factory.eyes.hooks_for("x", niche="comics")
    sighting = api.get("/eyes").json()["sightings"][0]
    assert sighting["source"] == "watchlist" and sighting["reading"]["hook_style"] == "question"
    assert api.post(f"/eyes/sightings/{sighting['id']}/read").json()["status"] == "read"
    learning = api.get("/studio/learning").json()
    assert learning["hooks"]["watchlist"] == 1
    assert learning["npcs"][0]["report"]["studied"]["hooks_total"] == 1
    assert learning["npcs"][-1]["report"] is None
    assert not factory.spend.ledger()
    fetch.return_value[3]["like_count"] = 600
    assert not instagram.check_due(factory, now=datetime.now(UTC) + timedelta(days=1))
    assert fetch.call_count == 2 and len(factory.eyes.list()) == 1
    assert api.get(ROOT).json()["pages"][0]["reels"][0]["likes"] == 600
    assert not api.delete(ROOT + "/pages/rice.pan").json()["pages"]
    assert not factory.db.all("SELECT * FROM instagram_reels")


def test_baseline_and_missing_metrics(api, monkeypatch):
    connect(api)
    add(api)
    add(api, "second")
    a = media()
    b = media()
    for i, r in enumerate(b):
        r["id"] = str(i + 10)
        r["like_count"] = 300
        del r["views"], r["comments_count"]
    for r in a:
        del r["views"], r["media_product_type"]
        r["permalink"] = "https://www.instagram.com/reel/abc/"
    monkeypatch.setattr(instagram, "discover", lambda _, __, h: a if h == "rice.pan" else b)
    pages = api.post(ROOT + "/check").json()["pages"]
    first, second = (p["reels"][0] for p in pages)
    assert first["score"] == 3 and first["views"] is None
    assert second["score"] == 1 and not second["learned"]
    assert instagram.score(first, pages[0]["reels"][:3]) is None
    assert api.get("/eyes").json()["sightings"][0]["reading"]["views"] == ""


def test_errors_do_not_leak_or_block_other_pages(api, monkeypatch):
    connect(api)
    add(api)
    add(api, "second")
    responses = Mock(side_effect=[{"error": {"code": 190, "message": TOKEN}}, RuntimeError(TOKEN)])
    monkeypatch.setattr(instagram, "_request", responses)
    res = api.post(ROOT + "/check")
    assert TOKEN not in res.text
    assert all(p["error"] for p in res.json()["pages"])
    api.post(ROOT + "/check")
    assert responses.call_count == 2
    assert not api.put(ROOT + "/connection", json={"account_id": "", "token": ""}).json()[
        "token_set"
    ]


def test_startup_checks_once_across_restarts(api, factory, monkeypatch):
    from threading import Event

    add(api)
    connect(api)
    ran = Event()
    fetch = Mock(return_value=media())
    monkeypatch.setattr(instagram, "discover", fetch)
    check = server._check_watchlist

    def observed():
        check()
        ran.set()

    monkeypatch.setattr(server, "_check_watchlist", observed)
    for _ in range(2):
        ran.clear()
        with TestClient(server.app):
            assert ran.wait(timeout=5)
    assert fetch.call_count == 1
    assert len(factory.eyes.list()) == 1
