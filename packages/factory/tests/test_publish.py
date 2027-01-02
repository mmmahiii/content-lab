import json
import sqlite3
import subprocess
from contextlib import nullcontext
from http.client import HTTPConnection
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import delivery, own_results, post_video, publish, server
from content_lab_factory.backups import Backups
from content_lab_factory.db import now_iso
from content_lab_factory.reels import redo

TOKEN = "private-test-token" * 4
LINK = "https://www.instagram.com/reel/Done/"


def add(f, page, rid="R", state="approved", passed=True):
    f.db.execute(
        "INSERT INTO reels(id,page_id,status,created_at,updated_at,package_dir,qa) VALUES(?,?,?,?,?,'reels/R',?)",
        (rid, page, state, now_iso(), now_iso(), json.dumps({"postable": passed, "findings": []})),
    )


@pytest.fixture
def setup(factory, monkeypatch):
    f = factory
    page = f.pages.create("@sample")["id"]
    calls = []

    def read(path, params, token):
        assert token == TOKEN and TOKEN not in path + str(params)
        calls.append(path)
        if path.endswith("/me"):
            return {"username": "sample", "user_id": "123"}
        if path.endswith("/content_publishing_limit"):
            return {"data": [{"quota_usage": 1, "config": {"quota_total": 100}}]}
        if path.endswith("/456"):
            return {"status_code": "FINISHED"}
        if path.endswith("/789"):
            return {"permalink": LINK, "timestamp": now_iso()}
        pytest.fail(path)

    def write(path, fields, token):
        calls.append(path)
        if path.endswith("/media"):
            assert fields["is_ai_generated"] == fields["share_to_feed"] == "true"
            assert fields["media_type"] == "REELS"
            return {"id": "456"}
        assert fields == {"creation_id": "456"}
        assert (
            f.db.scalar("SELECT state FROM instagram_posts WHERE container_id='456'") == "sending"
        )
        return {"id": "789"}

    monkeypatch.setattr(publish, "PATIENCE", 0)
    monkeypatch.setattr(own_results, "_get", read)
    monkeypatch.setattr(publish, "post", write)
    monkeypatch.setattr(delivery, "command", lambda *a: pytest.fail("Unexpected Tailscale command"))
    monkeypatch.setattr(delivery, "expose", lambda *a: nullcontext("https://fake.invalid/video"))
    monkeypatch.setattr(post_video, "prepare", lambda path, c: nullcontext((path, 1200)))
    monkeypatch.setattr(server, "factory", lambda: f)
    own_results.connect(f, page, TOKEN)
    add(f, page)
    return f, page, calls


@pytest.mark.parametrize("kind", ["test", "now"])
def test_flow(setup, kind):
    f, page, calls = setup
    api = TestClient(server.app)
    response = api.post(
        "/posting/reels/R", json={"page": page, "kind": kind, "caption": "My caption"}
    )
    assert response.status_code == 200 and TOKEN not in response.text
    with pytest.raises(sqlite3.IntegrityError):
        publish.insert(f.line, f.line.require("R"), page, kind, "duplicate")
    publish.tick(f)
    publish.tick(f)
    assert calls.count("123/media") == 1
    assert calls.count("123/media_publish") == int(kind == "now")
    job = publish.row(f.db, "R")
    assert job["caption"] == "My caption"
    assert job["state"] == ("posted" if kind == "now" else "tested")
    assert f.line.require("R")["post_url"] == (LINK if kind == "now" else None)


@pytest.mark.parametrize(
    "state,container,media,expected",
    [
        ("fetching", None, None, "retry"),
        ("fetching", "456", None, "posted"),
        ("sending", "456", None, "check"),
        ("sending", "456", "789", "posted"),
    ],
)
def test_restart(setup, state, container, media, expected):
    f, page, calls = setup
    publish.action(f, "R", page, "now", "")
    publish.update(f.db, "R", attempts=1, state=state, container_id=container, media_id=media)
    publish.tick(f)
    publish.tick(f)
    assert publish.row(f.db, "R")["state"] == expected
    assert calls.count("123/media_publish") == int(state == "fetching" and bool(container))
    if expected == "check":
        with pytest.raises(publish.PostingError):
            publish.action(f, "R", page, "now", "")


def test_timeout_after_send(setup, monkeypatch):
    f, page, calls = setup
    publish.action(f, "R", page, "now", "")
    post = publish.post

    def timeout(path, *args):
        value = post(path, *args)
        if path.endswith("publish"):
            raise TimeoutError(TOKEN)
        return value

    monkeypatch.setattr(publish, "post", timeout)
    publish.tick(f)
    publish.tick(f)
    assert calls.count("123/media_publish") == 1
    assert publish.row(f.db, "R")["state"] == "check"
    assert TOKEN not in str(publish.overview(f, page, "R"))


def test_retry_limit(setup, monkeypatch):
    f, page, calls = setup
    publish.action(f, "R", page, "now", "")
    monkeypatch.setattr(publish, "status", lambda *_: "ERROR")
    waits = []
    for _ in range(5):
        publish.tick(f)
        job = publish.row(f.db, "R")
        if job["state"] == "retry":
            waits.append(job["retry_at"])
            publish.update(f.db, "R", retry_at=now_iso())
    assert len(set(waits)) == 3 and waits == sorted(waits)
    assert calls.count("123/media") == 4 and "123/media_publish" not in calls


@pytest.mark.parametrize("switch", ["stop", "page"])
def test_stops_before_publish(setup, monkeypatch, switch):
    f, page, calls = setup
    publish.action(f, "R", page, "now", "")

    def done(*args):
        if switch == "stop":
            f.db.set_setting("stop_posting", True)
        else:
            f.pages.update(page, status="paused")
        return "FINISHED"

    monkeypatch.setattr(publish, "status", done)
    publish.tick(f)
    assert "123/media_publish" not in calls
    assert publish.row(f.db, "R")["state"] == "failed"


def test_restore_and_spending_pause(setup):
    f, page, calls = setup
    f.spend.set_paused(True)
    publish.action(f, "R", page, "now", "")
    b = Backups(f.db, f.config.data_dir)
    name = b.save()[0]
    publish.tick(f)
    b.restore(name)
    assert f.db.get_setting("stop_posting")
    f.db.set_setting("stop_posting", False)
    publish.tick(f)
    assert calls.count("123/media_publish") == 1
    assert f.line.require("R")["post_url"] == LINK


def test_old_approvals_missed_slots_and_undo(setup):
    f, page, calls = setup
    publish.configure(f, page, "approve", publish.DEFAULT, False)
    publish.tick(f)
    assert not publish.row(f.db, "R")
    for rid in ("A", "B", "C", "D"):
        add(f, page, rid, "ready")
        f.line.set_status(rid, "approved")
    f.line.set_status("D", "killed")
    f.line.set_status("C", "ready")
    assert f.db.scalar("SELECT count(distinct scheduled) FROM instagram_posts") == 2
    f.db.execute("UPDATE instagram_posts SET scheduled='2000-01-01'")
    publish.tick(f)
    publish.tick(f)
    assert calls.count("123/media_publish") == 1
    assert f.db.scalar("SELECT count(*) FROM instagram_posts WHERE scheduled>?", (now_iso(),)) == 1


def test_redo(setup):
    f, page, _ = setup
    f.db.set_setting("reel_brief:R", {"kind": "animation"})
    f.db.execute("UPDATE pages SET dna_status='approved' WHERE id=?", (page,))
    publish.action(f, "R", page, "now", "")
    redo.redo(f.line, ["R"], run=False)
    assert not publish.row(f.db, "R")


def _goes(f, page, **status):
    """A, and B and C both made again from it: the same words, and pictures that look the same."""

    plan = json.dumps({"beats": [{"say": "Friday is the day", "text": ""}]})
    for rid, state in status.items():
        add(f, page, rid, state)
        f.db.execute("UPDATE reels SET plan=?, qa=? WHERE id=?", (plan, json.dumps({"findings": [], "frames": {"signature": [5]}}), rid))
        if rid != "A":
            f.db.set_setting("redo_of:" + rid, "A")


def test_an_earlier_go_that_never_went_out_holds_nothing_back(setup):
    f, page, _ = setup
    _goes(f, page, A="ready", B="ready", C="rendering")
    assert publish.family(f.db, "C") == {"A", "B"} and publish.family(f.db, "R") == set()
    assert f.line._recent_frames(page, "C") == [[]]  # only R, which has nothing to do with it
    f.db.execute("UPDATE reels SET status='posted' WHERE id='B'")
    assert [5] in f.line._recent_frames(page, "C")


def test_the_same_reel_goes_out_once(setup):
    f, page, _ = setup
    publish.configure(f, page, "approve", publish.DEFAULT, False)
    _goes(f, page, A="ready", B="ready", C="ready")
    f.line.set_status("B", "approved")
    with pytest.raises(redo.ReelError, match="same reel as B"):
        f.line.set_status("C", "approved")
    f.line.set_status("B", "ready")  # taken off again
    f.line.set_status("C", "approved")
    f.db.execute("UPDATE reels SET status='approved' WHERE id='B'")
    with pytest.raises(publish.PostingError, match="same reel as C"):
        publish.action(f, "B", page, "now", "")
    # Made again with a new script it is another reel.
    f.db.execute("UPDATE reels SET plan=? WHERE id='A'", (json.dumps({"beats": [{"say": "Something else"}]}),))
    f.line.set_status("A", "approved")


def test_only_new_clean_reels(setup):
    f, page, _ = setup
    add(f, page, "old", "ready")
    with pytest.raises(publish.PostingError):
        publish.configure(f, page, "auto", publish.DEFAULT, False)
    publish.configure(f, page, "auto", publish.DEFAULT, True)
    add(f, page, "fresh", "ready")
    add(f, page, "bad", "ready", False)
    add(f, None, "other", "ready")
    publish.tick(f)
    assert f.db.all("SELECT reel_id FROM instagram_posts") == [{"reel_id": "fresh"}]


def test_test_pages_and_moves(setup):
    f, page, _ = setup
    add(f, None, "other")
    with pytest.raises(publish.PostingError):
        publish.action(f, "other", page, "now", "")
    publish.action(f, "other", page, "now", "", True)
    assert f.line.require("other")["page_id"] == page
    f.db.set_setting("test_page:" + page, True)
    with pytest.raises(publish.PostingError):
        publish.action(f, "R", page, "now", "")


def test_token_header(monkeypatch):
    conn = Mock()
    conn.getresponse.return_value.read.return_value = b'{"id":"1"}'
    monkeypatch.setattr(publish.http.client, "HTTPSConnection", lambda *a, **k: conn)
    publish.post("123/media", {"caption": "hello"}, TOKEN)
    _, path, body, headers = conn.request.call_args.args
    assert TOKEN not in path + body and headers["Authorization"] == "Bearer " + TOKEN


def test_origin_and_funnel(factory, tmp_path, monkeypatch):
    video = tmp_path / "x.mp4"
    video.write_bytes(b"abcdef")
    with delivery.origin(video) as (target, route):
        conn = HTTPConnection(target.split("//")[1])
        for method, url, headers, code, body in [
            ("GET", "/", {}, 404, None),
            ("HEAD", route, {}, 200, b""),
            ("GET", route, {"Range": "bytes=2-3"}, 206, b"cd"),
            ("GET", route, {"Range": "bytes=-2"}, 206, b"ef"),
            ("GET", route, {}, 200, b"abcdef"),
        ]:
            conn.request(method, url, headers=headers)
            res = conn.getresponse()
            assert res.status == code
            content = res.read()
            if body is not None:
                assert content == body
    host = "laptop.test.ts.net:8443"
    current = {
        "TCP": {"443": {"HTTPS": True}},
        "Web": {"laptop.test.ts.net:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:3000"}}}},
    }

    def fake(*args):
        if args == ("serve", "status", "--json"):
            return json.dumps(current)
        if args == ("funnel", "--https=8443", "off"):
            del current["Web"][host]
            return ""
        assert args[:3] == ("funnel", "--bg", "--https=8443")
        assert args[3].split(":")[-1] not in ("3000", "8000")
        current["Web"][host] = {"Handlers": {"/": {"Proxy": args[3]}}}
        current["AllowFunnel"] = {host: True}

    monkeypatch.setattr(delivery, "command", fake)
    with pytest.raises(TimeoutError), delivery.expose(factory.db, video) as url:
        assert url.startswith("https://" + host + "/")
        raise TimeoutError
    assert list(current["Web"]) == ["laptop.test.ts.net:443"]
    fake("funnel", "--bg", "--https=8443", target)
    factory.db.set_setting("video_funnel", [8443, target])
    delivery.cleanup(factory.db)
    assert host not in current["Web"]


def test_video_repaired(config, tmp_path):
    path = tmp_path / "bad.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=s=64x64:r=10:d=4",
            "-c:v",
            "mpeg4",
            str(path),
        ],
        check=True,
    )
    before = path.read_bytes()
    with post_video.prepare(path, config) as (fixed, offset):
        assert fixed != path and post_video.inspect(fixed, config)[0]
        assert offset == 400
    assert not fixed.exists() and path.read_bytes() == before


@pytest.mark.parametrize("stage", ["quota", "create", "poll", "link"])
def test_transport_timeouts(setup, monkeypatch, stage):
    f, page, calls = setup
    publish.action(f, "R", page, "now", "")
    original_get = own_results._get
    original_post = publish.post
    failed = False

    def once(path):
        nonlocal failed
        if not failed and path.endswith(
            {
                "quota": "/content_publishing_limit",
                "create": "/media",
                "poll": "/456",
                "link": "/789",
            }[stage]
        ):
            failed = True
            raise TimeoutError(TOKEN)

    def read(path, *args):
        once(path)
        return original_get(path, *args)

    def write(path, *args):
        result = original_post(path, *args)
        once(path)
        return result

    monkeypatch.setattr(own_results, "_get", read)
    monkeypatch.setattr(publish, "post", write)
    publish.tick(f)
    if publish.row(f.db, "R")["state"] == "retry":
        publish.update(f.db, "R", retry_at=now_iso())
    publish.tick(f)
    assert failed and calls.count("123/media_publish") == 1
    assert publish.row(f.db, "R")["state"] == "posted"
    assert TOKEN not in str(publish.overview(f, page, "R"))


def test_rename_requires_confirmation(factory, monkeypatch):
    f = factory
    monkeypatch.setattr(server, "factory", lambda: f)
    monkeypatch.setattr(
        own_results, "_get", lambda *args: {"username": "right.name", "user_id": "123", "data": []}
    )
    api = TestClient(server.app)
    page = f.pages.create("@draft")["id"]
    path = "/instagram/pages/" + page
    assert api.put(path, json={"token": TOKEN}).json() == {"offer": "@right.name"}
    assert f.pages.require(page)["handle"] == "@draft"
    data = api.put(path, json={"token": TOKEN, "rename": "@right.name"}).json()
    assert f.pages.require(page)["handle"] == "@right.name"
    assert not next(p for p in data["pages"] if p["page_id"] == page)["can_post"]
    assert TOKEN not in str(data)


def test_caption():
    text = publish.caption(
        {
            "captions": ["雪" * 2400 + " #one", "second"],
            "hashtags": ["two", "three", "four", "five", "six"],
        }
    )
    assert len(text) == 2200 and text.endswith("#one #two #three #four #five")
    assert "second" not in text


def test_approval_link(monkeypatch):
    link = "https://login.tailscale.com/f/funnel?node=example"
    monkeypatch.setattr(
        delivery.subprocess,
        "run",
        Mock(side_effect=subprocess.TimeoutExpired("fake", 25, stderr=link.encode())),
    )
    with pytest.raises(delivery.DeliveryError) as error:
        delivery.command("funnel")
    assert link in str(error.value)


def test_manual_post_replaces_queue(setup):
    f, page, calls = setup
    publish.action(f, "R", page, "now", "")
    f.pilot.mark_posted("R", post_url=LINK)
    publish.tick(f)
    assert publish.row(f.db, "R")["state"] == "posted"
    assert "123/media" not in calls


def test_one_address_stays_open_until_instagram_can_reach_it(setup, monkeypatch):
    f, page, _ = setup
    opened = Mock(side_effect=lambda *a: nullcontext("https://fake.invalid/video"))
    answers = iter([{"error": {"code": 9004}}, {"id": "456"}, {"id": "456"}])
    states = iter(["ERROR", "FINISHED"])
    post = publish.post
    monkeypatch.setattr(delivery, "expose", opened)
    monkeypatch.setattr(publish, "PATIENCE", 720)
    monkeypatch.setattr(publish.time, "sleep", lambda _: None)
    monkeypatch.setattr(publish, "status", lambda *_: next(states))
    monkeypatch.setattr(
        publish, "post", lambda p, *a: next(answers) if p.endswith("/media") else post(p, *a)
    )
    publish.action(f, "R", page, "now", "")
    publish.tick(f)
    assert opened.call_count == 1
    assert publish.row(f.db, "R")["state"] == "posted"


def test_refused_connection_stops_at_once(setup, monkeypatch):
    f, page, _ = setup
    monkeypatch.setattr(publish, "post", lambda *a: {"error": {"code": 10, "message": TOKEN}})
    publish.action(f, "R", page, "now", "")
    publish.tick(f)
    job = publish.row(f.db, "R")
    assert job["state"] == "failed" and "Reconnect" in job["error"] and TOKEN not in job["error"]


def test_interrupted_before_publishing_tries_again(setup, monkeypatch):
    f, page, calls = setup
    publish.action(f, "R", page, "now", "")
    publish.update(f.db, "R", attempts=1, state="fetching", container_id="456")
    monkeypatch.setattr(publish, "status", Mock(side_effect=TimeoutError))
    publish.tick(f)
    assert publish.row(f.db, "R")["state"] == "retry"
    assert "123/media_publish" not in calls


def test_a_checked_reel_can_be_posted_again(setup):
    f, page, _ = setup
    publish.action(f, "R", page, "now", "")
    with pytest.raises(publish.PostingError):
        publish.action(f, "R", page, "notposted", "")
    publish.update(f.db, "R", state="check", media_id="789")
    with pytest.raises(publish.PostingError):
        publish.action(f, "R", page, "notposted", "")
    publish.update(f.db, "R", media_id=None)
    publish.action(f, "R", page, "notposted", "")
    publish.action(f, "R", page, "now", "")
    publish.tick(f)
    assert publish.row(f.db, "R")["state"] == "posted"


def test_late_reels_on_two_pages_both_go_out(setup):
    f, page, _ = setup
    publish.configure(f, page, "approve", publish.DEFAULT, False)
    publish.action(f, "R", page, "slot", "")
    f.db.execute("UPDATE instagram_posts SET scheduled='2000-01-01'")
    other = f.pages.create("@second")["id"]
    f.db.execute(
        "INSERT INTO instagram_posts(reel_id,page_id,kind,scheduled,caption,state)"
        " VALUES('X',?,'slot','2000-01-01','','queued')",
        (other,),
    )
    add(f, other, "X")
    f.db.set_setting("own_results:" + other, {"can_post": True, "username": "second"})
    publish.PageTokens(f.config.data_dir).save(other, TOKEN)
    f.db.set_setting("posting:" + other, {"mode": "approve", "slots": publish.DEFAULT})
    publish.tick(f)
    states = f.db.all("SELECT state, scheduled FROM instagram_posts ORDER BY reel_id")
    assert [s["state"] for s in states] == ["posted", "queued"]
    assert states[1]["scheduled"] == "2000-01-01"


def test_a_token_that_cannot_publish_is_told_apart(factory, monkeypatch):
    def read(path, params, token):
        if path.endswith("/me"):
            return {"username": "sample", "user_id": "123"}
        return {"error": {"code": 10}}

    monkeypatch.setattr(own_results, "_get", read)
    page = factory.pages.create("@sample")["id"]
    own_results.connect(factory, page, TOKEN)
    assert not publish.connected(factory, page)
    assert own_results.overview(factory)["pages"][-1]["connected"]


def test_a_long_caption_keeps_its_sources():
    end = "\nSources: Quran 94:5-6"
    text = publish.caption({"captions": ["word " * 600 + end], "hashtags": ["faith"]})
    assert len(text) <= 2200 and text.endswith(end + "\n\n#faith")


@pytest.mark.parametrize("revoke", [True, False])
@pytest.mark.parametrize("credit", [False, True])
def test_repost_delivery(setup, monkeypatch, revoke, credit):
    from content_lab_factory import instagram, reposts

    f, page, calls = setup

    publish.configure(f, page, "approve", publish.DEFAULT, False)
    for cmd in [
        reposts.Change(action="settings", enabled=True, weekly=1),
        reposts.Change(action="add", handle="owner"),
        reposts.Change(action="confirm", notes={"owner": ""}),
    ]:
        reposts.change(f, page, cmd)
    monkeypatch.setattr(
        instagram,
        "_download",
        lambda url, path, limit: path.write_bytes(b"0000ftyp" + url.encode()),
    )

    def add_video(n):
        reposts.intake(
            f,
            page,
            "owner",
            {
                "id": str(n),
                "media_url": str(n),
                "permalink": f"https://www.instagram.com/reel/{n}/",
            },
            8,
        )
        reposts.enqueue(f, page)

    add_video(1)
    if not credit:
        reposts.change(f, page, reposts.Change(action="add_credit", handle="owner", enabled=False))
    rid = f.db.scalar("SELECT reel_id FROM instagram_posts WHERE kind='repost'")
    publish.update(f.db, rid, scheduled=now_iso())
    original = publish.post

    def write(path, fields, token):
        if path.endswith("/media"):
            assert "is_ai_generated" not in fields
            if credit:
                assert fields["caption"].endswith("Credit: @owner")
            else:
                assert "owner" not in fields["caption"]
            if revoke:
                reposts.change(f, page, reposts.Change(action="revoke", handle="owner"))
            return {"id": "456"}
        return original(path, fields, token)

    monkeypatch.setattr(publish, "post", write)
    publish.tick(f)
    publish.tick(f)
    assert calls.count("123/media_publish") == int(not revoke)
    if revoke:
        assert not publish.row(f.db, rid)
        return
    data = reposts.view(f, page)
    if credit:
        assert not data["items"] and data["history"][0]["credited"]
    else:
        assert data["credits"] == 1 and data["items"][0]["permalink"] == LINK
        reposts.change(f, page, reposts.Change(action="credit", item=rid))
    assert not reposts.view(f, page)["credits"]
    add_video(1)
    add_video(2)
    assert f.db.scalar("SELECT count(*) FROM instagram_posts WHERE kind='repost'") == 1
