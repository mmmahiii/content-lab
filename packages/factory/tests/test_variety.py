from content_lab_factory.reels.planner import PlanContext, draft_plan, plan_prompt, police
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.reels.variety import duplicate


def test_new_hook_does_not_disguise_same_reel():
    plan = draft_plan(SOFT_LUXURY_POV, PlanContext())
    old = plan.model_dump()
    ctx = PlanContext(previous={"R1": old})
    assert old["concept"][:30] in plan_prompt(SOFT_LUXURY_POV, ctx)
    plan.hook = "Entirely different words"
    assert any(
        f.check == "near_duplicate" and "R1" in f.message
        for f in police(plan, SOFT_LUXURY_POV, ctx)[1]
    )
    assert not duplicate({"subject": old["subject"], "concept": "Another idea"}, ctx.previous)


def test_only_live_and_finished_reels_reserve_hooks(factory):
    line = factory.line
    template = factory.templates.create(name="Test", spec=SOFT_LUXURY_POV)
    *others, current = line.queue(template_id=template["id"], count=5, run=False)
    for rid, status in zip(others, ("failed", "killed", "queued", "ready"), strict=True):
        line._set(rid, status=status, plan={"hook": status})
    ctx = line._context(SOFT_LUXURY_POV, None, current)
    assert set(ctx.recent_hooks) == {"queued", "ready"}
    assert set(ctx.previous) == set(others[2:])
