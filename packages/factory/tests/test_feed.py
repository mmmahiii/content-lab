import json
import random
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import feed, hunches, scrollers, server, winners
from content_lab_factory.db import dumps
from content_lab_factory.eyes import weight
from content_lab_factory.providers.llm import WriterUnavailable
from content_lab_factory.reels.planner import PlanContext
from content_lab_factory.spend import SpendBlocked
from content_lab_factory.studio import islam_page
from content_lab_factory.studio.hookdrop import HookDrop
from content_lab_factory.studio.routes import studio

KEY = "fake-youtube-key-1234567890"


def video(n, views=500_000, seconds="PT30S", channel=None, **extra):
    return {
        "id": f"video{n:04}",
        "snippet": {
            "channelId": channel or f"ch{n}",
            "channelTitle": f"Channel {n}",
            "title": f"Title {n}",
        },
        "contentDetails": {"duration": seconds},
        "statistics": {"viewCount": str(views), "likeCount": "900", "commentCount": "80"},
        "status": {"madeForKids": False},
        **extra,
    }


class YouTube:
    def __init__(self, videos, followers=None):
        self.videos, self.followers, self.queries = videos, followers or {}, []
        self.uploads = []

    def __call__(self, path, params, key):
        assert key == KEY
        if path == "search":
            self.queries.append(params["q"])
            return {"items": [{"id": {"videoId": v["id"]}} for v in self.videos]}
        if path == "playlistItems":
            return {"items": [{"contentDetails": {"videoId": v["id"]}} for v in self.uploads]}
        ids = params["id"].split(",")
        if path == "videos":
            return {"items": [v for v in [*self.videos, *self.uploads] if v["id"] in ids]}
        return {
            "items": [
                {
                    "id": c,
                    "statistics": self.followers.get(c, {"subscriberCount": "1000"}),
                    "contentDetails": {"relatedPlaylists": {"uploads": "all" * bool(self.uploads)}},
                }
                for c in ids
            ]
        }


def seen(**changes):
    return feed.Watched(
        **{
            "skip": "no",
            "related": True,
            "language": "English",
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
            **{
                k: False if v.annotation is bool else 1
                for k, v in winners.Habits.model_fields.items()
            },
            **changes,
        }
    )


def watcher(result=None, tokens_in=300, tokens_out=200):
    """Cheap videos by default, so a day's share covers two sessions."""

    tokens = {"input": tokens_in, "output": tokens_out, "thought": 0}
    return SimpleNamespace(watch=Mock(side_effect=lambda *_: (result or seen(), tokens)))


@pytest.fixture
def live(factory, monkeypatch):
    factory.config.env.update(YOUTUBE_API_KEY=KEY, GEMINI_API_KEY="fake-gemini-key")
    monkeypatch.setattr(server, "factory", lambda: factory)
    factory.db.set_setting(islam_page.SETUP, "off")  # the sums below are for three learners
    studio()  # Basil cooks, Nova animates founders, Pip runs two comics pages
    tube = YouTube([video(n) for n in range(40)])
    monkeypatch.setattr(feed, "_youtube", tube)
    return tube


def ids(factory):
    return {n["name"]: n["id"] for n in scrollers.npcs(factory.db)}


def scroll(factory, who="Basil", **kw):
    npc_id = ids(factory)[who] if who else None
    return feed.scroll_due(
        factory, npc_id=npc_id, watcher=kw.pop("watcher", None) or watcher(), **kw
    )


def card(factory, who="Basil"):
    return next(n for n in feed.overview(factory)["npcs"] if n["name"] == who)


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


def test_each_npc_searches_its_own_subject_and_waits_its_turn(factory, live):
    now = datetime.now(UTC)
    w = watcher()
    everyone = set(ids(factory).values())
    assert scroll(factory, None, watcher=w, now=now, rng=random.Random(1)) == everyone
    assert w.watch.call_count == 3 * feed.WATCH_PER_SESSION
    basil, nova = card(factory), card(factory, "Nova")
    assert set(basil["searched"]) <= {
        "cooking",
        "easy recipes",
        "budget meals",
        "dinner ideas",
        "faceless",
    }
    assert not set(basil["searched"]) & set(nova["searched"])
    assert basil["watched"] == nova["watched"] == feed.WATCH_PER_SESSION
    assert "home cooking" in w.watch.call_args_list[0].args[1]
    assert not scroll(factory, None, watcher=w, now=now + timedelta(hours=5))
    scroll(factory, None, watcher=w, now=now + timedelta(hours=6))
    seen_ids = [c.args[0] for c in w.watch.call_args_list]
    assert len(seen_ids) == len(set(seen_ids)) > 3 * feed.WATCH_PER_SESSION


def test_it_chooses_from_the_titles_before_paying_to_watch(factory, live, monkeypatch):
    monkeypatch.setattr(type(factory.writer), "enabled", property(lambda self: True))
    monkeypatch.setattr(feed, "interests", lambda *_: ["pasta", "leftovers", "crispy"])
    monkeypatch.setattr(feed, "refresh_lessons", lambda *_: [])
    asked = Mock(return_value=feed.Picks(numbers=[4, 2, 2, 999]))
    monkeypatch.setattr(factory.writer, "structured", asked)
    w = watcher()
    scroll(factory, watcher=w)
    assert '"Title 3"' in asked.call_args.kwargs["prompt"]
    chosen = [c.args[0] for c in w.watch.call_args_list]
    assert chosen[:2] == ["video0003", "video0001"] and len(chosen) == 3  # and one from outside


def test_other_languages_and_outside_only_patterns_teach_nothing(factory, live, monkeypatch):
    scroll(factory, watcher=watcher(seen(language="Hindi")))
    assert card(factory)["watched"] == 0
    assert {r["reading"]["skipped"] for r in factory.eyes.list()} == {"not in English"}
    scroll(factory, "Nova", watcher=watcher(seen(related=False)))
    monkeypatch.setattr(type(factory.writer), "enabled", property(lambda self: True))
    item = {"about": "", "lesson": "x", "next_reels": "", "example": "", "seen_in": [1, 2, 3]}
    monkeypatch.setattr(
        factory.writer, "structured", lambda **_: feed.Lessons(lessons=[item], questions=[])
    )
    nova = next(n for n in scrollers.npcs(factory.db) if n["name"] == "Nova")
    assert feed.refresh_lessons(factory, nova) == []


def test_it_keeps_searching_when_little_turns_up(factory, live, monkeypatch):
    monkeypatch.setattr(feed, "interests", lambda *_: [f"idea {n}" for n in range(12)])
    live.videos = []
    scroll(factory)
    assert len(card(factory)["searched"]) == feed.MOST_SEARCHES
    assert "nothing new" in card(factory)["error"]
    live.videos = [video(n) for n in range(12)]
    scroll(factory, force=True)
    assert len(card(factory)["searched"]) == feed.SEARCHES_PER_SESSION
    assert card(factory)["error"] is None


def test_an_npc_takes_its_pages_in_turn(factory, live):
    for _ in range(2):
        scroll(factory, "Pip", force=True)
    asked = [q for q in live.queries if q in ("marvel #shorts", "dc #shorts")]
    state = factory.db.get_setting(f"feed_state:{ids(factory)['Pip']}")
    assert (
        state["sessions"] == 2
        and state["page_id"] == scrollers.npcs(factory.db)[2]["pages"][1]["id"]
    )
    assert len(asked) <= 2


def test_own_videos_reach_only_that_npcs_scripts(factory, live, monkeypatch):
    scroll(factory, watcher=watcher(seen(first_frame="a pan already on fire")))
    rows = [r["reading"] for r in factory.eyes.list()]
    mine = [r for r in rows if not r["outside"]]
    assert len(mine) == feed.WATCH_PER_SESSION - 1 and {r["niche"] for r in mine} == {"cooking"}
    assert [r["niche"] for r in rows if r["outside"]] == ["lawnmowers"]
    assert factory.eyes.openings_for("", niche="cooking")
    assert not factory.eyes.openings_for("", niche="comics")
    basil, nova = ids(factory)["Basil"], ids(factory)["Nova"]
    assert factory.eyes.borrowed("x", niche="cooking", npc=basil)
    assert not factory.eyes.borrowed("x", niche="visionary", npc=nova)


def test_a_comics_video_basil_saw_never_shapes_pips_reels(factory, live):
    scroll(factory, watcher=watcher(seen(topic="comics", first_frame="a mask on the floor")))
    basil, pip = ids(factory)["Basil"], ids(factory)["Pip"]
    drop = HookDrop(factory.db)
    for npc, found in ((basil, True), (pip, False)):
        assert bool(factory.eyes.hooks_for("", niche="comics", npc=npc)) is found
        assert bool(factory.eyes.openings_for("", niche="comics", npc=npc)) is found
        assert bool(drop.rows(["comics"], npc=npc)) is found


def test_a_video_off_the_subject_counts_as_outside(factory, live):
    scroll(factory, watcher=watcher(seen(related=False)))
    assert {r["reading"]["niche"] for r in factory.eyes.list()} == {"lawnmowers"}
    assert all(r["outside"] for r in card(factory)["recent"])


def test_searches_are_written_once_a_week_from_the_page(factory, live, monkeypatch):
    monkeypatch.setattr(type(factory.writer), "enabled", property(lambda self: True))
    asked = Mock(return_value=feed.Interests(searches=[f"crispy idea {n}" for n in range(24)]))
    monkeypatch.setattr(factory.writer, "structured", asked)
    npc = scrollers.npcs(factory.db)[0]
    now = datetime(2026, 12, 22, tzinfo=UTC)
    first = feed.interests(factory, npc, npc["pages"][0], now)
    assert first[0] == "crispy idea 0" and len(first) == 24
    feed.interests(factory, npc, npc["pages"][0], now + timedelta(days=2))
    assert asked.call_count == 1 and asked.call_args.kwargs["subject"].startswith("FEED_NPC_001_")
    feed.interests(factory, npc, npc["pages"][0], now + timedelta(days=7))
    assert asked.call_count == 2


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
    now, w = datetime.now(UTC), watcher(tokens_in=3000, tokens_out=400)
    for n in range(20):
        live.videos = [video(n * 20 + i) for i in range(20)]
        scroll(factory, watcher=w, force=True, now=now + timedelta(minutes=n))
    share = factory.spend.LEARNING_DAILY_GBP / 3
    assert share / 2 < factory.spend.learning_today() <= share  # the rest is for the others
    assert card(factory)["done_today"] and not card(factory)["error"]
    for n in range(20, 40):
        live.videos = [video(n * 20 + i) for i in range(60)]
        scroll(factory, None, watcher=w, force=True, now=now + timedelta(minutes=n))
    # What is left is kept back for turning the videos into lessons.
    assert 0.014 < factory.spend.learning_today() <= factory.spend.LEARNING_DAILY_GBP


def test_a_fourth_learner_shares_the_same_daily_money(factory, live):
    factory.db.set_setting(islam_page.SETUP, "")
    assert islam_page.ensure(studio()[0]) and len(ids(factory)) == 4
    now, w = datetime.now(UTC), watcher(tokens_in=3000, tokens_out=400)
    for n in range(20):
        live.videos = [video(n * 60 + i) for i in range(60)]
        scroll(factory, None, watcher=w, force=True, now=now + timedelta(minutes=n))
    assert 0.014 < factory.spend.learning_today() <= factory.spend.LEARNING_DAILY_GBP


def test_unwatchable_videos_are_not_paid_for_twice(factory, live):
    live.videos = [video(1), video(2)]
    broken = SimpleNamespace(watch=Mock(side_effect=RuntimeError(KEY)))
    scroll(factory, watcher=broken)
    view = card(factory)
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


def test_lessons_need_several_videos_and_reach_only_their_npcs_scripts(factory, live, monkeypatch):
    monkeypatch.setattr(type(factory.writer), "enabled", property(lambda self: True))
    lessons = feed.Lessons(
        lessons=[
            {
                "about": "Openings",
                "lesson": "start mid-trouble",
                "next_reels": "open on the burnt pan",
                "example": "smoke first",
                "seen_in": [1, 2, 3, 99],
            },
            {
                "about": "",
                "lesson": "say hello",
                "next_reels": "",
                "example": "one did",
                "seen_in": [1, 1, 1],
            },
        ],
        questions=[],
    )
    answers = {
        feed.Lessons: lessons,
        feed.Interests: feed.Interests(searches=["crispy", "pasta", "leftovers"]),
        feed.Picks: feed.Picks(numbers=list(range(1, 60))),
    }
    monkeypatch.setattr(factory.writer, "structured", lambda **kw: answers[kw["output"]])
    live.videos = [video(n) for n in range(4)]
    scroll(factory)
    assert not card(factory)["lessons"] and card(factory)["needed"] == 1  # too few for a pattern
    live.videos = [video(n) for n in range(10)]
    scroll(factory, force=True)
    basil = card(factory)
    assert [(x["lesson"], x["next_reels"], x["seen_in"]) for x in basil["lessons"]] == [
        ("start mid-trouble", "open on the burnt pan", 3)
    ]
    assert basil["looks_for"] == ["crispy", "pasta", "leftovers"]
    assert not card(factory, "Nova")["lessons"]
    fixed = factory.eyes.fix(factory.eyes.list()[0]["id"], {"likes": "5"})["reading"]
    assert fixed["lesson"] and fixed["npc"] and fixed["platform"] == "youtube"
    kitchen, founders = (scrollers.npcs(factory.db)[n]["pages"][0]["id"] for n in (0, 1))
    advice = scrollers.advice(factory.db, kitchen)
    assert advice == ["openings: start mid-trouble (seen on: youtube)"]
    assert not scrollers.advice(factory.db, founders) and not scrollers.advice(factory.db, None)
    assert "start mid-trouble" in PlanContext(feed_lessons=advice).ideas()


def test_adverts_and_the_like_teach_nothing(factory, live):
    assert not scroll(factory, watcher=watcher(seen(skip="advert")))
    assert not factory.eyes.borrowed("x", npc=ids(factory)["Basil"])
    assert card(factory)["watched"] == 0 and card(factory)["skipped"] == feed.WATCH_PER_SESSION


def test_the_request_gemini_gets(monkeypatch):
    client = Mock()
    client.interactions.create.return_value = SimpleNamespace(
        output_text=seen().model_dump_json(),
        usage=SimpleNamespace(total_input_tokens=9, total_output_tokens=8, total_thought_tokens=7),
    )
    result, tokens = feed.Watcher("k", client).watch("abc123", "a cooking page")
    assert result.lesson and tokens == {"input": 9, "output": 8, "thought": 7}
    sent = client.interactions.create.call_args.kwargs
    assert sent["input"][0]["uri"] == "https://www.youtube.com/watch?v=abc123"
    assert sent["input"][1]["text"].endswith("a cooking page")
    # The SDK's own types accept the request as written.
    from google.genai._gaos.types.interactions.textresponseformat import TextResponseFormat
    from google.genai._gaos.types.interactions.videocontent import VideoContent

    assert VideoContent.model_validate(sent["input"][0]).resolution == "low"
    assert TextResponseFormat.model_validate(sent["response_format"]).schema_
    assert "$ref" not in json.dumps(sent["response_format"]["schema"])
    assert {"notices", "own"} <= set(sent["response_format"]["schema"]["required"])


def test_its_own_questions_are_scored_blind_and_anything_noticed_is_kept(
    factory, live, monkeypatch
):
    factory.db.set_setting(winners.SWITCH, True)
    basil = ids(factory)["Basil"]
    ask = {"about": "pauses", "question": "How long is the pause?", "hits": "pause longer"}
    hunches.update(factory.db, basil, [hunches.Hunch(**ask)])
    notice = {"about": "a silence", "what": "nobody speaks", "effect": "you lean in"}
    watch = watcher(
        seen(notices=[notice], own=[{"question": 1, "score": 9}, {"question": 7, "score": 2}])
    )
    scroll(factory, watcher=watch)
    told = [c.args[1] for c in watch.watch.call_args_list]
    assert told and all(t.endswith("1. How long is the pause?") for t in told)
    assert not any(w in t for t in told for w in ("hit", "ordinary", "pause longer"))
    kept = factory.db.all("SELECT reading FROM sightings")
    assert all(r["reading"]["own"] == {"own1": 5} for r in kept)
    assert card(factory)["recent"][0]["notices"] == [notice]


def test_it_writes_new_questions_only_while_comparing(factory, live, monkeypatch):
    monkeypatch.setattr(type(factory.writer), "enabled", property(lambda self: True))
    ask = {"about": "sound", "question": "How often does the sound stop?", "hits": "go quiet more"}
    asked, shown = [], []

    def answer(**kw):
        if kw["output"] is feed.Lessons:
            asked.append(kw["system"])
            shown.append(json.loads(kw["prompt"])["videos"])
            return feed.Lessons(lessons=[], questions=[ask])
        if kw["output"] is feed.Interests:
            return feed.Interests(searches=["crispy", "pasta", "leftovers"])
        if kw["output"] is feed.Matches:
            return feed.Matches(matches=[feed.Match(hit=1, like_it=2)])
        return feed.Picks(numbers=list(range(1, 60)))

    monkeypatch.setattr(factory.writer, "structured", answer)
    scroll(factory)
    assert "new questions" not in asked[-1] and not card(factory)["own_questions"]["asking"]
    factory.db.set_setting(winners.SWITCH, True)
    live.videos = [video(n) for n in range(50, 90)]
    scroll(factory, force=True)
    assert "new questions" in asked[-1]
    assert [q["about"] for q in card(factory)["own_questions"]["asking"]] == ["sound"]
    # Videos without a twin are never shown as if they were a pair.
    assert not any("pair" in v for v in shown[-1])
    basil = next(n for n in scrollers.npcs(factory.db) if n["name"] == "Basil")
    hit = factory.db.one("SELECT id, reading FROM sightings WHERE status='read'")
    reading = {**hit["reading"], "pair": "P", "did": winners.HIT}
    factory.db.execute("UPDATE sightings SET reading=? WHERE id=?", (dumps(reading), hit["id"]))
    factory.db.execute(
        "INSERT INTO sightings(id, source, status, reading, created_at, updated_at)"
        " SELECT 'twin', source, 'not_a_reel', ?, created_at, updated_at FROM sightings WHERE id=?",
        (dumps({**reading, "did": winners.ORDINARY}), hit["id"]),
    )
    feed.refresh_lessons(factory, basil)
    assert sorted(v["ordinary"] for v in shown[-1] if "pair" in v) == [False, True]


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
    basil = ids(factory)["Basil"]
    assert api.post("/feed/scroll", json={"npc_id": "NPC_999"}).status_code == 404
    started = api.post("/feed/scroll", json={"npc_id": basil}).json()
    assert started["scrolling"]["npc_id"] == basil
    view = api.get("/feed").json()
    assert view["scrolling"] is None
    assert [n["watched"] for n in view["npcs"]] == [feed.WATCH_PER_SESSION, 0, 0]
    assert view["npcs"][0]["recent"][0]["link"].startswith("https://www.youtube.com/")
    assert KEY not in str(view)
    learning = api.get("/studio/learning").json()
    assert learning["cost"]["eyes"] > 0
    assert [bool(n["report"]) for n in learning["npcs"]][:2] == [True, False]


def test_a_question_that_could_pass_an_npcs_share_is_never_asked(factory, live, monkeypatch):
    npc = scrollers.npcs(factory.db)[0]
    ask = Mock()
    monkeypatch.setattr(factory, "writer", SimpleNamespace(enabled=True, structured=ask))
    monkeypatch.setattr(factory.spend, "learning_today", lambda npc_id="": 0.0099)
    with pytest.raises(SpendBlocked, match="share"):
        feed.pick(factory, npc, npc["pages"][0], [{"title": "one"}])
    ask.assert_not_called()  # others still have budget; this NPC doesn't


def test_no_searches_or_choices_are_paid_for_once_the_day_is_done(factory, live, monkeypatch):
    monkeypatch.setattr(factory.spend, "learning_today", lambda npc_id="": 0.0058)
    w = watcher()
    assert not scroll(factory, watcher=w, force=True)
    w.watch.assert_not_called()
    assert not live.queries and card(factory)["done_today"] and not card(factory)["last_at"]


def test_nothing_is_watched_when_claude_cannot_choose(factory, live, monkeypatch):
    monkeypatch.setattr(type(factory.writer), "enabled", property(lambda self: True))
    out = Mock(side_effect=WriterUnavailable("Claude has insufficient credit."))
    monkeypatch.setattr(factory.writer, "structured", out)
    w = watcher()
    assert not scroll(factory, watcher=w)
    w.watch.assert_not_called()
    assert "credit" in card(factory)["error"]


def posted(n, views, days):
    when = (datetime.now(UTC) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    item = video(n, views=views)
    return {**item, "snippet": {**item["snippet"], "publishedAt": when}}


def test_a_hit_is_paired_with_an_ordinary_video_from_the_same_channel(factory, live):
    now = datetime.now(UTC)
    hit = posted(1, 900_000, 30)
    usual = [posted(100 + n, 5_000 + n, 20 + n) for n in range(9)]
    live.videos, live.uploads = [hit], usual
    found = feed.find(factory, KEY, "pasta", "GB", now)[0]
    twin = feed.ordinary_ones(factory, KEY, found, now)[0]
    assert twin["id"] == "video0106"  # middling views; closest in time among those
    live.uploads = usual[:5]  # too few to know what is usual
    assert feed.ordinary_ones(factory, KEY, found, now) == []
    live.uploads = [posted(200 + n, 2_000_000, 40) for n in range(9)]  # not a hit here
    assert feed.ordinary_ones(factory, KEY, found, now) == []
    live.uploads = [posted(300 + n, 5_000, 2) for n in range(9)]  # still collecting views
    assert feed.ordinary_ones(factory, KEY, found, now) == []


def test_an_ordinary_twin_is_only_ever_compared_with(factory, live, monkeypatch):
    factory.db.set_setting(winners.SWITCH, True)
    twin = {"seconds": 30, "title": "", "handle": "x", "views": "", "likes": "", "comments": ""}
    monkeypatch.setattr(
        feed,
        "ordinary_ones",
        lambda f, k, v, now: [{**twin, "id": v["id"] + "x", "outside": False}],
    )
    w = watcher()
    w.watch.side_effect = lambda i, _: (
        seen(
            first_frame="plain" if i.endswith("x") else "smoke",
            surprise=1 if i.endswith("x") else 4,
        ),
        {"input": 300, "output": 200, "thought": 0},
    )
    scroll(factory, watcher=w)
    asked = [c.args[0] for c in w.watch.call_args_list]
    assert asked[1] == asked[0] + "x" and "hit" not in str(w.watch.call_args_list).lower()
    basil = card(factory)
    assert basil["compared"]["pairs"] == feed.PAIRS_PER_SESSION and basil["skipped"] == 0
    assert basil["watched"] == feed.WATCH_PER_SESSION - feed.PAIRS_PER_SESSION
    npc = ids(factory)["Basil"]
    frames = [
        *factory.eyes.openings_for("", 20, niche="cooking", npc=npc),
        *factory.eyes.borrowed("x", npc=npc, limit=20),
    ]
    assert frames and "plain" not in {o["first_frame"] for o in frames}
    feed.forget_old(factory, datetime.now(UTC) + timedelta(days=31))
    assert winners.pairs(factory.db, npc) == []  # which one was the hit is YouTube's data


def test_no_twin_is_paid_for_when_the_hit_is_an_advert(factory, live, monkeypatch):
    factory.db.set_setting(winners.SWITCH, True)
    monkeypatch.setattr(feed, "ordinary_ones", lambda f, k, v, now: [{**v, "id": v["id"] + "x"}])
    w = watcher(seen(skip="advert"))
    scroll(factory, watcher=w)
    assert not [c for c in w.watch.call_args_list if c.args[0].endswith("x")]


@pytest.mark.parametrize("odd", ["hit", "twin"])
def test_only_the_hit_must_be_the_pages_kind(factory, live, monkeypatch, odd):
    factory.db.set_setting(winners.SWITCH, True)
    monkeypatch.setattr(feed, "ordinary_ones", lambda f, k, v, now: [{**v, "id": v["id"] + "x"}])
    w = watcher()
    w.watch.side_effect = lambda i, _: (
        seen(related=i.endswith("x") == (odd == "hit")),
        {"input": 300, "output": 200, "thought": 0},
    )
    scroll(factory, watcher=w)
    twins = [c for c in w.watch.call_args_list if c.args[0].endswith("x")]
    pairs = 0 if odd == "hit" else feed.PAIRS_PER_SESSION
    assert len(twins) == card(factory)["compared"]["pairs"] == pairs
    assert w.watch.call_count == feed.WATCH_PER_SESSION  # others took the place of lost twins


def test_twins_are_matched_by_title_before_anything_is_watched(factory, live, monkeypatch):
    npc = scrollers.npcs(factory.db)[0]
    answer = feed.Matches(
        matches=[
            {"hit": 1, "like_it": 2},
            {"hit": 2, "like_it": 0},
            {"hit": 3, "like_it": 9},
        ]
    )
    ask = Mock(return_value=answer)
    monkeypatch.setattr(factory, "writer", SimpleNamespace(enabled=True, structured=ask))
    groups = [({"title": f"hit {n}"}, [{"title": "a"}, {"title": "b"}]) for n in range(4)]
    assert feed.match(factory, npc, groups) == [({"title": "hit 0"}, {"title": "b"})]
    assert "views" not in ask.call_args.kwargs["prompt"]


def test_youtubes_numbers_never_become_a_score():
    now = datetime.now(UTC).isoformat()
    numbers = {"likes": "900000", "comments": "90000"}
    assert weight({**numbers, "platform": "youtube"}, created_at=now) == 1.0
    assert weight(numbers, created_at=now) > 2


def test_comparing_is_off_until_the_owner_turns_it_on(factory, live, monkeypatch):
    look = Mock(return_value=[])
    monkeypatch.setattr(feed, "ordinary_ones", look)
    scroll(factory)
    look.assert_not_called()
    api = TestClient(server.app)
    was = api.get("/feed").json()
    assert was["comparing"] is False
    now = api.put("/feed", json={"comparing": True}).json()
    assert now["comparing"] is True and now["on"] == was["on"]
    scroll(factory, force=True)
    look.assert_called()


def test_two_hits_from_one_channel_make_one_pair(factory, live, monkeypatch):
    factory.db.set_setting(winners.SWITCH, True)
    monkeypatch.setattr(feed, "ordinary_ones", lambda f, k, v, now: [{**v, "id": "usual"}])
    hits = [{"id": f"hit{n}", "uploads": c} for n, c in enumerate(["a", "a", "b"])]
    made = feed.in_pairs(factory, scrollers.npcs(factory.db)[0], KEY, hits, datetime.now(UTC))
    assert [v["id"] for v in made if v["did"] == winners.HIT] == ["hit0", "hit2"]


def test_a_known_channel_gives_all_its_new_hits_without_a_search(factory, live):
    now = datetime.now(UTC)
    big = [posted(1, 900_000, 30), posted(2, 800_000, 40), posted(3, 700_000, 50)]
    live.uploads = [*big, *(posted(100 + n, 5_000 + n, 20 + n) for n in range(12))]
    channel = {"uploads": "all", "handle": "Channel", "outside": False}
    groups = feed.hits_of(factory, KEY, channel, now)
    assert [hit["id"] for hit, _ in groups] == ["video0001", "video0002", "video0003"]
    assert all(int(v["views"]) < 6_000 for _, others in groups for v in others)
    feed._skip(factory, "NPC_001", {"id": "video0001"})  # already seen
    assert len(feed.hits_of(factory, KEY, channel, now)) == 2
    assert not live.queries


def test_channels_it_watched_before_are_known(factory, live):
    scroll(factory)
    live.queries.clear()
    live.uploads = [posted(500, 1, 1)]
    npc = scrollers.npcs(factory.db)[0]
    known = feed.known_channels(factory, KEY, npc)
    assert len(known) >= 5 and not live.queries
    assert {c["page"] for c in known} == {npc["pages"][0]["id"]}
    assert all(c["uploads"] and c["handle"].startswith("Channel") for c in known)


def test_one_long_sentence_does_not_lose_the_whole_answer():
    long = "w" * 500
    item = {"about": long, "lesson": long, "next_reels": "", "example": "", "seen_in": [1, 2]}
    [kept] = feed.Lessons.model_validate({"lessons": [item], "questions": []}).lessons
    assert len(kept.about) == 40 and len(kept.lesson) == 200
    assert "maxLength" in str(feed.Lessons.model_json_schema())  # the model still sees the limit


def test_a_failed_scroll_still_says_so_after_the_day_is_done(factory, live, monkeypatch):
    npc = scrollers.npcs(factory.db)[0]
    monkeypatch.setattr(feed, "_done_today", lambda f, npc: True)
    for error, left in (("Claude is busy", "Claude is busy"), (feed.BUDGET_USED, None)):
        factory.db.set_setting(f"feed_state:{npc['id']}", {"error": error})
        feed.scroll_due(factory, force=True, watcher=object())
        assert factory.db.get_setting(f"feed_state:{npc['id']}")["error"] == left
