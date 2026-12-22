"""Regressions from the real tomato, pea soup and comic-book reels."""

from dataclasses import replace

from content_lab_factory.assets.maker import build_prompt
from content_lab_factory.assets.resolve import Slot

KITCHEN = {"setting": ["counter", "home kitchen"], "mood": ["cosy"], "shot": ["faceless"]}


def test_missing_dish_does_not_reuse_toast_for_tomatoes(factory, image_file):
    page = factory.pages.require(factory.db.get_setting("kitchen_page_setup"))
    # All shots have the same kitchen and mood. The title alone would match, too.
    setting = "A kitchen with a wooden counter, a sunny window, a bread bin and a blue bowl. "
    toast = setting + "A hand lifts toast out of the toaster."
    tomato = setting + "A hand puts down a red tomato."
    generated = factory.maker.make(
        kind="background",
        description=toast,
        tags=KITCHEN,
        status="approved",
        page_id=page["id"],
    )
    factory.bank.create(
        kind="background",
        title="Tomato sauce",
        tags=KITCHEN | {"dish": ["tomato"]},
        file=image_file(),
        page_id=page["id"],
    )
    slot = Slot(
        role="place", kind="background", page_id=page["id"], description=tomato, tags=KITCHEN
    )
    resolve = factory.resolver.resolve
    res = resolve(slot, any_match=True)
    assert res.decision == "none"
    assert all("no dish" in c.rejected for c in res.candidates)
    assert resolve(slot, can_create=True).decision == "create"
    assert resolve(replace(slot, description=toast)).asset_id == generated["id"]
    with_dish = replace(slot, tags=KITCHEN | {"dish": ["tomato"]})
    assert resolve(with_dish).decision == "reuse"
    assert resolve(replace(with_dish, tags=KITCHEN | {"dish": ["pea soup"]})).decision == "none"


def test_comics_avoid_old_food_prompt_and_reuse_corrected_art(factory, image_file):
    page = factory.pages.create("@papercomics")
    factory.db.set_setting(f"page_niche:{page['id']}", "comics")
    tags = {"shot": ["faceless"], "setting": ["ink texture"]}
    slot = Slot(role="place", kind="background", page_id=page["id"], tags=tags)
    factory.bank.create(
        kind="background",
        title="Ink texture",
        tags=tags,
        file=image_file(),
        page_id=page["id"],
        flags=["unreviewed"],
        provenance={"prompt": "A faceless close-up for a short cooking video: dark ink."},
    )
    assert factory.resolver.resolve(slot, any_match=True).decision == "none"
    art = factory.maker.make(
        kind="background",
        description="Ink texture and a night sky",
        style="moody comic-style backdrop",
        tags=tags,
        page_id=page["id"],
        status="approved",
    )
    prompt = art["provenance"]["prompt"]
    assert "Ink texture and a night sky" in prompt and "never a face" in prompt
    assert "cooking" not in prompt and "food" not in prompt and "photograph" not in prompt
    assert factory.resolver.resolve(slot).asset_id == art["id"]


def test_food_and_medium_are_independent():
    shot = {
        "kind": "background",
        "description": "Hands grating a tomato",
        "tags": KITCHEN | {"dish": ["tomato"]},
    }
    photo = build_prompt(**shot)
    drawing = build_prompt(**shot, style="2D illustrated animation")
    assert "photograph" in photo and "cooking" in photo
    assert "illustration" in drawing and "photograph" not in drawing and "cooking" in drawing


def test_existing_clips_without_picture_briefs_remain_eligible(factory, monkeypatch):
    page_id = factory.db.get_setting("kitchen_page_setup")
    clip = {
        "id": "CLIP_0001",
        "title": "Clean counter",
        "status": "approved",
        "tags": KITCHEN,
        "provenance": {"query": "clean kitchen counter"},
    }

    def list_clips(*, kind, status, **kwargs):
        assert kind == "clip"
        return [clip] if status == "approved" else []

    monkeypatch.setattr(factory.bank, "list", list_clips)
    slot = Slot(role="clip", kind="clip", page_id=page_id, tags=KITCHEN)
    assert factory.resolver.resolve(slot).asset_id == clip["id"]
    with_dish = replace(slot, tags=KITCHEN | {"dish": ["tomato"]})
    assert factory.resolver.resolve(with_dish).decision == "none"


def test_no_picture_budget_never_pulls_in_unrelated_reel(factory, image_file):
    from content_lab_factory.reels.line import PictureBudget
    from content_lab_factory.reels.planner import PlanContext, draft_plan
    from content_lab_factory.reels.spec import SOFT_LUXURY_POV

    for kind in ("background", "scene"):
        factory.bank.create(
            kind=kind,
            title="Yellow boot and paper boat",
            tags={"setting": ["puddle"], "mood": ["rain"]},
            file=image_file(f"{kind}.png"),
            status="approved",
        )
    template = SOFT_LUXURY_POV.model_copy(deep=True)
    ctx = PlanContext()
    beat = draft_plan(template, ctx).beats[0]
    beat.shot.setting_tags = ["kitchen"]
    beat.shot.mood_tags = ["playful"]
    beat.shot.cast_roles = []
    for route in ("scene_still", "background_only"):
        spec = template.beats[0]
        spec.shot.route = route
        visual = factory.line._visual(
            beat, spec, template, ctx, None, "REEL_test", [], PictureBudget(0, 1), retry=True
        )
        assert not visual.used and not visual.source_asset
        assert visual.decisions[-1]["decision"] == "draw"
