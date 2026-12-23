"""Reels need an intention a stranger actually gets (Mahi 2026-12-23 on reel 41)."""

from __future__ import annotations

from types import SimpleNamespace

from content_lab_factory.reels import design, intent, writing
from content_lab_factory.reels.planner import ReelPlan
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.reels.writing import BlindRead, ScriptReview

REEL_41 = {
    "scenes": [
        {
            "beat": 0,
            "seconds": 3.3,
            "background": {"kind": "world", "world": "office", "time": "night"},
            "layers": [
                {"kind": "svg", "markup": "<svg><rect/></svg>"},
                {"kind": "text", "text": "that one's a good idea. it's coming down"},
                {"kind": "character", "action": "point", "actions": [{"action": "sigh"}]},
                {"kind": "captions", "text": "ignored"},
            ],
        }
    ]
}


def test_the_stranger_sees_only_what_is_drawn_and_said() -> None:
    seen = intent.drawn(REEL_41, ["that one's a good idea. it's coming down anyway."])
    assert seen[0]["place"] == "office, night"
    kinds = [x["kind"] for x in seen[0]["on_screen"]]
    assert kinds == ["svg", "text", "character"]  # spoken captions are given as `said`
    assert "no words" in seen[0]["on_screen"][0]["drawing"]
    assert seen[0]["on_screen"][2]["actions"] == ["sigh"]
    assert seen[0]["said"].endswith("anyway.")


class Writer:
    enabled = True

    def __init__(self, lands: int) -> None:
        self.lands, self.calls = lands, []

    def structured(self, **kw):
        self.calls.append(kw)
        if kw["output"] is BlindRead:
            # The stranger never sees the intention.
            assert "saying no" not in kw["prompt"]
            return BlindRead(
                what_happens="a woman points at a screen", point="unclear", why_watch=""
            )
        return intent.Match(lands=self.lands, missing="the note's words, her peeling it")


def test_intention_check_reports_a_miss_with_what_to_show() -> None:
    w = Writer(0)
    out = intent.check(w, "saying no to good ideas is the real work", REEL_41, [""], subject="r")
    assert out and out["lands"] == 0 and out["stranger"]["point"] == "unclear"
    assert [c["purpose"] for c in w.calls] == ["blind_read", "intention_check"]
    note = intent.feedback("saying no to good ideas is the real work", out)
    assert "unclear" in note and "the note's words" in note
    assert intent.check(SimpleNamespace(enabled=False), "x", REEL_41, [], subject="r") is None


def test_critic_checks_the_intention_lands() -> None:
    assert "lands" in ScriptReview.model_json_schema()["required"]
    good = {
        "makes_sense": 2,
        "hook_clear": 2,
        "beats_follow": 2,
        "payoff": 2,
        "voice": 2,
        "problem": "",
        "unsure_facts": [],
    }
    assert not ScriptReview(**good, lands=0).passed
    assert "intention" in ReelPlan.model_fields
    assert "intention" in writing.FREE_RULES


def test_blind_prompt_hides_the_notes() -> None:
    from content_lab_factory.reels.planner import PlanContext, draft_plan

    plan = draft_plan(SOFT_LUXURY_POV, PlanContext())
    plan.intention = "SECRET INTENTION"
    plan.story = "SECRET STORY"
    prompt = writing.blind_prompt(plan, SOFT_LUXURY_POV)
    assert "SECRET" not in prompt and plan.beats[0].text in prompt


def test_long_subjects_are_not_printed_as_a_label() -> None:
    scenes = [{"beat": 0, "seconds": 3, "lines": ["try this"], "media": 0}]
    long = "founder peeling a good idea off a sticky-note wall"
    raw = design.procedural_design(
        scenes,
        kind="text",
        seed=design.creative_seed("r"),
        reel_id="r",
        subject=long,
        subject_visuals=[long],
    )
    assert "subjectLabel" not in raw["direction"]


def test_animals_and_counters_keep_what_makes_them_different() -> None:
    scene = {
        "beat": 0,
        "layers": [
            {"kind": "animal", "species": "cat"},
            {"kind": "counter", "from": 100, "to": 0, "suffix": "%"},
        ],
    }
    seen = intent.drawn({"scenes": [scene]}, [""])[0]["on_screen"]
    assert seen[0]["species"] == "cat"
    assert (seen[1]["from"], seen[1]["to"]) == (100, 0)


def test_long_stranger_answers_are_kept() -> None:
    # On the laptop test, Claude's reads ran past 200-300 characters and were thrown away.
    read = BlindRead(what_happens="x" * 900, point="y" * 600, why_watch="z" * 400)
    assert len(read.point) == 600
    assert intent.Match(lands=1, missing="m" * 800).lands == 1


def test_loops_are_never_marked_down() -> None:
    assert "never\n  mark a payoff down for looping" in writing.CRITIC


def test_free_form_opening_words_are_kept() -> None:
    from content_lab_factory.reels import canvas
    from content_lab_factory.reels.planner import PlanContext, draft_plan, police

    template = canvas.open_canvas(canvas.blank_animation())
    plan = draft_plan(template, PlanContext())
    plan.hook = "first sale! wait. who's... mum?"
    plan.beats[0].text = "first sale!"
    for cut in plan.beats[0].cuts:
        cut.text = ""
    plan.beats[0].cuts[0].text = "first sale!"
    clean, _ = police(plan, template, PlanContext())
    assert clean.beats[0].text == "first sale!"


def test_a_failed_check_is_reported_not_hidden() -> None:
    """Reel 42's second check was cut off and nothing said so."""

    from content_lab_factory.providers.llm import WriterUnavailable

    class Broken(Writer):
        def structured(self, **kw):
            if kw["output"] is intent.Match:
                raise WriterUnavailable("Claude returned an incomplete answer")
            return super().structured(**kw)

    out = intent.check(Broken(0), "peel off the good idea", REEL_41, [""], subject="r")
    assert out == {"lands": None, "why": "Claude returned an incomplete answer"}
    said = intent.warning({"intention_check": out}, "peel off the good idea")
    assert "Could not check" in said


def test_the_warning_is_about_the_design_that_shipped() -> None:
    missed = {"lands": 0, "stranger": {"point": "Unclear."}, "missing": "the words"}
    assert intent.warning({}, "x") == ""
    assert "peel it" in intent.warning({"intention_check": missed}, "peel it")
    # The redraw fixed it.
    fixed = {"intention_check": missed, "intention_redesign": {"lands": 2}}
    assert intent.warning(fixed, "peel it") == ""
    # The redraw fell back, so the first design shipped after all.
    kept = {"intention_check": missed, "intention_redesign": "fell back; kept the first design"}
    assert "Unclear" in intent.warning(kept, "peel it")
