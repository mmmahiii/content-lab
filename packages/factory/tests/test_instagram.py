import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from content_lab_factory import instagram, server
from content_lab_factory.eyes import ReelReading
from content_lab_factory.spend import SpendBlocked

TOKEN = "fake-meta-token-" * 32
ROOT = "/eyes/watchlist"
HOOK = "Why did the rice stick?"


@pytest.fixture
def api(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    monkeypatch.setattr(instagram.http.client, "HTTPSConnection", Mock(side_effect=AssertionError))
    monkeypatch.setattr(
        instagram, "_download", lambda url, dest, limit: bool(url and dest.write_bytes(b"jpg"))
    )
    monkeypatch.setattr(factory.writer, "structured", Mock(side_effect=read_picture))
    monkeypatch.setattr(type(factory.writer), "enabled", property(lambda self: True))
    return TestClient(server.app)


def read_picture(**_):
    # The model misreads a number and says "not a screenshot": Meta's facts must win.
    return ReelReading(
        is_reel=False,
        hook_text=HOOK,
        hook_style="question",
        first_frame="rice welded to a pan",
        likes="7",
    )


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
            caption="Recipe below" if i == 4 else "plain",
            like_count=100 * n,
            comments_count=n * 5,
            view_count=1000 * n,
            thumbnail_url="https://x.cdninstagram.com/c.jpg",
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
        assert ("view_count" in fields) and "media_url" in fields
        assert ("thumbnail_url" in fields) == (i == 0)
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
    opened = factory.eyes.openings_for("x", niche="cooking")
    assert opened[0]["first_frame"] == "Cover picture: rice welded to a pan"
    sighting = api.get("/eyes").json()["sightings"][0]
    assert sighting["source"] == "watchlist" and sighting["reading"]["hook_style"] == "question"
    assert sighting["reading"]["likes"] == "300" and sighting["reading"]["is_reel"]
    assert sighting["reading"]["page_handle"] == "@rice.pan"
    assert api.get(f"/eyes/sightings/{sighting['id']}/file").content == b"jpg"
    api.post(f"/eyes/sightings/{sighting['id']}/read")
    factory.eyes.wait_idle()
    assert factory.eyes.require(sighting["id"])["reading"] == sighting["reading"]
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
        del r["view_count"], r["comments_count"]
    for r in a:
        del r["view_count"], r["media_product_type"]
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


def test_no_picture_teaches_nothing_and_is_tried_again(api, factory, monkeypatch):
    connect(api)
    add(api)
    items = media()
    url = items[3].pop("thumbnail_url")
    monkeypatch.setattr(instagram, "discover", lambda *_: items)
    page = api.post(ROOT + "/check").json()["pages"][0]
    assert page["reels"][0]["score"] == 3 and not page["reels"][0]["learned"]
    assert not factory.eyes.list()
    items[3]["thumbnail_url"] = url
    assert instagram.check_due(factory, now=datetime.now(UTC) + timedelta(days=1)) == {"cooking"}


def test_a_long_cover_note_can_still_be_corrected(api, factory, monkeypatch):
    connect(api)
    add(api)
    monkeypatch.setattr(instagram, "discover", lambda *_: media())
    long = read_picture().model_copy(update={"first_frame": "x" * 200})
    factory.writer.structured.side_effect = lambda **_: long
    api.post(ROOT + "/check")
    sid = factory.eyes.list()[0]["id"]
    assert factory.eyes.fix(sid, {"likes": "9"})["reading"]["likes"] == "9"


def test_reads_are_capped_per_page_and_day(api, factory, monkeypatch):
    connect(api)
    items = [
        dict(media()[0], id=str(i), like_count=100 if i < 20 else 900 + i, timestamp=f"t{i:02}")
        for i in range(26)
    ]
    for item in items:
        del item["comments_count"], item["view_count"]
    monkeypatch.setattr(
        instagram, "discover", lambda _, __, h: [dict(r, id=h[-1] + r["id"]) for r in items]
    )
    monkeypatch.setattr(instagram, "READS_PER_DAY", 5)
    for n in range(1, 4):
        add(api, f"page{n}")
    api.post(ROOT + "/check")
    seen = [r["id"] for r in factory.eyes.list()]
    assert sorted(seen) == ["IG_123", "IG_124", "IG_125", "IG_224", "IG_225"]


def test_paused_spend_leaves_the_opening_for_later(api, factory, monkeypatch):
    connect(api)
    add(api)
    monkeypatch.setattr(instagram, "discover", lambda *_: media())
    factory.writer.structured.side_effect = SpendBlocked("over the cap", reason="cap")
    page = api.post(ROOT + "/check").json()["pages"][0]
    assert not page["reels"][0]["learned"] and factory.eyes.list()[0]["status"] == "waiting"
    factory.writer.structured.side_effect = read_picture
    assert instagram.check_due(factory, now=datetime.now(UTC) + timedelta(days=1)) == {"cooking"}
    assert len(factory.eyes.list()) == 1 and factory.eyes.list()[0]["status"] == "read"


def test_token_alone_finds_the_account(api, monkeypatch):
    page = {"instagram_business_account": {"id": "987"}}
    monkeypatch.setattr(instagram, "_request", Mock(return_value={"data": [{"id": "1"}, page]}))
    body = {"account_id": "", "token": TOKEN}
    assert api.put(ROOT + "/connection", json=body).json()["account_id"] == "987"
    monkeypatch.setattr(instagram, "_request", Mock(return_value={"error": {"message": TOKEN}}))
    res = api.put(ROOT + "/connection", json=body)
    assert res.status_code == 422 and TOKEN not in res.text


def test_opening_strip_shows_the_first_seconds(tmp_path, monkeypatch):
    video = tmp_path / "in.mp4"
    parts = "color=red:s=90x160:d=1[a];color=lime:s=90x160:d=1[b];color=blue:s=90x160:d=2[c]"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-filter_complex", f"{parts};[a][b][c]concat=n=3", str(video)],
        check=True,
    )
    monkeypatch.setattr(
        instagram, "_download", lambda url, dest, _: bool(shutil.copyfile(video, dest))
    )
    picture, shows = instagram.opening({"media_url": "x"}, tmp_path, "ffmpeg")
    image = Image.open(picture).convert("RGB")
    assert shows == "opening" and image.size == (1620, 960)
    strongest = [max(range(3), key=image.getpixel((x, 480)).__getitem__) for x in (270, 810, 1350)]
    assert strongest == [0, 1, 2]


def test_downloads_only_come_from_meta(tmp_path, monkeypatch):
    monkeypatch.setattr(instagram.http.client, "HTTPSConnection", Mock(side_effect=AssertionError))
    for url in ("", "http://x.fbcdn.net/a", "https://evil.com/a", "https://fbcdn.net.evil.com/a"):
        assert not instagram._download(url, tmp_path / "f", 10)
