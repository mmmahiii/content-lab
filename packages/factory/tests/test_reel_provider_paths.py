"""Real queue, edit, sound mix and QA with paid services replaced at their SDK boundaries."""

from __future__ import annotations

import io
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from content_lab_factory import server
from content_lab_factory.factory import Factory
from content_lab_factory.providers.images import GeminiImageProvider
from content_lab_factory.reels.frame_check import Inspection
from content_lab_factory.reels.framing import Box, Framings
from content_lab_factory.reels.ideas import Idea, IdeaPick, IdeaPool
from content_lab_factory.reels.planner import PlanContext, draft_plan
from content_lab_factory.reels.sound import Heard, PictureSounds
from content_lab_factory.reels.spec import TemplateSpec
from content_lab_factory.reels.telling import Finding, FindingPick, FindingPool
from content_lab_factory.reels.writing import BlindRead, LineEdits, ScriptReview


@pytest.fixture
def providers(config, monkeypatch):
    png = io.BytesIO()
    Image.new("RGB", (288, 512), "coral").save(png, "PNG")
    claude, gemini = Mock(), Mock()
    gemini.interactions.create.return_value = SimpleNamespace(
        output_image=SimpleNamespace(data=png.getvalue()),
        usage=SimpleNamespace(total_input_tokens=240, total_thought_tokens=60),
    )
    images = GeminiImageProvider("unused", config.image_model, client=gemini)
    factory = Factory.build(config, llm_client=claude, image_provider=images)
    monkeypatch.setattr(server, "factory", lambda: factory)
    with TestClient(server.app) as client:
        yield client, factory, claude.beta.messages.parse, gemini.interactions.create
    factory.db.close()


def _short_template(client, factory, page_id, kind):
    templates = client.get("/studio/kinds", params={"page_id": page_id}).json()["templates"]
    item = next(t for t in templates if t["recommended"] and t["kind"] == kind)
    spec = TemplateSpec.model_validate(factory.templates.require(item["id"])["spec"])
    # Keep the actual format, camera rules and sound settings. Render just the opening.
    spec.beats = spec.beats[:1]
    spec.beats[0].seconds = 3
    spec.beats[0].cuts = 1
    spec.min_seconds, spec.max_seconds = 3, 4
    spec.niche = "cooking"
    return spec


# Real-life video is switched off until it is built.
@pytest.mark.parametrize("kind", ["text", "animation"])
def test_kitchen_provider_paths(providers, monkeypatch, kind):
    client, factory, parse, create = providers
    openai, stock = Mock(side_effect=AssertionError), Mock(side_effect=AssertionError)
    monkeypatch.setattr(factory.writer.openai, "structured", openai)
    monkeypatch.setattr("urllib.request.urlopen", stock)
    view = client.put("/settings/writer", json={"provider": "openai"}).json()
    assert not view["writer"]["openai_ready"] and view["writer"]["using"] == "anthropic"
    assert "Claude" in view["capabilities"]["writer"]["note"]
    assert not view["keys"]["pexels"]["set"]

    pages = client.get("/pages").json()["pages"]
    page = next(p["id"] for p in pages if p["handle"] == "@faceless.kitchen")
    spec = _short_template(client, factory, page, "text")

    plan = draft_plan(spec, PlanContext())
    plan.hook = "  crispy potatoes. "
    plan.beats[0].shot.camera = "invalid"
    plan.beats[0].cuts[0].framing = "detail"
    idea = Idea(idea="a potato armours up", first_picture="a potato", reaction="friends laugh")
    found = Finding(**idea.model_dump())  # a new animation reel has something to find out
    outputs = {
        Inspection: Inspection(subject_shown=True, defects=[]),
        ScriptReview: ScriptReview(
            makes_sense=2,
            hook_clear=2,
            beats_follow=2,
            payoff=2,
            voice=2,
            problem="",
            unsure_facts=[],
        ),
        Heard: Heard(pictures=[PictureSounds(sounds=["sizzle"])]),
        BlindRead: BlindRead(
            what_happens="crispy potatoes get shaken and roasted", point="shows a crispier trick",
            why_watch="to make them tonight",
        ),
        LineEdits: LineEdits(edits=[]),
        IdeaPool: IdeaPool(ideas=[idea]),
        IdeaPick: IdeaPick(yours=[], why="", winner=idea, keeps_going=""),
        FindingPool: FindingPool(ideas=[found]),
        FindingPick: FindingPick(yours=[], why="", winner=found, keeps_going=""),
        Framings: Framings(boxes=[Box(x0=0.2, y0=0.3, x1=0.8, y1=0.9)]),
    }

    def reply(**kwargs):
        return SimpleNamespace(
            parsed_output=outputs[kwargs["output_format"]],
            model=kwargs["model"],
            usage=SimpleNamespace(input_tokens=1000, output_tokens=200),
        )

    answer = plan.model_dump()
    if kind == "animation":  # a narrated reel is asked for without the notes for filmed ones
        scenes = [{"say": b.say or b.text or "crispy potatoes", "action": b.shot.action} for b in plan.beats]
        scenes[0]["say"] = plan.hook + " Shake them hard in the pan."
        answer |= {"scenes": scenes}
    plan_call = factory.writer.claude.client.beta.messages.create
    plan_call.return_value = SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", name="answer", input=answer)],
        usage=SimpleNamespace(input_tokens=1000, output_tokens=200),
        model="claude-sonnet-5-5",
    )
    parse.side_effect = reply
    data = {"page_id": page, "count": 1, "kind": kind, "topic": "crispy potatoes"}
    if kind == "text":
        template = factory.templates.create(name="Short text", spec=spec)
        factory.db.set_setting(f"template_kind:{template['id']}", "text")
        data["template_ids"] = [template["id"]]
    response = client.post("/studio/batch", json=data)
    assert response.status_code == 202, response.text
    [rid] = response.json()["reel_ids"]
    factory.line.wait_idle()
    reel = client.get(f"/reels/{rid}").json()
    assert reel["status"] == "ready" and reel["error"] is None, reel["error"]
    openai.assert_not_called()
    stock.assert_not_called()
    # A castless opening needs no separate background purchase or reference image.
    create.assert_called_once()
    assert [part["type"] for part in create.call_args.kwargs["input"]] == ["text"]
    assert create.call_args.kwargs["response_format"]["type"] == "image"
    plan_call.assert_called_once()
    # Free-form (animation) scripts start from ideas, then get a stranger's blind read before the critic, and a
    # last look for flat lines after it. The finished words then go to the facts check.
    # One is a stranger naming what the opening is about; a drawn reel is also asked about as a script.
    assert parse.call_count == 6 + 4 * (kind == "animation")
    assert reel["qa"]["frames"]["frames"] == 6
    assert reel["qa"]["frames"]["vision"] is True
    for request in parse.call_args_list:
        if request.kwargs["output_format"] in (Heard, Framings):
            assert request.kwargs["messages"][0]["content"][0]["type"] == "image"

    if kind == "animation":
        assert reel["template_id"] is None and reel["recipe"]["template"] is None
        assert reel["plan_source"] == "brief"
    else:
        assert reel["plan_source"] == "claude"
    assert reel["hook"] == "crispy potatoes"
    beat = reel["recipe"]["beats"][0]
    assert beat["camera"] != "invalid"
    cut = beat["cuts"][0]
    # Text templates print the hook on frame one; free-form (animation) reels keep the
    # writer's own opening words when it wrote some.
    opening = reel["hook"] if kind == "text" else reel["plan"]["beats"][0]["text"]
    assert cut["text"] == opening and cut["framed_by"] == "claude"
    assert beat["visual_source"] == "moving_still" and "steam" in cut["life"]
    assert ("parallax" in cut["life"]) == (kind == "animation")
    sound = reel["recipe"]["sound"]
    assert sound["heard_by"] == ["looked at"] and sound["sounds"]
    assert sound["mode"].startswith("no music")
    captions = client.get(f"/reels/{rid}/captions").text
    assert "Caption A:" in captions and reel["plan"]["captions"][0] in captions
    media = reel["qa"]["media"]
    assert reel["postable"] and (media["width"], media["height"]) == (1080, 1920)
    assert media["has_audio"] and media["mean_volume_db"] > -45
    assert 2.9 <= media["duration"] <= 4.1

    spend = client.get("/spend").json()
    rows = spend["ledger"]
    assert len(rows) == 6 + 3 * (kind == "animation") and all(row["subject"] == rid for row in rows)
    units = {row["purpose"]: row["units"] for row in rows}
    assert units["make_asset"]["images"] == 1
    for purpose in ("plan_reel", "review_script", "check_frames", "hear_scenes", "frame_shots"):
        assert units[purpose]["input_tokens"] == 1000 and units[purpose]["output_tokens"] == 200
    image_usd = 0.0336 + (240 * 0.25 + 60 * 1.50) / 1e6
    expected = (
        image_usd
        + (1 + (kind == "animation")) * (1000 * 2 + 200 * 10) / 1e6
        + (4 + 2 * (kind == "animation")) * (1000 * 0.10 + 200 * 0.50) / 1e6
    ) * 0.79
    assert sum(row["cost_gbp"] for row in rows) == pytest.approx(expected, abs=2e-6)
    assert reel["cost_gbp"] == round(expected, 4)
    assert spend["status"]["reel_cap_gbp"] == 0.10
    left = (0.16 if kind == "animation" else 0.10) - expected  # it is an Informative one
    assert factory.spend.would_allow(left - 0.0005, subject=rid)
    assert not factory.spend.would_allow(left + 0.0005, subject=rid)
