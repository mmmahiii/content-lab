"""What the writer is told before every reel. A stock line here ends up in every reel: from 17
to 23 December nearly every founders reel was "the quiet part of ... nobody films", at 2am, in
one cramped room."""

from content_lab_factory.reels import canvas
from content_lab_factory.reels.planner import PlanContext, plan_prompt
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.studio.npcs import NpcStore

PAGE = {
    "handle": "@visionary.frames",
    "dna": {
        "niche": "founders",
        "voice": "short lines",
        "visual_style": "one warm light in a dim room",
        "suggested_reel_type": "mini-stories with one quotable line",
    },
}


def _reel(*settings):
    return {"beats": [{"shot": {"setting": setting}} for setting in settings]}


def _open_canvas(**context):
    return plan_prompt(canvas.open_canvas(canvas.blank_animation()), PlanContext(**context))


def test_a_drawn_reel_is_not_sent_back_to_the_same_room():
    # Worded differently every time, but always the same desk at the same hour.
    night = {
        "R0": _reel("cramped room, 2am", "same room, desk"),
        "R1": _reel("cozy desk at 2am, one lamp", "a room with plants"),
        "R2": _reel("dim bedroom desk, 2am", "living room"),
        "R3": _reel("cluttered desk, 2am", "her room"),
    }
    days = {f"D{i}": _reel(f"place {i}, noon") for i in range(3)}
    prompt = _open_canvas(
        page=PAGE,
        previous=night | days,
        known_settings=["bank kitchen"],
        brief={"topic": "a founder's first customer"},
    )
    [worn] = [line for line in prompt.splitlines() if line.startswith("Worn out on this page")]
    assert set(worn.split(": ")[1].split(". ")[0].split(", ")) == {"room", "2am", "desk"}
    # Said after the topic, where it counts: in the middle of the brief it was ignored.
    assert prompt.index("THIS REEL'S TOPIC") < prompt.index(worn)
    assert "bank kitchen" not in prompt
    assert "Worn out" not in _open_canvas(page=PAGE, previous=days)


def test_earlier_stories_are_listed_as_used_up_not_retold():
    old = {
        f"R{i}": {"concept": f"idea {i}", "story": f"a founder sits up late, part {i}"}
        for i in range(40)
    }
    prompt = _open_canvas(page=PAGE, previous=old)
    assert "idea 0" in prompt and "idea 11" in prompt and "idea 12" not in prompt
    assert "sits up late" not in prompt and "Keep recurring themes" not in prompt
    text = plan_prompt(SOFT_LUXURY_POV, PlanContext(page=PAGE, previous=old))
    assert "part 11" in text and "part 12" not in text


def test_an_open_canvas_gets_the_page_but_no_ready_made_reel():
    prompt = _open_canvas(page=PAGE)
    assert "founders" in prompt and "short lines" in prompt
    assert "dim room" not in prompt and "quotable line" not in prompt
    # A picture reel still reuses what the page has already paid for.
    text = plan_prompt(SOFT_LUXURY_POV, PlanContext(page=PAGE, known_settings=["bank kitchen"]))
    assert "bank kitchen" in text and "dim room" in text


def test_only_an_angle_the_user_picked_reaches_the_writer(factory, monkeypatch):
    store = NpcStore(
        db=factory.db,
        pages=factory.pages,
        templates=factory.templates,
        line=factory.line,
        spend=factory.spend,
    )
    page = factory.pages.create("@builders")
    factory.pages.set_dna(page["id"], {"niche": "founders"})
    factory.pages.approve_dna(page["id"])
    monkeypatch.setattr(factory.line._pool, "submit", lambda *_a, **_k: None)

    def brief(**asked):
        made = store.make(page_id=page["id"], count=1, topic="saying no", kind="animation", **asked)
        return factory.db.get_setting(f"reel_brief:{made['reel_ids'][0]}")

    assert not brief().get("angle")
    assert brief(angles=["what it cost me"])["angle"] == "what it cost me"


def test_a_page_only_learns_from_its_own_niche(factory):
    from types import SimpleNamespace

    asked = []
    factory.line.eyes = SimpleNamespace(
        hooks_for=lambda template_id, **scope: asked.append(scope) or [],
        openings_for=lambda template_id, **scope: asked.append(scope) or [],
    )
    page = factory.pages.create("@builders")
    factory.db.set_setting(f"page_niche:{page['id']}", "visionary")
    [rid] = factory.line.queue(
        template_id=None, page_id=page["id"], brief={"kind": "animation"}, run=False
    )
    blank = canvas.open_canvas(canvas.blank_animation())
    factory.line._feed_hooks(blank, rid)
    factory.line._feed_openings(blank, rid)
    assert [scope["niche"] for scope in asked] == ["visionary", "visionary"]
