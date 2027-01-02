import subprocess
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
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
    monkeypatch.setattr(
        reposts.public_video,
        "download",
        Mock(side_effect=reposts.public_video.Unavailable(reposts.NO_FILE)),
    )
    monkeypatch.setattr(reposts.public_video, "PAUSE", 0)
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


@pytest.mark.parametrize("written", ["A moment of calm.", "Allah says be patient.", None])
def test_scripture_from_a_confirmed_page_is_reposted(board, monkeypatch, written):
    f, page, _ = board
    setup(board)
    f.db.set_setting("page_niche:" + page, "islam")
    watcher = Mock()
    watcher.ask.return_value = (
        reposts.Caption(caption=written or ""),
        {"input": 1000, "output": 50, "thought": 0},
    )
    monkeypatch.setattr(reposts.feed, "watcher_for", lambda f: watcher if written else None)
    post = media(7, caption="Quran 94:5 #patience", media_url="file")
    reposts.intake(f, page, "owner", post, 3)
    # Left out under the old rule: tried again.
    f.db.execute("UPDATE repost_items SET stage='skipped',reason=?", (reposts.LOOK,))
    reposts.intake(f, page, "owner", post, 3)
    reposts.enqueue(f, page)
    data = reposts.view(f, page)
    assert bool(data["cost"]) == bool(written)
    [item] = data["items"]
    assert publish.row(f.db, item["id"])["state"] == "queued"
    # Nothing religious is said in the page's own words, and nobody is asked to rate a verse.
    assert not reposts.SCRIPTURE.search(item["caption"]) and "?" not in item["caption"]
    assert (item["caption"] == written) == (written == "A moment of calm.")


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
    assert reposts.view(f, page)["items"][0]["reason"] == reposts.NO_FETCH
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
    f.db.set_setting("stop_posting", True)
    assert refused()
    f.db.set_setting("stop_posting", None)
    monkeypatch.setattr(publish, "connected", lambda *a: False)
    assert refused() and not publish.row(f.db, rid)
    monkeypatch.setattr(publish, "connected", lambda *a: True)
    # Works with automatic reposts and scheduled posting off, and stays when they are switched off.
    publish.configure(f, page, "off", publish.DEFAULT, False)
    change(board, "settings", enabled=False)
    change(board, "now", item=rid)
    change(board, "settings", enabled=False)
    job = publish.row(f.db, rid)
    assert job["kind"] == "repost" and job["scheduled"] <= datetime.now(UTC).isoformat()
    assert reposts.can_send(f, job)
    assert refused()
    # An older late post and a busy worker don't push it back to a normal time.
    publish.configure(f, page, "approve", publish.DEFAULT, False)
    change(board, "settings", enabled=True, weekly=1)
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
    # The weekly limit still holds the automatic ones, and permission holds both.
    assert not reposts.can_send(f, {"page_id": page, "reel_id": "older"})
    change(board, "revoke", handle="owner")
    assert refused("older") and not publish.row(f.db, "older")


def test_repost_one_now(board, monkeypatch):
    f, page, api = board
    press = lambda: api.post("/reposts/" + page, json={"action": "one"})  # noqa: E731
    assert press().status_code == 422  # no page has said yes
    change(board, "add", handle="owner")
    change(board, "confirm", notes={"owner": "Yes"})
    monkeypatch.setattr(reposts, "connected", lambda f: True)
    monkeypatch.setattr(instagram, "account_id", lambda f: "1")
    f.config.env["INSTAGRAM_ACCESS_TOKEN"] = "x"
    posts = [media(n, media_url="file") for n in range(1, 13)]
    posts[2].update(view_count=5000, like_count=900, comments_count=90)
    find = Mock(return_value=posts)
    monkeypatch.setattr(instagram, "discover", find)
    # The day's own search is done, so only the button can look.
    f.db.execute("UPDATE repost_sources SET last_day=?,search_status='done'", (reposts.today(f),))
    # Paused after the press: nothing is looked up, and nothing goes out later by surprise.
    assert press().json()["one"]["looking"]
    f.db.set_setting("stop_posting", True)
    reposts.check_due(f)
    f.db.set_setting("stop_posting", None)
    reposts.check_due(f)
    find.assert_not_called()
    assert "paused" in reposts.view(f, page)["one"]["message"]
    # Nothing waiting: it looks, then sends the standout, with automatic reposts off.
    assert press().json()["one"]["looking"]
    reposts.check_due(f)
    job = f.db.one("SELECT * FROM instagram_posts")
    assert job["state"] == "retry" and reposts.can_send(f, job)
    assert f.db.scalar("SELECT original FROM repost_items") == "3"
    assert press().status_code == 422  # one is already on its way
    # Posted, video deleted: the same reel is never picked again.
    now = datetime.now(UTC).isoformat()
    publish.update(f.db, job["reel_id"], state="posted", posted_at=now, permalink="x")
    press()
    reposts.check_due(f)
    assert not reposts.path(f, job["reel_id"]).exists()
    assert f.db.scalar("SELECT count(*) FROM instagram_posts") == 1
    one = reposts.view(f, page)["one"]
    assert not one["looking"] and one["message"].startswith("Nothing left")
    # One already waiting goes straight out, without looking.
    find.reset_mock()
    instagram._download.side_effect = lambda url, p, limit: p.write_bytes(VIDEO + b"2")
    reposts.intake(f, page, "owner", media(50, media_url="file"), 4, demand=True)
    assert not press().json()["one"]["looking"]
    find.assert_not_called()
    assert f.db.scalar("SELECT count(*) FROM instagram_posts WHERE state='retry'") == 1


def test_old_rule_leftovers_come_back_without_posting(board, monkeypatch):
    f, page, _ = board
    setup(board)
    for n, reason in ((1, reposts.LOOK), (2, reposts.SHARED), (3, "You chose not to post this.")):
        reposts.intake(f, page, "owner", media(n), n + 3)
        f.db.execute("UPDATE repost_items SET reason=? WHERE original=?", (reason, str(n)))
    change(board, "settings", enabled=False)
    monkeypatch.setattr(reposts, "connected", lambda f: True)
    monkeypatch.setattr(instagram, "account_id", lambda f: "1")
    monkeypatch.setattr(reposts, "review", Mock(side_effect=AssertionError))
    f.config.env["INSTAGRAM_ACCESS_TOKEN"] = "x"
    find = Mock(return_value=[media(n, media_url="file") for n in (1, 2, 3)])
    monkeypatch.setattr(instagram, "discover", find)
    reposts.check_due(f)
    reposts.check_due(f)
    rows = f.db.all("SELECT stage,multiple,caption FROM repost_items ORDER BY original")
    assert [(r["stage"], r["multiple"]) for r in rows] == [
        ("ready", 4),
        ("ready", 5),
        ("skipped", 6),
    ]
    assert rows[0]["caption"] and find.call_count == 1
    assert not f.db.scalar("SELECT count(*) FROM instagram_posts")


def test_same_video_uploaded_again(board, tmp_path):
    f, page, _ = board
    ffmpeg = [f.config.ffmpeg_bin, "-v", "error", "-y"]

    def clip(name, source, *extra):
        out = tmp_path / name
        subprocess.run([*ffmpeg, "-f", "lavfi", "-i", source, *extra, str(out)], check=True)
        return out

    first = clip("a.mp4", "mandelbrot=s=360x640:r=10", "-t", "8")
    other = clip("b.mp4", "life=s=360x640:r=10:seed=3:mold=10", "-t", "8")
    again = tmp_path / "c.mp4"  # smaller, rougher, as another upload would be
    subprocess.run(
        [*ffmpeg, "-i", str(first), "-vf", "scale=240:-2", "-crf", "36", str(again)], check=True
    )
    a, b, c = (reposts.looks(f, v) for v in (first, other, again))
    assert reposts.same_video(a, c) and not reposts.same_video(a, b)
    assert not reposts.same_video("", "")
    setup(board)
    for n, video in ((1, first), (2, again), (3, other)):
        instagram._download.side_effect = lambda url, p, limit, v=video: p.write_bytes(
            v.read_bytes()
        )
        reposts.intake(f, page, "owner", media(n, media_url="file"), 5)
        if n == 1:
            reposts.enqueue(f, page)
    rows = f.db.all("SELECT stage,reason FROM repost_items ORDER BY original")
    assert [r["stage"] for r in rows] == ["ready", "skipped", "ready"]
    assert rows[1]["reason"] == reposts.TWICE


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


def discover_stub(board, monkeypatch, posts):
    f, _, _ = board
    monkeypatch.setitem(f.config.env, "INSTAGRAM_ACCESS_TOKEN", "fake")
    f.db.set_setting(instagram.ACCOUNT_SETTING, "123")
    lookup = Mock(return_value=posts)
    monkeypatch.setattr(instagram, "discover", lookup)
    return lookup


def test_confirm_and_search_without_posting(board, monkeypatch):
    f, page, api = board
    change(board, "add", handle="owner")
    normal = [media(i) for i in range(40)]
    lookup = discover_stub(
        board,
        monkeypatch,
        [
            *normal,
            media(50, view_count=900, media_url="file"),
            media(51, 1),
            media(52, 91),
            media(53, 70),
        ],
    )
    assert (
        change(board, "confirm", notes={"owner": "yes"})["sources"][0]["search_status"]
        == "searching"
    )
    reposts.check_due(f)
    data = reposts.view(f, page)
    [s] = data["sources"]
    assert not data["enabled"] and not data["cost"]
    assert s["search_status"] == "done" and s["searched_at"]
    assert (s["checked"], s["standouts"], s["ready"]) == (44, 1, 1)
    assert sorted(s["left_out"].values()) == [1, 1, 1, 40]
    assert data["chosen"] == data["items"][0]["id"]
    assert not f.db.scalar("SELECT count(*) FROM instagram_posts")
    reposts.public_video.download.assert_not_called()
    lookup.return_value = normal
    change(board, "search", handle="owner")
    reposts.check_due(f)
    [s] = reposts.view(f, page)["sources"]
    assert s["checked"] == 40 and not s["standouts"] and sum(s["left_out"].values()) == 40
    assert not f.db.scalar("SELECT count(*) FROM instagram_posts")
    lookup.side_effect = instagram.DiscoveryError("Meta's daily limit was reached.")
    change(board, "search", handle="owner")
    reposts.check_due(f)
    assert reposts.view(f, page)["sources"][0]["search_status"] == "failed"
    assert (
        api.post("/reposts/" + page, json={"action": "search", "handle": "owner"}).status_code
        == 422
    )
    assert lookup.call_count == 3


def test_search_waits_for_a_pause_to_end(board, monkeypatch):
    f, page, _ = board
    change(board, "add", handle="owner")
    lookup = discover_stub(board, monkeypatch, [media(1)])
    change(board, "confirm", notes={"owner": "yes"})
    f.db.set_setting("stop_posting", True)
    reposts.check_due(f)
    reposts.check_due(f)
    [s] = reposts.view(f, page)["sources"]
    assert s["search_status"] == "failed" and "paused" in s["error"]
    lookup.assert_not_called()
    f.db.set_setting("stop_posting", None)
    reposts.check_due(f)
    assert reposts.view(f, page)["sources"][0]["search_status"] == "done"
    reposts.check_due(f)
    lookup.assert_called_once()


def test_public_retry_duplicate_and_permission(board, monkeypatch, tmp_path):
    f, page, _ = board
    change(board, "add", handle="owner")
    post = media(88)
    reposts.intake(f, page, "owner", post, 5)
    download = reposts.public_video.download
    download.assert_not_called()
    change(board, "confirm", notes={"owner": "yes"})
    reposts.intake(f, page, "owner", post, 5, fallback=False)
    assert f.db.scalar("SELECT reason FROM repost_items") == reposts.NO_FILE
    clip = tmp_path / "standin.mp4"
    subprocess.run(
        [
            f.config.ffmpeg_bin,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=180x320:r=30:d=4",
            "-f",
            "lavfi",
            "-i",
            "sine=d=4",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(clip),
        ],
        check=True,
    )
    download.side_effect = lambda link, path: path.write_bytes(clip.read_bytes())
    discover_stub(board, monkeypatch, [post])
    reposts.check_due(f)
    [item] = reposts.view(f, page)["items"]
    assert item["route"] == "public" and item["stage"] == "ready"
    assert download.call_args.args[0] == post["permalink"]
    assert not f.db.scalar("SELECT count(*) FROM instagram_posts")
    change(board, "one")
    reposts.intake(f, page, "owner", media(89), 4)
    assert f.db.scalar("SELECT reason FROM repost_items WHERE original='89'") == reposts.TWICE
    change(board, "revoke", handle="owner")
    reposts.intake(f, page, "owner", media(90), 6)
    assert download.call_count == 2


@pytest.mark.parametrize("error", ["HTTP Error 429", "login required", "403 Forbidden"])
def test_public_stop_and_next_best(board, monkeypatch, error):
    f, page, _ = board
    setup(board)
    change(board, "settings", enabled=False)
    download = reposts.public_video.download
    download.side_effect = RuntimeError(error)
    discover_stub(
        board,
        monkeypatch,
        [
            *(media(i) for i in range(20)),
            media(40, view_count=2000),
            media(41, view_count=1500),
            media(42, view_count=1000, media_url="file"),
        ],
    )
    reposts.check_due(f)
    data = reposts.view(f, page)
    assert data["sources"][0]["left_out"][reposts.public_video.STOP] == 2
    assert data["chosen"] == f.db.scalar("SELECT id FROM repost_items WHERE original='42'")
    download.assert_called_once()


def test_public_broken_and_daily_cap(board, monkeypatch):
    f, page, _ = board
    setup(board)
    public = reposts.public_video
    public.download.side_effect = lambda link, path: path.write_bytes(VIDEO)
    sleep = Mock()
    monkeypatch.setattr(public, "PAUSE", 10)
    # Only this module's clock: ffmpeg's own waiting uses time.sleep too.
    monkeypatch.setattr(public, "time", SimpleNamespace(time=time.time, sleep=sleep))
    for n in range(4):
        reposts.intake(f, page, "owner", media(n), 4)
    assert sleep.call_count == 2 and public.download.call_count == 3
    assert f.db.scalar("SELECT count(*) FROM repost_items WHERE reason=?", (public.INVALID,)) == 3
    assert f.db.scalar("SELECT reason FROM repost_items WHERE original='3'") == public.LIMIT
    assert not reposts.best_waiting(f, page)


@pytest.mark.parametrize("action", ["now", "one"])
def test_credit_while_waiting(board, action):
    f, page, _ = board
    setup(board)
    reposts.intake(f, page, "owner", media(9, media_url="file"), 4)
    [item] = reposts.view(f, page)["items"]
    credit = "Credit: @owner"
    assert item["final_caption"] == item["caption"] + "\n\n" + credit
    rid = item["id"]
    reposts.enqueue(f, page)
    f.db.execute("UPDATE repost_items SET caption=?", ("a" * 3000 + "\n" + credit,))
    off = change(board, "add_credit", handle="owner", enabled=False)
    assert off["items"][0]["final_caption"] == "a" * 2200
    on = change(board, "add_credit", handle="owner", enabled=True)
    text = on["items"][0]["final_caption"]
    assert len(text) == 2200 and text.endswith(credit) and text.count(credit) == 1
    change(board, action, item=rid)
    assert publish.row(f.db, rid)["state"] == "retry"
    assert reposts.view(f, page)["items"][0]["final_caption"] == text
