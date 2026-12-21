from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image
from pydantic import ValidationError

from content_lab_factory.reels import design, frame_check
from content_lab_factory.reels.planner import PlanContext, ReelPlan, draft_plan, plan_reel
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.reels.writing import ScriptReview
from content_lab_factory.render.captions import CaptionTrack
from content_lab_factory.render.edit import Cut, render_reel


def test_subject_required():
    data = draft_plan(SOFT_LUXURY_POV, PlanContext()).model_dump()
    del data["subject"]
    with pytest.raises(ValidationError, match="subject"):
        ReelPlan.model_validate(data)


@pytest.mark.parametrize(
    ("kind", "subject", "sticker"),
    [
        ("animation", "crispy roast potatoes", "potato"),
        ("text", "rent increases", None),
    ],
)
def test_missing_opening_gets_visible_subject(kind, subject, sticker):
    scenes = [{"beat": 0, "seconds": 3, "lines": ["try this instead"], "media": 0}]
    target = dict(subject=subject, subject_visuals=[subject])
    raw = design.procedural_design(
        scenes, kind=kind, seed=design.creative_seed("r"), reel_id="r", **target
    )
    assert raw["direction"]["subjectLabel"] == subject
    repaired, _ = design.police_design(
        {"scenes": [{"layers": []}]}, scenes, media_count=0, kind=kind, **target
    )
    opening = design.to_props(repaired, media=[])["direction"]
    assert opening["subjectLabel"] == subject
    assert opening.get("subjectSticker") == sticker


def test_still_picture_shows_subject_on_first_frame(tmp_path):
    cover = tmp_path / "frame.jpg"
    cut = Cut(Image.new("RGB", (540, 960), "grey"), 0.2)
    render_reel(
        [cut], CaptionTrack([]), tmp_path / "out.mp4", subject="apple slices", first_frame=cover
    )
    assert not frame_check.check_label(cover, "apple slices")
    assert frame_check.check_label(cover, "crispy potatoes")[0].message == "subject not shown"
    with Image.open(cover) as frame:
        low, high = frame.crop((80, 150, 380, 234)).convert("L").getextrema()
        assert low < 40 and high > 230


def test_critic_rejects_subject_only_in_metadata_and_audio():
    ctx = PlanContext()
    plan = draft_plan(SOFT_LUXURY_POV, ctx)
    plan.subject = plan.cover_text = plan.beats[0].say = "crispy potatoes"
    plan.subject_visuals = plan.captions = ["potatoes"]
    writer = SimpleNamespace(enabled=True, model="fake", structured=Mock(return_value=plan))
    result, _ = plan_reel(SOFT_LUXURY_POV, ctx, writer=writer)
    assert result.review.clear_subject == 0 and not result.review.passed
    assert "subject not shown" in writer.structured.call_args_list[1].kwargs["prompt"]


def test_zero_from_critic_gets_a_rewrite():
    ctx = PlanContext()
    plan = draft_plan(SOFT_LUXURY_POV, ctx)
    good = plan.review
    assert "clear_subject" in ScriptReview.model_json_schema()["required"]
    weak = good.model_copy(update={"clear_subject": 0})
    assert not weak.passed
    writer = SimpleNamespace(
        enabled=True, model="fake", structured=Mock(side_effect=[plan, weak, plan, good])
    )
    result, _ = plan_reel(SOFT_LUXURY_POV, ctx, writer=writer)
    assert result.review.passed
    assert "make the point clear on mute" in writer.structured.call_args_list[2].kwargs["prompt"]


def test_vision_rejects_missing_subject_even_on_long_reel(monkeypatch, tmp_path):
    monkeypatch.setattr(frame_check, "_frames", lambda *_: [tmp_path] * 6)
    monkeypatch.setattr(frame_check, "_pictures", lambda *_: ([], []))
    writer = Mock(spec=["enabled", "structured", "estimate_gbp"], enabled=True)
    writer.estimate_gbp.return_value = 0
    writer.structured.return_value = frame_check.Inspection(subject_shown=False, defects=[])
    plan = SimpleNamespace(beats=[], subject="potatoes", subject_visuals=["potatoes"])
    track = CaptionTrack([])
    assert frame_check._sample_marks(1800, 60, track)[0] < 60
    issues, _ = frame_check.inspect(tmp_path, tmp_path, 60, track, plan, [], writer, "r", "ffmpeg")
    assert issues[0].severity == "blocker" and issues[0].message == "subject not shown"
