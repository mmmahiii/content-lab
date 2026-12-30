"""Reels need an intention a stranger actually gets (Mahi 2026-12-23 on reel 41)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from content_lab_factory.reels import design, intent, writing
from content_lab_factory.reels.planner import ReelPlan
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.reels.writing import BlindRead, ScriptReview

PLAN = SimpleNamespace(
    intention="saying no to good ideas is the real work",
    beats=[
        SimpleNamespace(say="That one's a good idea.", shot=SimpleNamespace(action="she peels a note off")),
        SimpleNamespace(say="It's coming down anyway.", shot=SimpleNamespace(action="she bins it")),
    ],
)
PICTURES = [Path("a.png"), Path("b.png")]


def look(writer, plan=PLAN):
    return intent.check(writer, plan, PICTURES, [1.0, 4.0], subject="r", seconds=[3, 3])


class Writer:
    enabled = True

    def __init__(self, lands: int) -> None:
        self.lands, self.calls = lands, []

    def estimate_gbp(self, **_kw) -> float:
        return 0.001

    def structured(self, **kw):
        self.calls.append(kw)
        if kw["output"] is intent.Watched:
            # The stranger sees the pictures and hears the voice; never what was meant, nor what
            # the scenes were supposed to show.
            assert "saying no" not in kw["prompt"] and "peels" not in kw["prompt"]
            assert kw["images"] == PICTURES
            assert "Picture 2 (scene 2, 4.0s), voice: It's coming down anyway." in kw["prompt"]
            return intent.Watched(
                pictures=["a woman stands there", "a red blob in the sky"],
                what_happens="a woman points at a screen", point="unclear", why_watch="",
                odd="the blob floats",
            )
        return intent.Match(lands=self.lands, missing="the note's words, her peeling it")


def test_intention_check_reports_a_miss_with_what_to_show() -> None:
    w = Writer(0)
    out = look(w)
    assert out and out["lands"] == 0 and out["stranger"]["point"] == "unclear"
    assert [c["purpose"] for c in w.calls] == ["watch_reel", "intention_check"]
    note = intent.feedback("saying no to good ideas is the real work", out)
    assert "unclear" in note and "the note's words" in note
    assert "a red blob in the sky" in note and "the blob floats" in note
    assert look(SimpleNamespace(enabled=False)) is None


def test_a_fan_pages_viewer_knows_its_heroes() -> None:
    w = Writer(2)
    intent.check(w, PLAN, PICTURES, [1.0, 4.0], subject="r", seconds=[3, 3], audience="Marvel fans")
    assert "is for: Marvel fans" in w.calls[0]["prompt"]


def test_no_check_is_bought_when_nothing_is_left() -> None:
    w = Writer(2)
    out = intent.check(w, PLAN, PICTURES, [1.0, 4.0], subject="r", seconds=[3, 3], budget=0.0)
    assert out and out["lands"] is None and not w.calls


def test_every_shot_is_looked_at_once_it_has_happened() -> None:
    drawn = {"scenes": [{"seconds": 4, "cuts": [2]}, {"seconds": 3}]}
    assert intent.marks(drawn, 10, 70) == [14, 34, 61]
    many = {"scenes": [{"seconds": 1} for _ in range(30)]}
    assert len(intent.marks(many, 30, 900)) == intent.MOST_PICTURES


def test_a_reel_nobody_understands_weighs_more_than_a_small_fault() -> None:
    assert intent.doubt({"lands": 0}) > intent.doubt({"lands": 1}) > intent.doubt({"lands": 2}) == 0
    assert intent.lost({"lands": 1}, cheap=True) and not intent.lost({"lands": 1}, cheap=False)
    assert not intent.lost(None, cheap=True) and not intent.lost({"lands": None}, cheap=True)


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
    assert not ScriptReview(**good, lands=1).passed  # "nearly understood" isn't understood
    assert ScriptReview(**good, lands=2).passed
    assert "intention" in ReelPlan.model_fields
    assert "intention" in writing.FREE_RULES


def test_blind_prompt_hides_the_notes() -> None:
    from content_lab_factory.reels.planner import PlanContext, draft_plan

    plan = draft_plan(SOFT_LUXURY_POV, PlanContext())
    plan.intention = "SECRET INTENTION"
    plan.story = "SECRET STORY"
    prompt = writing.blind_prompt(plan, SOFT_LUXURY_POV)
    assert "SECRET" not in prompt and plan.beats[0].text in prompt


def test_a_narrated_reel_is_read_without_its_stage_directions() -> None:
    """It hears what a viewer hears. Read the pictures' descriptions as well it understood
    everything, and only scripts that said out loud what is drawn passed without them."""

    from content_lab_factory.reels import canvas
    from content_lab_factory.reels.planner import PlanContext, draft_plan

    template = canvas.open_canvas(canvas.blank_animation())
    plan = draft_plan(template, PlanContext())
    for b in plan.beats:
        b.shot.action = "HER LAPTOP IS A TINY COUNTRY"
        b.say = "Day one. A button that is much too heavy for her."
    told = writing.blind_prompt(plan, template)
    assert "much too heavy" in told
    # What the camera sees is there as a picture, never as a note about what it means.
    assert plan.intention not in told or not plan.intention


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

    out = look(Broken(0))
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


def test_a_narrated_reel_is_never_thrown_away_for_its_pictures() -> None:
    missed = {"lands": 0, "stranger": {"point": "unclear"}}
    record = {"intention_check": missed}
    assert intent.verdict(record, "x") and not intent.verdict(record, "x", narrated=True)
    assert intent.warning(record, "x")  # it is still marked for a look
    w = Writer(1)
    intent.check(w, PLAN, PICTURES, [1.0, 4.0], subject="r", seconds=[3, 3], narrated=True)
    assert w.calls[1]["system"] == intent.MATCH + intent.TOLD


def test_a_painted_thing_nobody_recognises_is_named() -> None:
    w = Writer(1)
    asked = w.structured
    w.structured = lambda **kw: (
        intent.DrawnMatch(lands=1, misdrawn=[2, 9]) if kw["output"] is intent.DrawnMatch else asked(**kw)
    )
    seen = intent.check(w, PLAN, PICTURES, [1.0, 4.0], subject="r", seconds=[3, 3], painted={2: "rubber bands"})
    assert seen["misdrawn"] == [2]  # and never a picture that nothing was painted for
