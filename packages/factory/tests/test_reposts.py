from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import instagram, publish, reposts, server
from content_lab_factory.backups import Backups

VIDEO = b"0000ftypvideo"


def media(n, age=12, **kw):
    return {
        "id": str(n),
        "media_type": "VIDEO",
        "permalink": f"https://www.instagram.com/reel/{n}/",
        "caption": "A little idea #dinner",
        "like_count": 10,
        "comments_count": 2,
        "view_count": 50,
        "timestamp": (datetime.now(UTC) - timedelta(days=age)).isoformat(),
        **kw,
    }


@pytest.fixture
def board(factory, monkeypatch):
    f = factory
    page = f.pages.create("@destination")["id"]
    monkeypatch.setattr(server, "factory", lambda: f)
    monkeypatch.setattr(publish, "connected", lambda *a: True)
    monkeypatch.setattr(instagram, "_request", Mock(side_effect=AssertionError))
    monkeypatch.setattr(
        instagram, "_download", Mock(side_effect=lambda url, path, limit: path.write_bytes(VIDEO))
    )
    publish.configure(f, page, "approve", publish.DEFAULT, False)
    return f, page, TestClient(server.app)


def change(board, action, **kw):
    _, page, api = board
    response = api.post("/reposts/" + page, json={"action": action, **kw})
    assert response.status_code == 200, response.text
    return response.json()


def setup(board):
    change(board, "settings", enabled=True, weekly=1)
    change(board, "add", handle="@owner")
    return change(board, "confirm", notes={"owner": "By email"})


def test_permission_gate(board):
    f, page, api = board
    assert not change(board, "add", handle="@Owner")["enabled"]
    change(board, "settings", enabled=True)
    post = media(1, media_url="https://a.cdninstagram.com/1")
    reposts.intake(f, page, "owner", post, 8)
    assert not reposts.view(f, page)["items"]
    instagram._download.assert_not_called()
    assert (
        api.post(
            "/reposts/" + page, json={"action": "confirm", "notes": {"owner": "", "missing": ""}}
        ).status_code
        == 422
    )
    assert not reposts.allowed(f.db, page, "owner")
    source = change(board, "confirm", notes={"owner": "Yes"})["sources"][0]
    assert source["confirmed"] and source["note"] == "Yes"
    change(board, "add", handle="later")
    assert not reposts.allowed(f.db, page, "later")
    reposts.intake(f, page, "owner", post, 8)
    rid = reposts.view(f, page)["items"][0]["id"]
    reposts.enqueue(f, page)
    job = publish.row(f.db, rid)
    assert job["state"] == "queued" and "owner" not in job["caption"]
    change(board, "revoke", handle="owner")
    reposts.enqueue(f, page)
    assert not publish.row(f.db, rid) and publish.stopped(f, job)
    with pytest.raises(publish.PostingError):
        publish.insert(f.line, {"id": rid}, page, "repost", "")
    with pytest.raises(publish.PostingError):
        publish.send(f, job, "123", "fake")
    reposts.intake(f, page, "owner", media(2, media_url="https://a.cdninstagram.com/2"), 8)
    instagram._download.assert_called_once()
    with pytest.raises(ValueError):
        reposts.ingest(f, page, rid, "https://a.cdninstagram.com/1")
    instagram._download.assert_called_once()
    change(board, "block", handle="owner")
    assert (
        api.post("/reposts/" + page, json={"action": "add", "handle": "owner"}).status_code == 422
    )


def test_check_due(board, monkeypatch):
    f, page, api = board
    setup(board)
    monkeypatch.setitem(f.config.env, "INSTAGRAM_ACCESS_TOKEN", "fake")
    f.db.set_setting(instagram.ACCOUNT_SETTING, "123")
    hits = [
        media(i, like_count=80, comments_count=16, view_count=400, **extra)
        for i, extra in enumerate(
            [
                {},
                {"caption": "Repost!"},
                {"caption": "Credit @elsewhere"},
                {"collaborators": {"data": [{"username": "other"}]}},
                {"media_url": "https://x.cdninstagram.com/movie"},
            ],
            50,
        )
    ]
    posts = [
        *hits,
        *(media(i) for i in range(30)),
        media(99, 1, like_count=9999),
        media(98, 75, like_count=9999),
        media(97, media_type="IMAGE", like_count=9999),
    ]
    instagram._request.side_effect = None
    instagram._request.return_value = {
        "business_discovery": {"username": "owner", "media": {"data": posts}}
    }
    reposts.check_due(f)
    reposts.check_due(f)
    instagram._request.assert_called_once()
    items = reposts.view(f, page)["items"]
    assert len(items) == 5 and all(i["multiple"] == 8 for i in items)
    assert sum(i["stage"] == "skipped" for i in items) == 4
    assert sum(i["state"] == "queued" for i in items) == 1
    assert sum(i["reason"] == reposts.NO_FILE for i in items) == 2
    assert not list(reposts.standouts(posts[:5], datetime.now(UTC)))


def test_collaborator_revocation_and_pause(board):
    f, page, _ = board
    setup(board)
    change(board, "add", handle="friend")
    change(board, "confirm", notes={"friend": ""})
    reposts.intake(f, page, "owner", media(5, collaborators=["friend"], media_url="file"), 4)
    f.pages.update(page, status="paused")
    reposts.enqueue(f, page)
    assert not f.db.scalar("SELECT 1 FROM instagram_posts")
    f.pages.update(page, status="active")
    reposts.enqueue(f, page)
    assert f.db.scalar("SELECT 1 FROM instagram_posts")
    change(board, "revoke", handle="friend")
    assert not f.db.scalar("SELECT 1 FROM instagram_posts")


@pytest.mark.parametrize("result", ["yes", "unsure", "no", None])
def test_faith(board, monkeypatch, result):
    f, page, _ = board
    setup(board)
    f.db.set_setting("page_niche:" + page, "islam")
    watcher = Mock()
    watcher.ask.return_value = (
        reposts.Review(scripture=result or "unsure", caption="A moment of calm."),
        {"input": 1000, "output": 50, "thought": 0},
    )
    monkeypatch.setattr(reposts.feed, "watcher_for", lambda f: watcher if result else None)
    reposts.intake(f, page, "owner", media(7, media_url="file"), 3)
    reposts.enqueue(f, page)
    data = reposts.view(f, page)
    if result:
        assert data["cost"] > 0
    item = data["items"][0]
    if result != "no":
        assert item["stage"] == "skipped" and not item["state"]
        assert item["reason"] == (reposts.LOOK if result else reposts.UNCHECKED)
        assert not reposts.path(f, item["id"]).exists()
        # What was found stays out for good. A check that couldn't run is tried again.
        reposts.intake(f, page, "owner", media(7, media_url="file"), 3)
        again = reposts.view(f, page)["items"]
        assert len(again) == 1 and (again[0]["id"] == item["id"]) == bool(result)
        return
    assert publish.row(f.db, item["id"])["state"] == "queued"


def test_suggestions_stay_locked(board, monkeypatch):
    f, page, _ = board
    monkeypatch.setitem(f.config.env, "INSTAGRAM_ACCESS_TOKEN", "fake")
    f.db.set_setting(instagram.ACCOUNT_SETTING, "123")
    monkeypatch.setattr(instagram, "discover", lambda *a: [media(n) for n in range(10)])
    entries = change(board, "suggest")["sources"]
    assert entries and all(s["state"] == "ask" and not s["confirmed"] for s in entries)
    change(board, "block", handle=entries[0]["handle"])
    assert change(board, "suggest")["sources"][0]["state"] == "blocked"
    instagram._download.assert_not_called()


def test_scripture_in_the_caption_is_never_downloaded(board, monkeypatch):
    f, page, _ = board
    setup(board)
    f.db.set_setting("page_niche:" + page, "islam")
    probe = Mock(side_effect=AssertionError)
    monkeypatch.setattr(reposts, "review", probe)
    reposts.intake(f, page, "owner", media(20, caption="Quran 94:5", media_url="file"), 3)
    probe.assert_not_called()
    instagram._download.assert_not_called()
    assert reposts.view(f, page)["items"][0]["reason"] == reposts.LOOK


def test_disabled_and_duplicate_files(board):
    f, page, _ = board
    setup(board)
    for n in (1, 2):
        reposts.intake(f, page, "owner", media(n, media_url="file"), 3)
    reposts.enqueue(f, page)
    change(board, "settings", enabled=False)
    reposts.enqueue(f, page)
    assert not f.db.scalar("SELECT 1 FROM instagram_posts")
    change(board, "settings", enabled=True)
    reposts.enqueue(f, page)
    rid = f.db.scalar("SELECT reel_id FROM instagram_posts")
    publish.update(f.db, rid, state="posted", posted_at="2020-01-01")
    reposts.enqueue(f, page)
    assert f.db.scalar("SELECT count(*) FROM instagram_posts") == 1
    assert f.db.scalar("SELECT 1 FROM repost_items WHERE stage='skipped'")


def test_unconfirmed_source_cannot_queue_or_send(board):
    f, page, _ = board
    change(board, "add", handle="owner")
    change(board, "settings", enabled=True)
    f.db.execute(
        """INSERT INTO repost_items(id,page_id,handle,original,link,multiple,stage)
                    VALUES('bad',?,'owner','5','',3,'ready')""",
        (page,),
    )
    with pytest.raises(publish.PostingError):
        publish.insert(f.line, {"id": "bad"}, page, "repost", "")
    with pytest.raises(publish.PostingError):
        publish.send(f, {"reel_id": "bad", "page_id": page, "kind": "repost"}, "123", "fake")
    reposts.enqueue(f, page)
    assert not f.db.scalar("SELECT 1 FROM instagram_posts")


def test_real_instagram_time_counts_towards_the_week(board, monkeypatch):
    f, page, _ = board
    setup(board)
    for n in (1, 2):
        monkeypatch.setattr(
            instagram, "_download", lambda url, path, limit: path.write_bytes(VIDEO + url.encode())
        )
        reposts.intake(f, page, "owner", media(n, media_url=str(n)), 3)
    reposts.enqueue(f, page)
    rid = f.db.scalar("SELECT reel_id FROM instagram_posts")
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S+0000")
    link = "https://www.instagram.com/reel/abc/"
    monkeypatch.setattr(publish, "get", lambda *a: {"permalink": link, "timestamp": stamp})
    publish.receipt(f, rid, "9", "fake")
    reposts.enqueue(f, page)
    assert f.db.scalar("SELECT count(*) FROM instagram_posts") == 1


def test_stuck_and_unwanted_items(board):
    f, page, api = board
    setup(board)
    reposts.intake(f, page, "owner", media(1, media_url="file"), 3)
    reposts.enqueue(f, page)
    rid = f.db.scalar("SELECT reel_id FROM instagram_posts")
    # Instagram already has it, so it must never be sent again.
    publish.update(f.db, rid, state="check", media_id="5")
    for action in ("retry", "skip"):
        body = {"action": action, "item": rid}
        assert api.post("/reposts/" + page, json=body).status_code == 422
    publish.update(f.db, rid, media_id=None)
    change(board, "retry", item=rid)
    reposts.enqueue(f, page)
    job = publish.row(f.db, rid)
    assert job["state"] == "queued"
    change(board, "skip", item=rid)
    reposts.enqueue(f, page)
    assert not publish.row(f.db, rid) and publish.stopped(f, job)


def test_permission_given_back_starts_clean(board):
    f, page, _ = board
    setup(board)
    post = media(1, media_url="file")
    reposts.intake(f, page, "owner", post, 3)
    change(board, "revoke", handle="owner")
    reposts.intake(f, page, "owner", post, 3)
    assert not reposts.view(f, page)["items"]
    change(board, "confirm", notes={"owner": ""})
    reposts.intake(f, page, "owner", post, 3)
    reposts.enqueue(f, page)
    rid = f.db.scalar("SELECT reel_id FROM instagram_posts")
    publish.update(f.db, rid, state="posted", posted_at="2020-01-01T00:00:00+00:00")
    change(board, "revoke", handle="owner")
    change(board, "confirm", notes={"owner": ""})
    reposts.intake(f, page, "owner", post, 3)
    reposts.enqueue(f, page)
    assert f.db.scalar("SELECT count(*) FROM repost_items") == 1


def test_list_before_connecting(board):
    f, page, _ = board
    f.db.set_setting("page_niche:" + page, "islam")
    data = change(board, "suggest")
    assert not data["connected"] and len(data["sources"]) >= 8
    assert all(s["state"] == "ask" and not s["confirmed"] for s in data["sources"])


@pytest.mark.parametrize(
    "text", ["The Prophet ﷺ said", "Allah says in", "this verse", "Surah Yusuf"]
)
def test_scripture_words(text):
    assert reposts.SCRIPTURE.search(text)


def test_large_video_is_checked_from_a_small_copy(board, monkeypatch, tmp_path):
    f, _, _ = board
    video = tmp_path / "video.mp4"
    reposts.subprocess.run(
        [f.config.ffmpeg_bin, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=720x1280:d=2"]
        + ["-f", "lavfi", "-i", "sine=d=2", "-c:v", "libx264", str(video)],
        check=True,
    )
    before = video.read_bytes()
    monkeypatch.setattr(reposts, "REVIEW_BYTES", len(before) - 1)
    small = reposts.small_copy(f, video)
    assert small != video and small.stat().st_size < len(before) and video.read_bytes() == before


def test_sharing_with_another_page_does_not_stop_a_post(board):
    f, page, _ = board
    setup(board)
    refused = {"error": {"code": 100}}
    post = media(1, media_url="file")
    found = {"business_discovery": {"username": "owner", "media": {"data": [post]}}}
    instagram._request.side_effect = [refused, refused, found]
    [seen] = instagram.discover("123", "fake", "owner", ownership=True)
    reposts.intake(f, page, "owner", seen, 3)
    [first] = reposts.view(f, page)["items"]
    # Left out under the old rule: tried again.
    f.db.execute("UPDATE repost_items SET stage='skipped',reason=?", (reposts.SHARED,))
    reposts.intake(f, page, "owner", seen, 3)
    [item] = reposts.view(f, page)["items"]
    assert item["stage"] == "ready" and item["id"] != first["id"]
    reposts.enqueue(f, page)
    assert publish.row(f.db, item["id"])


@pytest.mark.parametrize("extra", [{"collaborators": ["rival"]}, {"username": "rival"}])
def test_a_blocked_page_still_stops_a_shared_post(board, extra):
    f, page, _ = board
    setup(board)
    change(board, "add", handle="rival")
    reposts.intake(f, page, "owner", media(1, media_url="file", **extra), 3)
    reposts.enqueue(f, page)
    assert f.db.scalar("SELECT 1 FROM instagram_posts")
    change(board, "block", handle="rival")
    assert not f.db.scalar("SELECT 1 FROM instagram_posts")
    reposts.intake(f, page, "owner", media(1, media_url="file", **extra), 3)
    [item] = reposts.view(f, page)["items"]
    assert item["stage"] == "skipped" and item["reason"] == reposts.BLOCKED


def test_a_failed_download_moves_on_and_comes_back(board, monkeypatch):
    f, page, _ = board
    setup(board)
    post = media(1, media_url="file")
    monkeypatch.setattr(instagram, "_download", Mock(side_effect=OSError))
    reposts.intake(f, page, "owner", post, 3)
    assert reposts.view(f, page)["items"][0]["reason"] == reposts.NO_FILE
    monkeypatch.setattr(instagram, "_download", lambda url, path, limit: path.write_bytes(VIDEO))
    reposts.intake(f, page, "owner", post, 3)
    reposts.enqueue(f, page)
    assert [i["state"] for i in reposts.view(f, page)["items"]] == ["queued"]


def test_post_now_keeps_every_check(board, monkeypatch):
    f, page, api = board
    setup(board)
    reposts.intake(f, page, "owner", media(1, media_url="file"), 3)
    rid = f.db.scalar("SELECT id FROM repost_items")

    def refused(item=rid):
        body = {"action": "now", "item": item}
        return api.post("/reposts/" + page, json=body).status_code == 422

    assert refused("other")
    change(board, "settings", enabled=False)
    assert refused()
    change(board, "settings", enabled=True, weekly=1)
    publish.configure(f, page, "off", publish.DEFAULT, False)
    assert refused() and not publish.row(f.db, rid)
    publish.configure(f, page, "approve", publish.DEFAULT, False)
    for queued in (False, True):
        f.db.execute("DELETE FROM instagram_posts")
        if queued:
            reposts.enqueue(f, page)
        change(board, "now", item=rid)
        job = publish.row(f.db, rid)
        assert job["kind"] == "repost" and job["scheduled"] <= datetime.now(UTC).isoformat()
    # An older late post and a busy worker don't push it back to a normal time.
    late = (datetime.now(UTC) - timedelta(minutes=5)).isoformat(timespec="seconds")
    publish.update(f.db, rid, scheduled=late, retry_at=late)
    f.db.execute(
        """INSERT INTO repost_items(id,page_id,handle,original,link,multiple,stage)
        VALUES('older',?,'owner','6','',3,'ready')""",
        (page,),
    )
    publish.insert(f.line, {"id": "older"}, page, "repost", "")
    older = (datetime.now(UTC) - timedelta(minutes=9)).isoformat(timespec="seconds")
    publish.update(f.db, "older", scheduled=older)
    sent = Mock()
    monkeypatch.setattr(publish, "process", sent)
    publish.tick(f)
    assert sent.call_args.args[1]["reel_id"] == "older"
    f.db.execute("DELETE FROM instagram_posts WHERE reel_id='older'")
    publish.tick(f)
    assert sent.call_args.args[1]["reel_id"] == rid
    publish.update(f.db, rid, state="posted", posted_at=datetime.now(UTC).isoformat())
    assert refused()
    f.db.execute(
        """INSERT INTO repost_items(id,page_id,handle,original,link,multiple,stage)
        VALUES('next',?,'owner','5','',3,'ready')""",
        (page,),
    )
    assert refused("next")  # this week's one is used
    change(board, "settings", enabled=True, weekly=2)
    change(board, "revoke", handle="owner")
    assert refused("next") and not publish.row(f.db, "next")


def test_turning_reposts_on_looks_straight_away(board):
    f, page, _ = board
    setup(board)
    f.db.execute("UPDATE repost_sources SET last_day='2099-01-01'")
    change(board, "settings", enabled=True, weekly=3)
    assert f.db.scalar("SELECT last_day FROM repost_sources")
    change(board, "settings", enabled=False)
    change(board, "settings", enabled=True)
    assert not f.db.scalar("SELECT last_day FROM repost_sources")


def test_only_waiting_videos_are_kept_and_the_record_stays(board, tmp_path):
    f, page, _ = board
    setup(board)
    change(board, "settings", enabled=True, weekly=7)
    for n in range(1, 6):
        instagram._download.side_effect = lambda url, p, limit: p.write_bytes(VIDEO + url.encode())
        reposts.intake(f, page, "owner", media(n, media_url=str(n)), 9 - n)
    ids = {i["original"]: i["id"] for i in f.db.all("SELECT * FROM repost_items")}
    kept = {n: reposts.path(f, rid) for n, rid in ids.items()}
    own = reposts.path(f, "x").parents[1] / "reels" / "REEL_1" / "reel.mp4"
    own.parent.mkdir(parents=True)
    own.write_bytes(VIDEO)
    for n in "123":
        publish.insert(f.line, {"id": ids[n]}, page, "repost", "")
    link = "https://www.instagram.com/reel/abc/"
    at = "2026-12-31T18:00:00+00:00"
    publish.update(f.db, ids["1"], state="posted", posted_at=at, permalink=link)
    publish.update(f.db, ids["2"], state="check", error=publish.CHECK)
    change(board, "skip", item=ids["4"])
    reposts.tidy(f)
    assert [n for n in "12345" if kept[n].exists()] == ["2", "3", "5"] and own.exists()

    [done] = reposts.view(f, page)["history"]
    assert (done["handle"], done["permalink"], done["credited"]) == ("owner", link, 0)
    change(board, "credit", item=ids["1"])
    assert reposts.view(f, page)["history"][0]["credited"]
    reposts.intake(f, page, "owner", media(1, media_url="1"), 9)
    assert not kept["1"].exists()  # the record alone stops a second go

    # Backups leave these out. After a restore, waiting ones are fetched again.
    copies = Backups(f.db, f.config.data_dir)
    name = copies.save()[0]
    saved = copies.folder / name / "files"
    assert not (saved / "reposts").exists() and (saved / "reels/REEL_1/reel.mp4").exists()
    copies.restore(name)
    assert publish.row(f.db, ids["3"])["state"] == "failed" and not kept["3"].exists()
    reposts.tidy(f)
    assert not publish.row(f.db, ids["3"])
    assert publish.row(f.db, ids["1"]) and publish.row(f.db, ids["2"])["state"] == "check"
    f.db.set_setting("stop_posting", False)
    change(board, "settings", enabled=True, weekly=7)
    reposts.intake(f, page, "owner", media(3, media_url="3"), 6)
    again = f.db.one("SELECT * FROM repost_items WHERE original='3'")
    assert again["stage"] == "ready" and reposts.path(f, again["id"]).exists()
