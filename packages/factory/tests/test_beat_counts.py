"""Exercise the actual three- and five-beat templates through the design handoff."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image

from content_lab_factory.reels import design, line
from content_lab_factory.reels.planner import (
    PlanContext,
    default_cuts,
    draft_plan,
    plan_prompt,
    plan_reel,
    police,
)
from content_lab_factory.reels.spec import TemplateSpec
from content_lab_factory.reels.writing import ScriptReview
from content_lab_factory.render import designed
from content_lab_factory.studio.formats import ensure_demo_templates


@pytest.fixture(params=["TPL_028", "TPL_016"])
def template(factory, request):
    ensure_demo_templates(factory.templates, factory.db)
    spec = TemplateSpec.model_validate(factory.templates.require(request.param)["spec"])
    assert len(spec.beats) == {"TPL_028": 3, "TPL_016": 5}[request.param]
    return spec


def script(template):
    plan = draft_plan(template, PlanContext())
    plan.review = None
    plan.fact_checks = ["Primary work"]
    plan.hook = "What changed?"
    plan.payoff = "the full answer"
    for i, beat in enumerate(plan.beats):
        beat.text = plan.hook if not i else f"step {i}"
        if i == len(plan.beats) - 1:
            beat.text = plan.payoff
        beat.cuts = default_cuts(len(beat.cuts), beat.text, beat.shot.action)
    plan.logic = [beat.text for beat in plan.beats]
    return plan


def short_plan(template):
    short = script(template)
    del short.beats[-2]
    del short.logic[-2]
    return short


def long_plan(template):
    long = script(template)
    for text in ("one clue", "another clue"):
        extra = long.beats[-1].model_copy(deep=True)
        extra.text = text
        extra.cuts = [] if text == "one clue" else default_cuts(1, text, "clue")
        long.beats.insert(-1, extra)
        long.logic.insert(-1, text)
    return long


def writer(*responses):
    return SimpleNamespace(
        enabled=True, model="claude-haiku-5-5", structured=Mock(side_effect=responses)
    )


def test_prompt_names_every_role_and_final_payoff(template):
    prompt = plan_prompt(template, PlanContext())
    assert f"exactly {len(template.beats)} beats" in prompt
    assert ", ".join(b.role for b in template.beats) in prompt
    assert f"last beat (beat {len(template.beats)}, {template.beats[-1].role})" in prompt
    assert "complete payoff on screen" in prompt


def test_bad_second_reply_keeps_ending_without_another_purchase(template):
    short = short_plan(template)
    fake = writer(short, short.model_copy(deep=True))
    plan, _ = plan_reel(template, PlanContext(), writer=fake)
    assert fake.structured.call_count == 2
    assert not plan.review.passed
    for draft in [plan, short_plan(template)]:
        clean, findings = police(draft, template, PlanContext())
        assert any(f.check == "structure" and f.severity == "blocker" for f in findings)
        assert [b.text for b in clean.beats].count(plan.payoff) == 1
        assert clean.beats[-1].text == plan.payoff


@pytest.mark.parametrize("too_many", [True, False])
def test_all_lines_reach_design(template, factory, monkeypatch, tmp_path, too_many):
    ctx = PlanContext()
    good = ScriptReview(
        makes_sense=2, hook_clear=2, beats_follow=2, payoff=2, voice=2, problem="", unsure_facts=[]
    )
    original = long_plan(template) if too_many else script(template)
    expected = [b.text for b in original.beats]
    fake = writer(original, good) if too_many else writer(short_plan(template), original, good)
    plan, _ = plan_reel(template, ctx, writer=fake)
    assert plan.review.passed
    purposes = [call.kwargs["purpose"] for call in fake.structured.call_args_list]
    assert purposes == ["plan_reel"] + ([] if too_many else ["rewrite_script"]) + ["review_script"]
    if not too_many:
        assert "before the ending" in fake.structured.call_args_list[1].kwargs["prompt"]
    clean, findings = police(plan, template, ctx)
    assert not [f for f in findings if f.severity == "blocker"]
    assert [b.role for b in clean.beats] == [s.role for s in template.beats]
    assert len(clean.logic) == len(template.beats)
    assert clean.beats[-1].text.endswith(plan.payoff)
    assert [len(b.cuts) for b in clean.beats] == [s.cuts for s in template.beats]
    assert police(original, template, ctx)[0].beats == clean.beats

    visuals = [
        line.BeatVisual(Image.new("RGB", (24, 32)), "clip", clip=tmp_path / "fake.mp4")
        for _ in clean.beats
    ]
    cuts, _, records = factory.line._edit(
        clean,
        template,
        visuals,
        beat=0.5,
        reel_id="test",
        work=tmp_path,
        hearing=Mock(result=Mock(return_value=[([], "planned") for _ in visuals])),
    )
    visuals[0] = line.BeatVisual(Image.new("RGB", (24, 32)), "background_only")
    monkeypatch.setattr(designed, "available", lambda: True)
    # Return an empty design to exercise the real missing-line repair as well.
    director = Mock(return_value=({"scenes": []}, "fake", {}))
    monkeypatch.setattr(design, "design_reel", director)
    monkeypatch.setattr(
        factory.line._plates, "render", lambda *a, **kw: ([{"src": "test.mp4"} for _ in visuals], 0)
    )
    monkeypatch.setattr(line, "render_designed", lambda *a, **kw: {})
    result = factory.line._designed(
        clean,
        template,
        None,
        "test",
        ctx,
        visuals,
        cuts,
        records,
        tmp_path,
        tmp_path / "test.mp4",
        Mock(result=Mock(return_value=(None, {}))),
    )
    assert result["rendered"], result
    scenes = director.call_args.kwargs["scenes"]
    assert not scenes[0]["has_media"] and "plain gradient" in scenes[0]["picture"]
    assert scenes[1]["has_media"] and "video clip" in scenes[1]["picture"]
    lines = [text for scene in scenes for text in scene["lines"]]
    assert ", ".join(lines) == ", ".join(expected)
    assert lines[-1].endswith(plan.payoff)

    saved = json.loads((tmp_path / "design.json").read_text())
    for scene, spec in zip(saved["scenes"], scenes, strict=True):
        shown = " ".join(layer.get("text", "") for layer in scene["layers"])
        assert all(text in shown for text in spec["lines"])


def test_extra_cut_cannot_hide_the_payoff(template):
    plan = script(template)
    last = plan.beats[-1]
    last.cuts = default_cuts(len(last.cuts) + 1, "final clue", "clue")
    last.cuts[-1].text = plan.payoff
    clean, _ = police(plan, template, PlanContext())
    assert clean.beats[-1].text.endswith(plan.payoff)
    assert "final clue" in clean.beats[-1].text
    assert len(clean.beats[-1].cuts) == template.beats[-1].cuts
