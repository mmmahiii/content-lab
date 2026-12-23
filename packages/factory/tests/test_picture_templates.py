"""Still-pictures templates: a picture per scene with words and a narrator, not animation."""

from __future__ import annotations

import base64
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from content_lab_factory import server
from content_lab_factory.reels import builder
from content_lab_factory.reels.spec import CardDeck, TemplateSpec
from content_lab_factory.studio.formats import kind_of


@pytest.fixture()
def deck():
    return CardDeck.model_validate(
        {
            "name": "Kitchen secrets",
            "direction": "One surprising kitchen fact per reel, told like a friend.",
            "font": "Inter",
            "paper": "#101010",
            "ink": "#ffffff",
            "accent": "#ff6600",
            "style": "pictures",
            "look": "warm film photo, soft window light",
            "words": "sans",
            "place": "lower",
            "scenes": [
                {
                    "layout": "poster",
                    "kind": "hook",
                    "label": "",
                    "text": "Your fridge has a secret warm spot",
                    "picture": "an open fridge glowing in a dark kitchen",
                    "fixed": False,
                    "seconds": 3,
                },
                {
                    "layout": "poster",
                    "kind": "fact",
                    "label": "",
                    "text": "The door is the warmest shelf",
                    "picture": "milk bottles in a fridge door",
                    "fixed": False,
                    "seconds": 3,
                },
                {
                    "layout": "poster",
                    "kind": "cta",
                    "label": "",
                    "text": "Follow for more",
                    "picture": "a tidy fridge shelf",
                    "fixed": True,
                    "seconds": 2,
                },
            ],
        }
    )


@pytest.fixture()
def client(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    return TestClient(server.app)


def test_old_card_decks_are_unchanged(deck):
    cards = deck.model_copy(
        update={"style": "cards", "look": "", "words": "tiktok", "place": "lower"}
    )
    for scene in cards.scenes:
        scene.picture = ""
    dumped = cards.model_dump()
    assert not {"style", "look", "words", "place"} & dumped.keys()
    assert "picture" not in dumped["scenes"][0]
    assert builder.template(cards).sound.mode == "none"


def test_picture_template_is_narrated_pictures_not_animation(deck):
    spec = builder.template(deck)
    assert spec.cards is not None and spec.cards.style == "pictures"
    assert kind_of(spec) == "text"  # one of the templates, never animation
    assert not spec.freeform
    assert [b.shot.route for b in spec.beats] == ["scene_still"] * 3
    assert all(b.shot.picture == "new" for b in spec.beats)
    assert len({b.shot.cameras[0] for b in spec.beats}) == 3
    assert spec.beats[0].shot.action_hint == "an open fridge glowing in a dark kitchen"
    assert 'exactly this text: "Follow for more"' in spec.beats[2].text_hint
    assert spec.text.look == "sans" and spec.text.position == "lower"
    assert spec.visual_style == "warm film photo, soft window light"
    assert spec.sound.mode == "auto" and spec.sound.mood == "no music"
    assert TemplateSpec.model_validate(spec.model_dump()) == spec


def test_preview_draws_words_on_a_picture_stand_in(client, deck):
    data = deck.model_dump()
    out = client.post("/builder/preview?scene=0", json=data).json()["image"]
    frame = Image.open(BytesIO(base64.b64decode(out.split(",")[1])))
    assert frame.size == (360, 640)
    cards = client.post("/builder/preview?scene=0", json=data | {"style": "cards"}).json()["image"]
    assert cards != out
    upper = client.post("/builder/preview?scene=0", json=data | {"place": "upper"}).json()
    assert upper["image"] != out


def test_picture_reel_is_made_with_pictures_and_keeps_fixed_words(client, deck, factory):
    row = client.post("/builder/save", json=deck.model_dump()).json()
    assert row["spec"]["cards"]["style"] == "pictures"
    assert row["id"] in {t["id"] for t in factory.templates.text_templates(status="active")}
    factory.templates.archive_non_text()
    assert factory.templates.require(row["id"])["status"] == "active"
    # No writer key in tests: the built-in drafter fills the scenes.
    [rid] = factory.line.queue(template_id=row["id"], brief={"kind": "text"}, run=False)
    reel = factory.line.make(rid)
    assert reel["status"] == "ready", reel["error"]
    beats = reel["plan"]["beats"]
    assert len(beats) == 3
    assert beats[2]["text"] == "Follow for more"
    recipe = reel["recipe"]
    assert recipe["design"].get("rendered") is False
    assert recipe["design"].get("why") == "still-pictures template"
    assert reel["qa"]["media"]["video_duration"] >= 3
    # Pictures, not typography: each scene has its own picture.
    assert "stand_in" in {f["check"] for f in reel["qa"]["findings"]}
    assert recipe["models"].get("images") != "local typography"


def test_direction_reaches_the_script_writer(deck):
    from content_lab_factory.reels.planner import PlanContext, plan_prompt

    deck.direction = "Always end on a question about grandparents."
    prompt = plan_prompt(builder.template(deck), PlanContext(seed="REEL_0001"))
    assert "Always end on a question about grandparents." in prompt


def test_fixed_words_are_always_spoken(deck):
    from content_lab_factory.reels.planner import PlanContext, draft_plan

    plan = draft_plan(builder.template(deck), PlanContext(seed="REEL_0001"))
    for beat in plan.beats:
        beat.say = "" if beat is plan.beats[2] else "something else"
    plan = builder.keep_fixed(deck, plan)
    assert plan.beats[2].say == plan.beats[2].text == "Follow for more"


def test_still_pictures_never_use_video_or_music(factory, deck, monkeypatch):
    from content_lab_factory.reels import line as line_module

    spec = builder.template(deck)
    assert line_module._still_pictures(spec)
    calls = []
    monkeypatch.setattr(factory.line, "_clip_visual", lambda *a, **k: calls.append("clip"))
    monkeypatch.setattr(factory.line, "_animate", lambda *a, **k: calls.append("animate"))
    monkeypatch.setattr(factory.line, "_music", lambda *a, **k: calls.append("music"))
    row = factory.templates.create(name=deck.name, spec=spec, source="builder")
    [rid] = factory.line.queue(template_id=row["id"], brief={"kind": "text"}, run=False)
    reel = factory.line.make(rid)
    assert reel["status"] == "ready", reel["error"]
    assert calls == []


SHOWS = ["a cracked egg", "a boiling pot", "a burnt pan", "a sleeping cat", "a lemon tree"]


def _make(factory, deck, monkeypatch, pictures):
    """A five-scene still-pictures reel, each scene about something else, with room for
    ``pictures`` new ones."""

    from content_lab_factory.reels import line
    from content_lab_factory.reels.planner import draft_plan
    from content_lab_factory.reels.writing import ScriptReview

    scenes = [deck.scenes[0].model_dump() | {"picture": shows} for shows in SHOWS]
    five = CardDeck.model_validate(deck.model_dump() | {"scenes": scenes})

    def script(template, ctx, **_kw):
        plan = draft_plan(template, ctx)
        for i, (beat, shows) in enumerate(zip(plan.beats, SHOWS, strict=True)):
            beat.shot.setting, beat.shot.action = "a home kitchen", shows
            beat.text = beat.cuts[0].text = f"{shows}, number {i + 1}"
        plan.review = ScriptReview(
            makes_sense=2,
            hook_clear=2,
            beats_follow=2,
            payoff=2,
            voice=2,
            problem="",
            unsure_facts=[],
        )
        return plan, "claude"

    # Which picture each scene gets is settled before anything is drawn.
    monkeypatch.setattr(line, "render_reel", lambda _c, _t, video, **_k: video.write_bytes(b"x"))
    monkeypatch.setattr(factory.line, "_soundtrack", lambda *_a, **_k: (None, {}))
    monkeypatch.setattr(line.qa, "check_media", lambda *_a, **_k: ([], {}))
    monkeypatch.setattr(line.frame_check, "inspect", lambda *_a, **_k: ([], {"vision": True}))
    monkeypatch.setattr(line, "plan_reel", script)
    monkeypatch.setattr(
        factory.line, "_picture_budget", lambda _r, n, **_k: line.PictureBudget(pictures, n)
    )
    row = factory.templates.create(name=deck.name, spec=builder.template(five), source="builder")
    [rid] = factory.line.queue(template_id=row["id"], brief={"kind": "text"}, run=False)
    reel = factory.line.make(rid)
    assert reel["status"] in ("ready", "needs_look"), reel["error"]
    return reel


def test_too_few_pictures_are_spread_out_and_never_swapped_for_wrong_ones(
    factory, deck, monkeypatch
):
    reel = _make(factory, deck, monkeypatch, 2)
    beats = reel["recipe"]["beats"]
    assert [bool(b["parts"]) for b in beats] == [True, False, True, False, False]
    shown = [b["decisions"][-1]["asset_id"] for b in beats]
    assert shown[0] == shown[1] != shown[2] == shown[3] == shown[4]
    told = [f["message"] for f in reel["qa"]["findings"] if f["check"] == "pictures"]
    assert len(told) == 1 and told[0].startswith("3 of its 5 scenes use the picture")


def test_the_next_reel_reuses_the_right_pictures_and_buys_the_missing_ones(
    factory, deck, monkeypatch
):
    first = _make(factory, deck, monkeypatch, 2)
    second = _make(factory, deck, monkeypatch, 2)
    decisions = [
        b["parts"][0]["decision"] if b["parts"] else "shared" for b in second["recipe"]["beats"]
    ]
    assert decisions.count("create") == 2 and "shared" in decisions
    kept = {b["parts"][0]["asset_id"] for b in first["recipe"]["beats"] if b["parts"]}
    reused = {
        b["parts"][0]["asset_id"]
        for b in second["recipe"]["beats"]
        if b["parts"] and b["parts"][0]["decision"].startswith("reuse")
    }
    assert reused == kept


def test_every_scene_gets_its_picture_when_they_fit(factory, deck, monkeypatch):
    reel = _make(factory, deck, monkeypatch, 6)
    assert all(b["parts"] for b in reel["recipe"]["beats"])
    assert "pictures" not in {f["check"] for f in reel["qa"]["findings"]}


def test_new_pictures_are_spread_evenly():
    from content_lab_factory.reels.line import _spread

    assert _spread([0, 1, 2, 3, 4], 2) == {0, 2}
    assert _spread([1, 3], 5) == {1, 3}
    assert _spread([0, 1, 2], 0) == set()
