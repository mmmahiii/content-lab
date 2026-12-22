"""The first split second (Mahi 2026-12-22): a viewer should know what a reel is about
before reading a word, and hooks must be specific to this reel."""

from __future__ import annotations

from content_lab_factory.reels import writing
from content_lab_factory.reels.planner import PlanContext, draft_plan
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.reels.writing import ScriptReview


def test_abstract_subjects_are_caught_but_things_are_not() -> None:
    # Reel 40's subject: an idea with nothing to draw.
    assert writing.abstract_subject("founder's unfilmed in-between hours")
    assert writing.abstract_subject("the little moments")
    assert not writing.abstract_subject("a founder's cold coffee")
    assert not writing.abstract_subject("crispy roast potatoes")
    assert not writing.abstract_subject("3 a.m. emails")


def test_frame_one_must_show_the_subject() -> None:
    plan = draft_plan(SOFT_LUXURY_POV, PlanContext())
    plan.subject = "cold coffee"
    plan.subject_visuals = ["mug of cold coffee"]
    plan.first_frame = "a hand slapping a laptop"
    for beat in plan.beats:
        beat.text = ""
        beat.shot.setting = "office"
        beat.shot.action = "typing"
        for cut in beat.cuts:
            cut.text = ""
    assert not writing.opens_on_subject(plan)
    plan.first_frame = "a full mug of coffee, skin on top, next to the laptop"
    assert writing.opens_on_subject(plan)


def test_critic_scores_the_glance_and_specificity() -> None:
    schema = ScriptReview.model_json_schema()
    assert {"glance", "only_this"} <= set(schema["required"])
    base = {
        "makes_sense": 2,
        "hook_clear": 2,
        "beats_follow": 2,
        "payoff": 2,
        "voice": 2,
        "problem": "",
        "unsure_facts": [],
    }
    assert ScriptReview(**base).passed
    assert not ScriptReview(**base, glance=0).passed
    assert not ScriptReview(**base, only_this=0).passed
    assert writing.rejection("x").glance == 0


def test_learned_openings_reach_the_writer() -> None:
    ctx = PlanContext(
        feed_openings=[{"hook": "x", "first_frame": "a burnt pan, smoke", "why": "instant"}]
    )
    assert "a burnt pan, smoke" in ctx.ideas()
    assert "half second" in writing.FREE_RULES


def test_eyes_openings_pair_hooks_with_frames() -> None:
    from content_lab_factory.eyes import EyesStore as Eyes

    class Fake(Eyes):
        def __init__(self) -> None:
            pass

        def list(self, limit: int = 200, **_):  # type: ignore[override]
            return [
                {
                    "status": "read",
                    "weight": 2,
                    "reading": {
                        "hook_text": "pan on fire?",
                        "first_frame": "a pan in flames",
                        "why_it_works": "danger",
                    },
                },
                {
                    "status": "read",
                    "weight": 1,
                    "reading": {"hook_text": "no frame", "first_frame": ""},
                },
            ]

    out = Fake().openings_for("")
    assert out == [{"hook": "pan on fire?", "first_frame": "a pan in flames", "why": "danger"}]


def test_openings_keep_the_niche_of_the_chosen_sighting() -> None:
    from content_lab_factory.eyes import EyesStore

    class Fake(EyesStore):
        def __init__(self) -> None:
            pass

        def list(self, limit: int = 200, **_):  # type: ignore[override]
            same = "you are doing it wrong"
            return [
                {
                    "status": "read",
                    "weight": 9,
                    "reading": {
                        "hook_text": same,
                        "niche": "couples",
                        "first_frame": "a couple arguing",
                    },
                },
                {
                    "status": "read",
                    "weight": 1,
                    "reading": {
                        "hook_text": same,
                        "niche": "cooking",
                        "first_frame": "a soggy chip",
                    },
                },
            ]

    out = Fake().openings_for("", niche="cooking")
    assert [o["first_frame"] for o in out] == ["a soggy chip"]
