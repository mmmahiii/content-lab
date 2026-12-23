"""Routine posts and storylines. No real provider calls."""

import json
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.providers.llm import WriterUnavailable, too_complex
from content_lab_factory.reels import storyline
from content_lab_factory.reels.planner import PlanContext, _brief_lines
from content_lab_factory.spend import SpendBlocked, llm_cost_usd
from content_lab_factory.studio import routes
from content_lab_factory.studio.routine import (
    PLAN_COST_GBP,
    PostIdea,
    RoutinePlan,
    StorylineIdea,
)

GRAN = StorylineIdea(
    key="gran",
    name="Gran versus the rice cooker",
    premise="Gran refuses to trust a machine with rice.",
    who="Gran: silver bun, green cardigan",
    direction="she might start to like it",
)
TOPICS = [
    "gran weighs rice in teacups",
    "a burnt pan rescued by one lemon",
    "gran unplugs the cooker at midnight",
    "frozen peas that beat fresh ones",
    "toast cooked on an upside down iron",
    "the fork test for perfect jacket potatoes",
    "butter hidden inside a cold crumpet",
    "an egg peeled with a teaspoon",
]


def idea(topic, **kw):
    return PostIdea(**{"topic": topic, "first_picture": "a pan", "why": "", "kind": "animation"} | kw)


def week(*topics):
    return RoutinePlan(
        storylines=[GRAN],
        posts=[
            idea(t, **({"storyline": "gran", "this_time": "it escalates"} if "gran" in t else {}))
            for t in topics or TOPICS[:7]
        ],
    )


@pytest.fixture()
def client(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    real = factory.line.queue
    monkeypatch.setattr(factory.line, "queue", lambda **kw: real(**{**kw, "run": False}))
    return TestClient(server.app)


@pytest.fixture()
def page_id(client):
    return client.get("/npcs").json()["npcs"][0]["pages"][0]["id"]


@pytest.fixture()
def writer(client, monkeypatch):
    fake = SimpleNamespace(
        enabled=True, model="claude-haiku-5-5", structured=Mock(side_effect=lambda **_: week())
    )
    monkeypatch.setattr(routes.routine(), "writer", fake)
    return fake


def planned(client, page_id):
    out = client.post(f"/routine/{page_id}/plan", json={})
    assert out.status_code == 200, out.text
    return out.json()


def set_reels(factory, status, **plan):
    factory.db.execute("UPDATE reels SET status = ?, plan = ?", (status, json.dumps(plan)))


def test_off_by_default_and_off_does_nothing(client, factory, page_id, writer):
    view = client.get(f"/routine/{page_id}").json()
    assert view["settings"]["mode"] == "off" and view["posts"] == []
    planned(client, page_id)  # even with posts waiting
    writer.structured.reset_mock()
    routes.routine().tick()
    writer.structured.assert_not_called()
    assert factory.db.scalar("SELECT COUNT(*) FROM reels") == 0


def test_a_planned_week_is_laid_out_and_makes_nothing(client, factory, page_id, writer):
    view = planned(client, page_id)
    today = date.fromisoformat(view["today"])
    assert [p["day"] for p in view["posts"]] == [
        (today + timedelta(days=i)).isoformat() for i in range(7)
    ]
    assert view["open_slots"] == 0
    [story] = view["storylines"]
    assert story["name"] == GRAN.name and story["planned"] == 2 and story["so_far"] == []
    assert factory.db.scalar("SELECT COUNT(*) FROM reels") == 0
    assert client.post(f"/routine/{page_id}/plan", json={}).status_code == 409  # full
    call = writer.structured.call_args.kwargs
    assert call["model"] == "claude-sonnet-5-5"
    assert f"{today:%A %d %B %Y}" in call["prompt"]


def test_repeats_and_forbidden_topics_never_get_in(client, page_id, writer):
    npc = client.get("/npcs").json()["npcs"][0]["id"]
    client.patch(f"/npcs/{npc}", json={"never": ["pineapple"]})
    writer.structured.side_effect = lambda **_: week(
        "gran weighs rice in teacups",
        "gran weighs her rice in teacups",  # the same moment again
        "gran hides the cooker in a cupboard",  # same storyline, new moment
        "pineapple on burnt toast",
    )
    view = planned(client, page_id)
    assert [p["topic"] for p in view["posts"]] == [
        "gran weighs rice in teacups",
        "gran hides the cooker in a cupboard",
    ]


def test_replanning_keeps_what_the_user_touched_in_its_place(client, page_id, writer):
    view = planned(client, page_id)
    mine, day = view["posts"][3]["id"], view["posts"][3]["day"]
    client.patch(f"/routine/posts/{mine}", json={"topic": "my own idea about soup"})
    writer.structured.side_effect = lambda **_: RoutinePlan(
        storylines=[],
        posts=[idea(f"{a} {b} {c}") for a, b, c in zip("qwertyu", "asdfghj", "zxcvbnm", strict=True)],
    )
    view = client.post(f"/routine/{page_id}/plan", json={"replace": True}).json()
    assert len(view["posts"]) == 7
    kept = next(p for p in view["posts"] if p["id"] == mine)
    assert (kept["topic"], kept["day"], kept["yours"]) == ("my own idea about soup", day, True)
    assert view["storylines"] == []  # an invented storyline nothing uses any more


def test_a_date_stays_with_its_idea_when_an_earlier_one_is_dropped(client, page_id, writer):
    ideas = [idea("a burnt pan rescued by one lemon")] * 2  # the second is a repeat
    ideas.append(idea("a paper crown caught in the gravy", only_on_this_date=True))
    ideas.append(idea("frozen peas that beat fresh ones"))
    writer.structured.side_effect = lambda **_: RoutinePlan(storylines=[], posts=ideas)
    view = planned(client, page_id)
    today = date.fromisoformat(view["today"])
    assert [(p["topic"][:12], p["day"]) for p in view["posts"]] == [
        ("a burnt pan ", today.isoformat()),
        ("frozen peas ", (today + timedelta(days=1)).isoformat()),
        ("a paper crow", (today + timedelta(days=2)).isoformat()),
    ]


def test_a_thin_replan_leaves_the_users_posts_on_their_days(client, page_id, writer):
    view = planned(client, page_id)
    mine, day = view["posts"][3]["id"], view["posts"][3]["day"]
    client.patch(f"/routine/posts/{mine}", json={"topic": "my own idea about soup"})
    writer.structured.side_effect = lambda **_: RoutinePlan(
        storylines=[], posts=[idea("a kettle that whistles off key")]
    )
    after = client.post(f"/routine/{page_id}/plan", json={"replace": True}).json()
    assert next(p for p in after["posts"] if p["id"] == mine)["day"] == day
    assert after["posts"][0]["topic"] == "a kettle that whistles off key"
    assert [p["id"] for p in after["posts"][1:]] == [p["id"] for p in view["posts"][1:]]
    assert "some of the old plan stayed" in after["note"]


@pytest.mark.parametrize(
    ("error", "status"),
    [(WriterUnavailable("down"), 502), (SpendBlocked("Paused", reason="paused"), 402)],
)
def test_a_failed_replan_changes_nothing(client, page_id, writer, error, status):
    before = planned(client, page_id)["posts"]
    writer.structured.side_effect = error
    assert client.post(f"/routine/{page_id}/plan", json={"replace": True}).status_code == status
    assert client.get(f"/routine/{page_id}").json()["posts"] == before


def test_user_can_add_edit_move_date_and_remove(client, page_id, writer):
    view = planned(client, page_id)
    first, second = view["posts"][0], view["posts"][1]
    view = client.post(f"/routine/posts/{first['id']}/move", json={"step": 1}).json()
    assert [p["id"] for p in view["posts"][:2]] == [second["id"], first["id"]]

    view = client.post(f"/routine/{page_id}/posts", json={"topic": "leftover curry pie"}).json()
    assert view["posts"][0]["topic"] == "leftover curry pie"
    mine = view["posts"][0]["id"]

    later = (date.fromisoformat(view["today"]) + timedelta(days=5)).isoformat()
    view = client.patch(f"/routine/posts/{mine}", json={"only_on": later}).json()
    assert next(p for p in view["posts"] if p["id"] == mine)["day"] == later
    assert client.post(f"/routine/posts/{mine}/move", json={"step": 1}).status_code == 409
    assert client.patch(f"/routine/posts/{mine}", json={"only_on": "2020-01-01"}).status_code == 409

    view = client.delete(f"/routine/posts/{mine}").json()
    assert mine not in [p["id"] for p in view["posts"]]
    assert client.patch(f"/routine/posts/{mine}", json={"topic": "x y"}).status_code == 409
    assert client.patch("/routine/posts/nope", json={"topic": "x"}).status_code == 404
    assert client.post(f"/routine/{page_id}/posts", json={"topic": "  "}).status_code == 409


def test_a_post_whose_date_has_gone_is_missed_not_made(client, factory, page_id, writer):
    post = planned(client, page_id)["posts"][0]["id"]
    factory.db.execute("UPDATE planned_posts SET only_on = '2020-01-01' WHERE id = ?", (post,))
    client.put(f"/routine/{page_id}", json={"mode": "make"})
    view = client.get(f"/routine/{page_id}").json()
    assert [p["id"] for p in view["missed"]] == [post]
    assert post not in [p["id"] for p in view["made"]]


def test_making_a_post_carries_the_idea_exactly(client, factory, page_id, writer):
    post = planned(client, page_id)["posts"][0]
    out = client.post(f"/routine/posts/{post['id']}/make").json()
    brief = factory.db.get_setting(f"reel_brief:{out['reel_id']}")
    assert brief["topic"] == TOPICS[0] and not brief.get("angle")  # no stock angle on top
    assert brief["storyline"]["name"] == GRAN.name
    assert client.post(f"/routine/posts/{post['id']}/make").status_code == 409  # not twice
    assert factory.db.scalar("SELECT COUNT(*) FROM reels") == 1


def test_a_post_that_cannot_start_stays_planned(client, factory, page_id, writer):
    post = planned(client, page_id)["posts"][0]["id"]
    factory.pages.update(page_id, status="paused")
    assert client.post(f"/routine/posts/{post}/make").status_code == 409
    assert client.get(f"/routine/{page_id}").json()["posts"][0]["id"] == post


def test_text_posts_use_the_planned_template_or_the_most_rested(client, factory, page_id, writer):
    templates = list(routes.routine()._templates(page_id))
    writer.structured.side_effect = lambda **_: RoutinePlan(
        storylines=[],
        posts=[
            idea(TOPICS[1], kind="text", template=templates[2]),
            idea(TOPICS[3], kind="text", template="TPL_999"),
            idea(TOPICS[4], kind="text"),
        ],
    )
    posts = planned(client, page_id)["posts"]
    assert [p["template_id"] for p in posts] == [templates[2], None, None]
    for p in posts:
        client.post(f"/routine/posts/{p['id']}/make")
    used = [r["template_id"] for r in factory.db.all("SELECT template_id FROM reels ORDER BY id")]
    assert used[0] == templates[2] and len(set(used)) == 3


def test_storyline_history_is_what_was_really_seen(client, factory, page_id, writer):
    view = planned(client, page_id)
    gran = [p["id"] for p in view["posts"] if p["storyline"]]
    first = client.post(f"/routine/posts/{gran[0]}/make").json()["reel_id"]
    second = client.post(f"/routine/posts/{gran[1]}/make").json()["reel_id"]
    set_reels(factory, "approved", hook="GRAN HAS A SYSTEM", concept="teacups beat scales")

    def told(reel_id):
        raw = factory.db.get_setting(f"reel_brief:{reel_id}")
        return "\n".join(_brief_lines(storyline.with_history(factory.db, raw, reel_id)))

    assert "GRAN HAS A SYSTEM" in told(second) and "green cardigan" in told(second)
    factory.db.execute("UPDATE reels SET status = 'killed' WHERE id = ?", (first,))
    assert "GRAN HAS A SYSTEM" not in told(second) and "seen nothing" in told(second)
    # The line reads it that way when it writes the reel.
    ctx = factory.line._context(None, factory.pages.get(page_id), second)
    assert isinstance(ctx, PlanContext) and ctx.brief["storyline"]["seen_so_far"] == []


def test_returning_characters_are_drawn_as_before(client, factory, page_id, writer):
    view = planned(client, page_id)
    gran = [p["id"] for p in view["posts"] if p["storyline"]]
    first = client.post(f"/routine/posts/{gran[0]}/make").json()["reel_id"]
    second = client.post(f"/routine/posts/{gran[1]}/make").json()["reel_id"]
    files = factory.config.files_dir
    brief = factory.db.get_setting(f"reel_brief:{second}")
    set_reels(factory, "ready")
    assert "drawn in the last reel" not in storyline.drawn_before(factory.db, files, brief, second)
    folder = files / "reels" / first
    folder.mkdir(parents=True)
    layer = {"kind": "character", "hair": "bun", "hair_color": "#cccccc", "x": 5}
    (folder / "design.json").write_text(json.dumps({"scenes": [{"layers": [layer]}]}))
    note = storyline.drawn_before(factory.db, files, brief, second)
    assert '"hair": "bun"' in note and '"x"' not in note
    assert storyline.drawn_before(factory.db, files, {"topic": "eggs"}, second) == ""


def test_plan_only_plans_by_itself_but_never_makes(client, factory, page_id, writer):
    view = client.put(f"/routine/{page_id}", json={"mode": "plan"})
    assert view.status_code == 200
    routes.routine().tick()
    assert writer.structured.call_count == 1  # planned once, then the week is full
    assert len(client.get(f"/routine/{page_id}").json()["posts"]) == 7
    assert factory.db.scalar("SELECT COUNT(*) FROM reels") == 0


def test_a_failed_automatic_plan_waits_before_trying_again(client, page_id, writer):
    writer.structured.side_effect = WriterUnavailable("down")
    client.put(f"/routine/{page_id}", json={"mode": "plan"})
    routes.routine().tick()
    assert writer.structured.call_count == 1
    assert "down" in client.get(f"/routine/{page_id}").json()["note"]


def test_make_mode_makes_only_todays_share(client, factory, page_id, writer):
    client.put(f"/routine/{page_id}", json={"mode": "make", "per_day": 2})
    routes.routine().tick()
    assert factory.db.scalar("SELECT COUNT(*) FROM reels") == 2
    set_reels(factory, "killed")  # killing one doesn't quietly buy another
    routes.routine().tick()
    assert factory.db.scalar("SELECT COUNT(*) FROM reels") == 2


def test_make_mode_never_starts_more_than_the_waiting_limit(client, factory, page_id, writer):
    client.put(f"/routine/{page_id}", json={"mode": "plan", "per_day": 2})
    for post in client.get(f"/routine/{page_id}").json()["posts"][:3]:
        client.post(f"/routine/posts/{post['id']}/make")
    factory.db.execute("UPDATE reels SET for_date = '2020-01-01', status = 'ready'")
    r = routes.routine()
    r.set(page_id, mode="make")
    r.tick()
    assert factory.db.scalar("SELECT COUNT(*) FROM reels") == 4
    assert "waiting for you" in r.view(page_id)["note"]


def test_make_mode_stops_when_reels_pile_up_or_fail(client, factory, page_id, writer):
    client.put(f"/routine/{page_id}", json={"mode": "plan"})
    for post in client.get(f"/routine/{page_id}").json()["posts"][:3]:
        client.post(f"/routine/posts/{post['id']}/make")
    factory.db.execute("UPDATE reels SET for_date = '2020-01-01'")
    r = routes.routine()
    r.set(page_id, mode="make")
    set_reels(factory, "ready")
    r.tick()
    assert "waiting for you" in r.view(page_id)["note"]
    set_reels(factory, "failed")
    factory.db.execute("UPDATE reels SET created_at = '2099-01-01T00:00:00+00:00'")
    r.tick()
    assert "failed" in r.view(page_id)["note"]
    assert factory.db.scalar("SELECT COUNT(*) FROM reels") == 3
    set_reels(factory, "approved")
    r.tick()
    assert factory.db.scalar("SELECT COUNT(*) FROM reels") == 4


@pytest.mark.parametrize("why", ["everything", "page"])
def test_a_pause_stops_the_routine(client, factory, page_id, writer, why):
    r = routes.routine()
    r.set(page_id, mode="make")
    if why == "page":
        factory.pages.update(page_id, status="paused")
    else:
        factory.spend.set_paused(True)
    r.tick()
    writer.structured.assert_not_called()


def test_the_users_storyline_is_followed_not_rewritten(client, page_id, writer):
    view = client.post(
        f"/routine/{page_id}/storylines", json={"name": "The cursed lasagne", "direction": "mine"}
    ).json()
    story = view["storylines"][0]["id"]
    writer.structured.side_effect = lambda **_: RoutinePlan(
        storylines=[StorylineIdea(key=story, name="x", premise="y", direction="z", status="ended")],
        posts=[idea(TOPICS[1], storyline=story, this_time="it hums")],
    )
    view = planned(client, page_id)
    kept = view["storylines"][0]
    assert (kept["name"], kept["direction"], kept["status"]) == (
        "The cursed lasagne",
        "mine",
        "active",
    )
    assert view["posts"][0]["storyline_id"] == story
    view = client.patch(f"/routine/storylines/{story}", json={"status": "resting"}).json()
    assert view["posts"] == [] and view["storylines"][0]["status"] == "resting"


def test_a_killed_reels_post_can_go_back_once(client, factory, page_id, writer):
    post = planned(client, page_id)["posts"][0]["id"]
    client.post(f"/routine/posts/{post}/make")
    assert client.post(f"/routine/posts/{post}/again").status_code == 409  # still being made
    set_reels(factory, "killed")
    view = client.post(f"/routine/posts/{post}/again").json()
    assert view["posts"][0]["topic"] == TOPICS[0]
    assert client.post(f"/routine/posts/{post}/again").status_code == 409


def test_without_a_key_known_niches_still_get_single_posts(client, page_id):
    view = planned(client, page_id)
    assert view["posts"] and view["storylines"] == [] and not view["can_think"]


def test_the_plan_is_cheap_and_its_schema_is_accepted(factory):
    usd = llm_cost_usd("claude-sonnet-5-5", input_tokens=6000, output_tokens=2500)
    assert factory.spend.to_gbp(usd) <= PLAN_COST_GBP
    assert not too_complex(RoutinePlan)
