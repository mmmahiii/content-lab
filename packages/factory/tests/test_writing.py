"""The writing gate, with no real provider calls or media purchases."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from content_lab_factory.providers.llm import WriterUnavailable
from content_lab_factory.reels.cooking import COOKING_LIBRARY
from content_lab_factory.reels.planner import (
    PlanContext,
    ReelPlan,
    draft_plan,
    plan_prompt,
    plan_reel,
    police,
)
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.reels.writing import ScriptReview, review_prompt
from content_lab_factory.spend import SpendBlocked
from content_lab_factory.studio.formats import demo_templates

GOOD = ScriptReview(
    makes_sense=2, hook_clear=2, beats_follow=2, payoff=2, voice=2, problem="", unsure_facts=[]
)
WEAK = GOOD.model_copy(update={"payoff": 0, "problem": "The question is never answered"})
SPEC = SOFT_LUXURY_POV


def fake_writer(*outputs, model="claude-haiku-5-5"):
    return SimpleNamespace(model=model, enabled=True, structured=Mock(side_effect=outputs))


def test_rewrite_is_bounded_scored_and_uses_the_same_budget():
    ctx = PlanContext()
    first = draft_plan(SPEC, ctx)
    second = draft_plan(SPEC, PlanContext(seed="another"))
    writer = fake_writer(first, WEAK, second, GOOD)
    plan, _ = plan_reel(SPEC, ctx, writer=writer, subject="REEL_test")
    calls = [c.kwargs for c in writer.structured.call_args_list]
    assert [c["purpose"] for c in calls] == [
        "plan_reel",
        "review_script",
        "rewrite_script",
        "review_script",
    ]
    # Draft and first rewrite on the script model (Sonnet); the critic stays on Haiku.
    assert [c["model"] for c in calls] == [
        "claude-sonnet-5-5",
        "claude-haiku-5-5",
        "claude-sonnet-5-5",
        "claude-haiku-5-5",
    ]
    assert all(c["subject"] == "REEL_test" for c in calls)
    assert WEAK.problem in calls[2]["prompt"]
    assert plan.review == GOOD and plan.story == second.story
    assert "review" not in ReelPlan.model_json_schema()["properties"]
    assert ReelPlan.model_validate(plan.model_dump()).review == GOOD


@pytest.mark.parametrize("model", ["claude-sonnet-5-5", "claude-opus-5-5", "gpt-6-luna"])
def test_explicit_writer_is_respected(model):
    ctx = PlanContext()
    writer = fake_writer(draft_plan(SPEC, ctx), GOOD, model=model)
    plan_reel(SPEC, ctx, writer=writer)
    assert writer.structured.call_args_list[0].kwargs["model"] == model
    assert writer.structured.call_args.kwargs["model"] == (
        "claude-haiku-5-5" if model.startswith("claude") else model
    )


@pytest.mark.parametrize(
    "failure",
    [
        WEAK,
        GOOD.model_copy(update={"unsure_facts": ["unconfirmed debut"]}),
        WriterUnavailable("offline"),
        SpendBlocked("limit", reason="reel_cap"),
    ],
)
def test_unapproved_script_stops_before_visuals(factory, monkeypatch, failure):
    plan = draft_plan(SPEC, PlanContext())
    writer = fake_writer(
        plan, WEAK, plan.model_copy(deep=True), WEAK, plan.model_copy(deep=True), failure
    )
    monkeypatch.setattr(factory.line, "writer", writer)
    make = Mock(side_effect=AssertionError("bought an image"))
    monkeypatch.setattr(factory.maker, "make", make)
    t = factory.templates.create(name="Review", spec=SPEC)
    [rid] = factory.line.queue(template_id=t["id"], run=False)
    row = factory.line.make(rid)
    assert row["status"] == "failed" and row["package_dir"] is None
    assert any(f["check"] == "script" for f in row["qa"]["findings"])
    assert writer.structured.call_count == 6
    make.assert_not_called()


def test_uncertain_claim_and_missing_citation_cannot_pass_as_trivia():
    template = dict(demo_templates())["Did you know (serif facts, comics)"]
    ctx = PlanContext(page={"handle": "@dcfan.lore"})
    draft = draft_plan(template, ctx)
    draft.unsure_facts = ["maybe issue 30"]
    _, findings = police(draft, template, ctx)
    assert any(f.check == "facts" and f.severity == "blocker" for f in findings)
    draft.unsure_facts = []
    draft.fact_checks = []
    writer = fake_writer(draft, draft, draft)
    result, _ = plan_reel(template, ctx, writer=writer)
    assert "primary work" in result.review.problem
    assert not result.review.passed


def test_critic_sees_real_cut_text_and_reused_picture():
    _, template = COOKING_LIBRARY[0]
    ctx = PlanContext()
    plan = draft_plan(template, ctx)
    plan.beats[1].shot.action = "a tray beside the oven"
    plan.beats[2].shot.action = "fictional new shot"
    plan.beats[2].cuts[0].text = "stop here and flip them"
    clean, _ = police(plan, template, ctx)
    prompt = review_prompt(clean, template, ctx)
    assert "stop here and flip them" in prompt
    assert prompt.count("a tray beside the oven") == 2
    assert "fictional new shot" not in prompt


def test_page_rules_apply_even_to_generic_templates_and_learned_shapes():
    template = dict(demo_templates())["Animated explainer (any page)"]
    ctx = PlanContext(
        page={"handle": "@faceless.kitchen"},
        brief={"kind": "animation", "topic": "tacos", "angle": "Secret hook: crispy shells"},
    )
    prompt = plan_prompt(template, ctx)
    assert "measured quantities" in prompt and "oven °C" in prompt and "Animation," in prompt
    assert "Secret hook:" not in prompt and "crispy shells" in prompt
    ctx.page = {"handle": "@marvelfan.lore"}
    assert "No invented trivia" in plan_prompt(template, ctx)
    ctx.page = {"handle": "@visionary.frames"}
    assert "visible obstacle" in plan_prompt(template, ctx)


def test_no_key_cannot_turn_a_template_direction_into_a_script():
    template = dict(demo_templates())["Myth vs fact (comics)"]
    ctx = PlanContext(brief={"topic": "an unverified rumour"})
    draft, _ = plan_reel(template, ctx, writer=None)
    _, flags = police(draft, template, ctx)
    assert "Missing Claude key" in draft.review.problem
    assert not draft.review.passed and any(f.severity == "blocker" for f in flags)
    assert not any(
        b.text_hint and b.text_hint == x.text
        for b, x in zip(template.beats, draft.beats, strict=True)
    )


def test_truncated_review_keeps_estimate_and_releases_reservation(factory):
    writer = factory.writer.claude
    writer.enabled = True
    writer._client = Mock()
    writer._client.beta.messages.parse.side_effect = lambda **kw: ScriptReview.model_validate_json(
        "{"
    )
    with pytest.raises(WriterUnavailable):
        writer.structured(
            purpose="review_script",
            system="review",
            prompt="test",
            output=ScriptReview,
            max_tokens=2400,
            estimate_input_tokens=4000,
            subject="REEL_test",
        )
    assert factory.spend.reserved_gbp() == 0
    # Asked twice: a cut-off answer gets one more try with three times the room.
    assert factory.spend.spent_on("REEL_test") == pytest.approx(
        writer.estimate_gbp(input_tokens=4000, output_tokens=2400)
        + writer.estimate_gbp(input_tokens=4000, output_tokens=3 * 2400),
        abs=1e-6,
    )


def test_no_review_budget_does_not_approve_an_unchecked_paid_script(factory):
    writer = factory.writer.claude
    writer.enabled = True
    writer._client = Mock()
    data = draft_plan(SPEC, PlanContext()).model_dump()
    writer._client.beta.messages.create.return_value = SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", name="answer", input=data)],
        model="claude-sonnet-5-5",
        usage=SimpleNamespace(input_tokens=8000, output_tokens=5600),
    )
    factory.spend.set_reel_cap(0.057)
    plan, _ = plan_reel(SPEC, PlanContext(), writer=writer, subject="REEL_limit")
    writer._client.beta.messages.create.assert_called_once()
    writer._client.beta.messages.parse.assert_not_called()
    assert not plan.review.passed
    assert "unavailable" in plan.review.problem
    assert 0 < factory.spend.spent_on("REEL_limit") <= 0.057
    assert factory.spend.reserved_gbp() == 0


def test_script_gate_never_falls_back_when_paused():
    writer = fake_writer(SpendBlocked("paused", reason="paused"))
    with pytest.raises(SpendBlocked, match="paused"):
        plan_reel(SPEC, PlanContext(), writer=writer, subject="REEL_test")


@pytest.mark.parametrize(
    "line",
    [
        "in that moment i realised",
        "season to taste",
        "cook for three minutes",
        "mix in 50g feta",
        "hear that crunch?",
        "hot take: beans win",
        "bake at 180°C",
        "add 2 tbsp olive oil",
        "this is what i put on my toast today",
    ],
)
def test_bookish_cut_gets_one_targeted_edit_before_review(line):
    _, template = COOKING_LIBRARY[0]
    ctx = PlanContext()
    first = draft_plan(template, ctx)
    good = first.model_copy(deep=True)
    first.beats[1].cuts[-1].text = line
    good.captions[0] = "Cook 150g peas for three minutes until tender. Season to taste."
    writer = fake_writer(first, good, GOOD)
    plan, _ = plan_reel(template, ctx, writer=writer, subject="REEL_food")
    calls = [c.kwargs for c in writer.structured.call_args_list]
    assert [c["purpose"] for c in calls] == ["plan_reel", "rewrite_script", "review_script"]
    assert line in calls[1]["prompt"]
    assert plan.review.passed and plan.captions == good.captions
    assert not any(f.check == "voice" for f in police(plan, template, ctx)[1])


def test_repeated_bad_hook_stops_after_one_edit():
    ctx = PlanContext()
    plan = draft_plan(SPEC, ctx)
    plan.hook = "little did he know"
    writer = fake_writer(plan, plan.model_copy(deep=True))
    result, _ = plan_reel(SPEC, ctx, writer=writer)
    assert writer.structured.call_count == 2
    assert not result.review.passed
    assert any(f.check == "voice" and f.severity == "blocker" for f in police(result, SPEC, ctx)[1])


def test_critic_can_reject_short_but_flat_lines_once():
    ctx = PlanContext()
    plan = draft_plan(SPEC, ctx)
    flat = GOOD.model_copy(update={"voice": 0, "problem": "This reads like an essay"})
    writer = fake_writer(plan, flat, plan.model_copy(deep=True), flat)
    result, _ = plan_reel(SPEC, ctx, writer=writer)
    assert writer.structured.call_count == 4
    assert not result.review.passed


def test_offline_hook_bank_stays_inside_the_screen_limit():
    ctx = PlanContext()
    for _ in range(10):
        plan = draft_plan(SPEC, ctx)
        assert not [f for f in police(plan, SPEC, ctx)[1] if f.check == "voice"]
        ctx.recent_hooks.append(plan.hook)
    assert len(set(ctx.recent_hooks)) == 10


def test_spoken_limit_is_per_cut_and_recipe_rules_follow_the_page():
    _, template = COOKING_LIBRARY[0]
    ctx = PlanContext(page={"handle": "@faceless.kitchen"})
    plan = draft_plan(template, ctx)
    a, b = plan.beats[1].cuts
    a.text = "wait, where did the juice go?"
    b.text = "right through the sieve"
    _, flags = police(plan, template, ctx)
    assert not any(f.check == "voice" for f in flags)
    prompt = plan_prompt(template, ctx)
    assert "amounts, heat, time" not in prompt
    assert '"words_per_line": 8' in prompt
    assert '"words_per_hook": 8' in prompt
    assert "post caption or pinned comment" in prompt

    generic = dict(demo_templates())["Animated explainer (any page)"]
    plan = draft_plan(generic, ctx)
    plan.beats[1].cuts[0].text = "add 50g feta"
    assert any(f.check == "voice" for f in police(plan, generic, ctx)[1])
    ctx.page = {"handle": "@dcfan.lore"}
    plan.beats[1].cuts[0].text = "check issue 38"
    assert not any(f.check == "voice" for f in police(plan, generic, ctx)[1])


@pytest.mark.parametrize(
    ("kind", "purpose"),
    [("text", "plan_reel"), ("animation", "plan_reel"), ("text", "rewrite_script")],
)
def test_script_tool_and_api_failure(factory, kind, purpose):
    import anthropic
    import httpx

    from content_lab_factory.providers.llm import answer_schema

    claude = factory.writer.claude
    claude.enabled = True
    claude._client = Mock()
    error = anthropic.BadRequestError(
        "private-request-data",
        response=httpx.Response(400, request=httpx.Request("POST", "https://example.org")),
        body={"error": {"message": "Schema is too complex."}},
    )
    call = claude.client.beta.messages.create
    call.side_effect = error
    claude.client.beta.messages.parse.side_effect = error
    if purpose == "rewrite_script":
        with pytest.raises(WriterUnavailable, match="Schema is too complex"):
            claude.structured(purpose=purpose, system="s", prompt="p", output=ReelPlan)
    else:
        template = factory.templates.create(name="Test", spec=SPEC)
        [rid] = factory.line.queue(
            template_id=template["id"] if kind == "text" else None,
            brief={"kind": kind, "topic": "new topic"},
            run=False,
        )
        row = factory.line.make(rid)
        assert row["status"] == "failed" and not row["plan"]
        assert row["error"] == "Claude (HTTP 400) — Schema is too complex."
        assert row["qa"]["findings"][0]["message"] == row["error"]
    call.assert_called_once()
    assert call.call_args.kwargs["tools"][0]["input_schema"] == answer_schema(ReelPlan, purpose)
    # An animation asks for ideas first. Failing there never stops the script being tried.
    assert claude.client.beta.messages.parse.call_count == (kind == "animation")
    assert factory.spend.reserved_gbp() == 0


def test_budget_block_names_provider_and_limit_without_saving_a_hook(factory):
    factory.spend.set_reel_cap(0.01)
    factory.writer.claude.enabled = True
    factory.writer.claude._client = Mock()
    [rid] = factory.line.queue(template_id=None, brief={"kind": "animation"}, run=False)
    row = factory.line.make(rid)
    assert row["status"] == "failed" and not row["plan"]
    assert "Claude" in row["error"] and "1.0p per-reel limit" in row["error"]
    assert row["qa"]["findings"][0]["message"] == row["error"]
    factory.writer.claude.client.beta.messages.create.assert_not_called()


def test_a_rewrite_the_cap_cant_afford_drops_to_the_editor():
    from content_lab_factory.spend import SpendBlocked

    ctx = PlanContext()
    first, second = draft_plan(SPEC, ctx), draft_plan(SPEC, PlanContext(seed="b"))
    writer = fake_writer(first, WEAK, SpendBlocked("cap", reason="reel_cap"), second, GOOD)
    plan, _ = plan_reel(SPEC, ctx, writer=writer, subject="REEL_test")
    models = [c.kwargs["model"] for c in writer.structured.call_args_list]
    assert models[2:4] == ["claude-sonnet-5-5", "claude-haiku-5-5"]
    assert plan.review == GOOD
