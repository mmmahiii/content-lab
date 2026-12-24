from __future__ import annotations

import base64
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from content_lab_factory import server
from content_lab_factory.reels import builder
from content_lab_factory.reels.patterns import get_patterns
from content_lab_factory.reels.planner import PlanContext
from content_lab_factory.reels.spec import CardDeck, TemplateSpec
from content_lab_factory.spend import SpendBlocked
from content_lab_factory.studio.hookdrop import HookDrop


@pytest.fixture()
def deck():
    return CardDeck.model_validate(
        {
            "name": "Tiny trivia",
            "direction": "Ask then explain.",
            "font": "Playfair Italic",
            "paper": "#ddeeff",
            "accent": "#aa0033",
            "ink": "#000000",
            "scenes": [
                dict(
                    layout="poster",
                    kind="question",
                    label="Quiz",
                    text="What glows?",
                    fixed=False,
                    seconds=1.5,
                ),
                dict(
                    layout="ticket",
                    kind="cta",
                    label="Next",
                    text="Your turn.",
                    fixed=True,
                    seconds=1.5,
                ),
            ],
        }
    )


@pytest.fixture()
def client(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    return TestClient(server.app)


def test_preview_and_validation_are_free(client, deck, factory):
    data = deck.model_dump()
    image = client.post("/builder/preview?scene=0", json=data).json()["image"]
    frame = Image.open(BytesIO(base64.b64decode(image.split(",")[1])))
    assert frame.size == (360, 640)
    assert frame.getpixel((0, 0)) == (221, 238, 255)
    assert client.post("/builder/preview?scene=1", json=data).json()["image"] != image
    assert client.post("/builder/preview?scene=2", json=data).status_code == 422
    assert client.post("/builder/save", json=data | {"ink": "red"}).status_code == 422
    assert (
        client.post("/builder/chat", json={"deck": data, "messages": ["Make it red"]}).status_code
        == 409
    )
    data["scenes"][0]["fixed"] = True
    assert client.post("/builder/save", json=data).status_code == 422
    assert not factory.db.all("SELECT * FROM spend")
    assert "cards" not in TemplateSpec.model_json_schema()["properties"]


def test_saved_batch_is_versioned_silent_and_respects_fixed_text(
    client, deck, factory, monkeypatch
):
    row = client.post("/builder/save", json=deck.model_dump()).json()
    assert row["spec"]["sound"]["mode"] == "none"
    assert row["id"] not in factory.line.mix_templates(None)
    assert client.post("/reels/batch", json={"template_id": row["id"]}).status_code == 422
    [rid] = factory.line.queue(template_id=row["id"], brief={"topic": "Fireflies"}, run=False)
    deck.scenes[1].text = "Changed later"
    changed = client.post("/builder/save?template_id=" + row["id"], json=deck.model_dump()).json()
    assert changed["version"] == 2

    HookDrop(factory.db).drop("Why do eggs float?")

    def respond(**args):
        get_patterns(None, "hook", 1)
        assert "Fireflies" in args["prompt"]
        assert "What glows?" not in args["prompt"]
        assert "Your turn." in args["prompt"]
        assert args["subject"] == rid
        return builder.Copy(
            premise="p", subject="fireflies", subject_visuals=["fireflies"],
            lines=["Why do fireflies flash?", "variable"], caption="Light", comment="More?"
        )

    monkeypatch.setattr(factory.writer, "structured", respond)
    reel = factory.line.make(rid)
    assert reel["status"] == "ready", reel["error"]
    assert reel["recipe"]["template"]["version"] == 1
    factory.db.execute("DELETE FROM sightings")
    matches = client.get(f"/reels/{rid}").json()["recipe"]["patterns"]
    assert [p["id"] for p in matches if p["supplied"]] == ["hook:question"]
    assert reel["plan"]["beats"][1]["text"] == "Your turn."
    assert not reel["qa"]["media"].get("has_audio")
    assert client.get(f"/reels/{rid}/video").status_code == 200


def test_budget_refuses_before_buying_words(factory, deck, monkeypatch):
    factory.spend.set_reel_cap(1)
    monkeypatch.setattr(factory.writer, "estimate_gbp", lambda **kw: 0.101)
    with pytest.raises(SpendBlocked):
        builder.write_copy(factory.writer, deck, PlanContext(seed="REEL_0001"))


def test_quiz_names_the_answer_even_when_writer_only_gives_a_clue(factory, deck, monkeypatch):
    deck.scenes[-1].kind = "reveal"
    deck.scenes[-1].fixed = False

    def respond(**args):
        return args["output"](
            lines=["Which planet has the fastest winds?", "Its winds can top 1,000 mph."],
            answer="Neptune", premise="p",
            subject="planet winds", subject_visuals=["planet"],
            caption="Test your space knowledge",
            comment="Did you guess?",
        )

    monkeypatch.setattr(factory.writer, "structured", respond)
    plan = builder.write_copy(factory.writer, deck, PlanContext(seed="REEL_0001"))
    assert plan.beats[-1].text == "Neptune! Its winds can top 1,000 mph."


def test_single_scene_batch_from_saved_layout(client, deck, factory, monkeypatch):
    deck.scenes = deck.scenes[:1]
    deck.scenes[0].seconds = 3
    deck.scenes[0].layout = "ticket"
    saved = client.post("/builder/save", json=deck.model_dump()).json()
    monkeypatch.setattr(factory.writer.claude, "enabled", True)

    def write(**kwargs):
        assert kwargs["purpose"] == "template_copy"
        return builder.Copy(
            premise="p", subject="stars", subject_visuals=["stars"],
            lines=[f"Sky {kwargs['subject']}"], caption="Stars", comment="Why?",
        )

    monkeypatch.setattr(factory.writer, "structured", write)
    response = client.post("/reels/batch", json={
        "template_id": saved["id"], "count": 2, "brief": {"topic": "Space", "kind": "text"},
    })
    assert response.status_code == 202, response.text
    factory.line.wait_idle()
    first, second = [factory.line.require(rid) for rid in response.json()["reel_ids"]]
    assert first["plan"]["hook"] != second["plan"]["hook"]
    for reel in (first, second):
        assert reel["status"] == "ready", reel["error"]
        assert reel["recipe"]["design"]["cards"] == deck.model_dump()
        assert not reel["qa"]["media"].get("has_audio")
        cover = factory.config.files_dir / reel["package_dir"] / "cover.jpg"
        with Image.open(cover) as frame:
            # The ticket's perforation uses the saved red accent.
            red, green, blue = frame.getpixel((74, 495))
            assert red > green + 50 and red > blue + 50
