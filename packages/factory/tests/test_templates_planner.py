from __future__ import annotations

from types import SimpleNamespace

import pytest

from content_lab_factory.db import dumps
from content_lab_factory.reels.library import LIBRARY
from content_lab_factory.reels.planner import PlanContext, draft_plan, police, similarity
from content_lab_factory.reels.spec import SOFT_LUXURY_POV, TemplateSpec
from content_lab_factory.reels.templates import TemplateError, draft_from_english


def test_starter_and_library_templates_are_seeded(factory):
    rows = factory.templates.list()
    names = {r["name"] for r in rows}
    assert "Soft-luxury couple POV" in names and "Text thread" in names
    assert "Quiet secret POV" not in names  # the starter already is that template
    from content_lab_factory.reels.cooking import COOKING_LIBRARY

    assert len(rows) == len(LIBRARY) + len(COOKING_LIBRARY)
    starter = next(r for r in rows if r["name"] == "Soft-luxury couple POV")
    spec = factory.templates.spec(starter["id"])
    assert starter["id"] == "TPL_001" and spec.story and spec.beats[0].cuts == 2
    # Seeding again adds nothing, and a library template the user deleted stays deleted.
    factory.templates.ensure_starters()
    assert len(factory.templates.list()) == len(rows)


def test_untouched_old_starter_is_upgraded(factory):
    factory.db.execute("DELETE FROM settings WHERE key = 'builtin_spec:TPL_001'")
    factory.db.execute(
        "UPDATE templates SET spec = ?, description = ? WHERE id = 'TPL_001'",
        (dumps(SOFT_LUXURY_POV.model_dump()), SOFT_LUXURY_POV.summary),
    )
    factory.templates.ensure_starters()
    row = factory.templates.require("TPL_001")
    assert row["version"] == 2 and row["spec"]["story"]


def test_every_library_template_fits_its_own_length():
    for name, spec in LIBRARY:
        assert spec.min_seconds <= spec.target_seconds <= spec.max_seconds + 0.5, name
        assert spec.beats[0].text == "hook" and spec.beats[0].shot.picture == "new", name
        assert spec.example and spec.story, name


def test_template_versions_and_validation(factory):
    t = factory.templates.create(name="Tips", spec=SOFT_LUXURY_POV.model_dump())
    assert t["id"].startswith("TPL_") and t["version"] == 1
    spec = t["spec"] | {"reel_type": "3 tips"}
    t2 = factory.templates.update(t["id"], spec=spec)
    assert t2["version"] == 2 and t2["spec"]["reel_type"] == "3 tips"
    assert factory.templates.update(t["id"], name="Renamed")["version"] == 2
    with pytest.raises(TemplateError):
        factory.templates.create(name="bad", spec={"reel_type": "x", "beats": []})


def test_open_ended_spec_cleans_cameras():
    spec = TemplateSpec.model_validate(
        {
            "reel_type": "claymation story",
            "beats": [{"role": "hook", "seconds": 2, "shot": {"cameras": ["spin", "push_in"]}}],
            "min_seconds": 9,
            "max_seconds": 4,
        }
    )
    assert spec.beats[0].shot.cameras == ["push_in"]
    assert (spec.min_seconds, spec.max_seconds) == (4, 9)


def test_draft_from_english_without_claude():
    spec, source = draft_from_english(
        "15 motivational reels with football clips and big white captions", writer=None
    )
    assert source == "built-in"
    assert spec.text.look == "boxed" and spec.beats[0].text == "hook"


def test_draft_plan_avoids_recent_hooks():
    ctx = PlanContext(
        recent_hooks=["He doesn't know I saw what he wrote in his notes app"], seed="a"
    )
    plans = {
        draft_plan(SOFT_LUXURY_POV, PlanContext(recent_hooks=ctx.recent_hooks, seed=str(i))).hook
        for i in range(15)
    }
    assert "He doesn't know I saw what he wrote in his notes app" not in plans
    assert len(plans) > 1


def test_police_repairs_and_blocks():
    ctx = PlanContext(seed="x")
    plan = draft_plan(SOFT_LUXURY_POV, ctx)
    data = plan.model_dump()
    data["hashtags"] = ["couples", "#couples", "#a b", "#one", "#two", "#three", "#four", "#five"]
    data["beats"][0]["seconds"] = 20.0
    data["beats"][1]["shot"]["camera"] = "spin"
    data["beats"][1]["text"] = "so sweet 😍 #love"
    fixed, findings = police(type(plan).model_validate(data), SOFT_LUXURY_POV, ctx)
    assert fixed.hashtags[0] == "#couples" and len(fixed.hashtags) == 5
    assert sum(b.seconds for b in fixed.beats) <= SOFT_LUXURY_POV.max_seconds + 0.05
    assert fixed.beats[1].shot.camera in SOFT_LUXURY_POV.beats[1].shot.cameras
    assert "😍" not in fixed.beats[1].text and "#" not in fixed.beats[1].text
    assert fixed.beats[0].text == fixed.hook
    assert not [f for f in findings if f.severity == "blocker"]

    data = plan.model_dump()
    data["captions"] = ["In today's video we look at red flag boyfriends"]
    _, findings = police(type(plan).model_validate(data), SOFT_LUXURY_POV, ctx)
    checks = {f.check for f in findings if f.severity == "blocker"}
    assert {"filler", "off_limits"} <= checks

    repeat = PlanContext(recent_hooks=[plan.hook + "!"], seed="x")
    _, findings = police(plan, SOFT_LUXURY_POV, repeat)
    assert any(f.check == "repetition" for f in findings)


def test_similarity():
    assert similarity("He thinks I didn't notice", "he thinks i didnt notice") >= 0.6
    assert similarity("quiet love", "loud gym") == 0


def test_claude_writer_records_spend(factory, config):
    from content_lab_factory.factory import Factory
    from content_lab_factory.providers.llm import answer_schema
    from content_lab_factory.reels.spec import TemplateSpec as TS

    class FakeMessages:
        def create(self, **kwargs):
            # A template is too big for structured outputs: it comes back as a tool call.
            assert "output_format" not in kwargs
            assert kwargs["tool_choice"] == {"type": "auto"}
            assert kwargs["tools"][0]["input_schema"] == answer_schema(TS, "x")
            assert kwargs["fallbacks"] == "default"
            return SimpleNamespace(
                content=[
                    SimpleNamespace(
                        type="tool_use",
                        name=kwargs["tools"][0]["name"],
                        input=SOFT_LUXURY_POV.model_dump(mode="json"),
                    )
                ],
                stop_reason="tool_use",
                model="claude-opus-5-5",
                usage=SimpleNamespace(
                    input_tokens=2000,
                    output_tokens=1000,
                    cache_read_input_tokens=0,
                    cache_creation_input_tokens=0,
                ),
            )

    client = SimpleNamespace(beta=SimpleNamespace(messages=FakeMessages()))
    f = Factory.build(config, llm_client=client)
    f.set_models({"anthropic": "claude-opus-5-5"})  # the one that takes refusal fallbacks
    spec, source = draft_from_english("A soft couple POV reel with a secret hook", writer=f.writer)
    assert source == "claude" and spec.reel_type == SOFT_LUXURY_POV.reel_type
    status = f.spend.status()
    assert status.calls == 1
    assert status.spent_gbp == pytest.approx((2000 * 4 + 1000 * 20) / 1e6 * 0.79)
