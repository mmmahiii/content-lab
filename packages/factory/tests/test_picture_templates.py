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
