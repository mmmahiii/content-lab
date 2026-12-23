import random
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import feed, server
from content_lab_factory.reels.planner import PlanContext

KEY = "fake-youtube-key-1234567890"


def video(n, views=500_000, seconds="PT30S", channel=None, **extra):
    return {
        "id": f"video{n:04}",
        "snippet": {"channelId": channel or f"ch{n}", "channelTitle": f"Channel {n}"},
        "contentDetails": {"duration": seconds},
        "statistics": {"viewCount": str(views), "likeCount": "900", "commentCount": "80"},
        "status": {"madeForKids": False},
        **extra,
    }


class YouTube:
    def __init__(self, videos, followers=None):
        self.videos, self.followers, self.queries = videos, followers or {}, []

    def __call__(self, path, params, key):
        assert key == KEY
        if path == "search":
            self.queries.append(params["q"])
            return {"items": [{"id": {"videoId": v["id"]}} for v in self.videos]}
        ids = params["id"].split(",")
        if path == "videos":
            return {"items": [v for v in self.videos if v["id"] in ids]}
        return {
            "items": [
                {"id": c, "statistics": self.followers.get(c, {"subscriberCount": "1000"})}
                for c in ids
            ]
        }


def seen(**changes):
    return feed.Watched(
        **{
            "worth_learning": True,
            "topic": "lawnmowers",
            "hook_text": "this one bit me",
            "first_line": "",
            "hook_style": "story",
            "format": "vlog_clips",
            "first_frame": "a mower already smoking",
            "develops": "it gets louder until it stops",
            "ending": "cuts back to the smoke",
            "why_it_works": "trouble has already started",
            "lesson": "open after the thing has gone wrong",
            **changes,
        }
    )


def watcher(result=None):
    tokens = {"input": 3000, "output": 400, "thought": 0}
    return SimpleNamespace(watch=Mock(side_effect=lambda _: (result or seen(), tokens)))


@pytest.fixture
def live(factory, monkeypatch):
    factory.config.env.update(YOUTUBE_API_KEY=KEY, GEMINI_API_KEY="fake-gemini-key")
    monkeypatch.setattr(server, "factory", lambda: factory)
    tube = YouTube([video(n) for n in range(12)])
    monkeypatch.setattr(feed, "_youtube", tube)
    return tube


def scroll(factory, **kw):
    return feed.scroll_due(factory, watcher=kw.pop("watcher", None) or watcher(), **kw)


def test_only_videos_that_reached_strangers_are_kept(factory, live):
    live.videos = [
        video(1),
        video(2, views=99_999),
        video(3, seconds="PT3M"),
        video(4, channel="huge"),
        video(5, channel="hidden"),
        video(6, status={"madeForKids": True}),
        video(7, channel="ch1"),
        video(8, snippet={"channelId": "ch8", "defaultAudioLanguage": "hi"}),
    ]
    live.followers = {
        "huge": {"subscriberCount": "500000"},
        "hidden": {"subscriberCount": "5", "hiddenSubscriberCount": True},
    }
    found = feed.find(factory, KEY, "lawnmowers", "GB", datetime.now(UTC))
    assert [v["id"] for v in found] == ["video0001"]


def test_a_session_watches_random_topics_and_waits_its_turn(factory, live):
    now = datetime.now(UTC)
    w = watcher()
    assert scroll(factory, watcher=w, now=now, rng=random.Random(1)) == {"lawnmowers"}
    assert w.watch.call_count == feed.WATCH_PER_SESSION
    assert len(set(live.queries)) == feed.TOPICS_PER_SESSION
    row = factory.eyes.list()[0]
    assert row["source"] == "feed" and row["reading"]["first_frame"] == "a mower already smoking"
    assert not scroll(factory, watcher=w, now=now + timedelta(hours=2))
    assert w.watch.call_count == feed.WATCH_PER_SESSION
    scroll(factory, watcher=w, now=now + timedelta(hours=3))
    ids = [c.args[0] for c in w.watch.call_args_list]
    assert len(ids) == len(set(ids)) == 10  # never the same video twice
    first, second = set(live.queries[:3]), set(live.queries[3:])
    assert not {q for q in first & second if q != "cooking #shorts"}


def test_the_switch_the_pause_and_missing_keys_stop_it(factory, live):
    w = watcher()
    factory.db.set_setting(feed.SWITCH, False)
    scroll(factory, watcher=w)
    factory.db.set_setting(feed.SWITCH, True)
    factory.spend.set_paused(True)
    scroll(factory, watcher=w, force=True)
    factory.spend.set_paused(False)
    factory.config.env.pop("YOUTUBE_API_KEY")
    scroll(factory, watcher=w, force=True)
    w.watch.assert_not_called()


def test_a_day_never_costs_more_than_the_limit(factory, live):
    now = datetime.now(UTC)
    for n in range(40):
        live.videos = [video(n * 20 + i) for i in range(20)]
        scroll(factory, force=True, now=now + timedelta(minutes=n))
    assert 0.02 < factory.spend.learning_today() <= factory.spend.LEARNING_DAILY_GBP
    assert "budget" in feed.overview(factory)["error"]


def test_unwatchable_videos_are_not_paid_for_twice(factory, live):
    live.videos = [video(1), video(2)]
    broken = SimpleNamespace(watch=Mock(side_effect=RuntimeError(KEY)))
    scroll(factory, watcher=broken)
    view = feed.overview(factory)
    assert view["error"] and KEY not in str(view)
    scroll(factory, watcher=broken, force=True)
    assert broken.watch.call_count == 2


def test_links_and_numbers_are_forgotten_after_30_days(factory, live):
    scroll(factory)
    now = datetime.now(UTC) + timedelta(days=31)
    factory.db.set_setting(feed.SWITCH, False)
    feed.scroll_due(factory, now=now)
    for row in factory.eyes.list():
        assert not row["link"] and not row["reading"]["views"] and not row["reading"]["page_handle"]
        assert row["reading"]["lesson"]


def test_lessons_need_several_videos_and_reach_every_script(factory, live, monkeypatch):
    monkeypatch.setattr(type(factory.writer), "enabled", property(lambda self: True))
    answer = feed.Lessons(
        lessons=[
            {"lesson": "start mid-trouble", "example": "smoke first", "seen_in": [1, 2, 3, 99]},
            {"lesson": "say hello", "example": "one did", "seen_in": [1, 1, 1]},
        ]
    )
    monkeypatch.setattr(factory.writer, "structured", Mock(return_value=answer))
    scroll(factory)
    assert not feed.lessons(factory)  # five videos are too few to call anything a pattern
    scroll(factory, force=True)
    assert [(x["lesson"], x["seen_in"]) for x in feed.lessons(factory)] == [
        ("start mid-trouble", 3)
    ]
    assert feed.lessons(factory)[0]["platforms"] == ["youtube"]
    fixed = factory.eyes.fix(factory.eyes.list()[0]["id"], {"likes": "5"})["reading"]
    assert fixed["lesson"] and fixed["platform"] == "youtube" and fixed["likes"] == "5"
    others = factory.line._feed_openings(None, "REEL_9999")
    assert len(others) == 2 and others[0]["why"] == "open after the thing has gone wrong"
    assert not others[0]["hook"]  # no words to copy
    assert not factory.eyes.borrowed("x", niche="lawnmowers")
    ideas = PlanContext(feed_openings=others, feed_lessons=["start mid-trouble"]).ideas()
    assert "start mid-trouble" in ideas and "a mower already smoking" in ideas


def test_adverts_and_the_like_teach_nothing(factory, live):
    assert not scroll(factory, watcher=watcher(seen(worth_learning=False)))
    assert not factory.eyes.borrowed("x") and feed.overview(factory)["watched_total"] == 0


def test_the_request_gemini_gets(monkeypatch):
    client = Mock()
    client.interactions.create.return_value = SimpleNamespace(
        output_text=seen().model_dump_json(),
        usage=SimpleNamespace(total_input_tokens=9, total_output_tokens=8, total_thought_tokens=7),
    )
    result, tokens = feed.Watcher("k", client).watch("abc123")
    assert result.lesson and tokens == {"input": 9, "output": 8, "thought": 7}
    sent = client.interactions.create.call_args.kwargs
    assert sent["input"][0]["uri"] == "https://www.youtube.com/watch?v=abc123"
    # The SDK's own types accept the request as written.
    from google.genai._gaos.types.interactions.textresponseformat import TextResponseFormat
    from google.genai._gaos.types.interactions.videocontent import VideoContent

    assert VideoContent.model_validate(sent["input"][0]).resolution == "low"
    assert TextResponseFormat.model_validate(sent["response_format"]).schema_


def test_youtube_errors_are_plain_and_safe(monkeypatch):
    conn = Mock()
    conn.return_value.getresponse.return_value.read.return_value = (
        b'{"error":{"message":"' + KEY.encode() + b'","errors":[{"reason":"quotaExceeded"}]}}'
    )
    monkeypatch.setattr(feed.http.client, "HTTPSConnection", conn)
    with pytest.raises(feed.FeedError) as err:
        feed._youtube("search", {}, KEY)
    assert "tomorrow" in str(err.value) and KEY not in str(err.value)
    assert KEY not in conn.return_value.request.call_args.args[1]


def test_routes(factory, live, monkeypatch):
    monkeypatch.setattr(feed, "watcher_for", lambda _: watcher())
    api = TestClient(server.app)
    assert api.put("/feed", json={"on": False}).json()["on"] is False
    view = api.post("/feed/scroll").json()
    assert view["watched_total"] == 5 and view["recent"][0]["link"].startswith(
        "https://www.youtube.com/"
    )
    assert KEY not in str(view)
    assert api.get("/studio/learning").json()["cost"]["eyes"] > 0
