"""The last pass over a script that already passed: only its flat lines change, and only when
the edited script passes too. The reel here is one written for Mahi on 2026-12-23."""

from types import SimpleNamespace

import pytest

from content_lab_factory.db import dumps
from content_lab_factory.reels import canvas, history, writing
from content_lab_factory.reels.planner import PlanContext, ReelPlan, plan_reel
from content_lab_factory.reels.writing import BlindRead, LineEdit, LineEdits, ScriptReview

GOOD = ScriptReview(
    makes_sense=2, hook_clear=2, beats_follow=2, payoff=2, voice=2, problem="", unsure_facts=[]
)
BLANK = canvas.open_canvas(canvas.blank_animation())
SCENES = [
    ("a framed receipt on a gallery wall", "the most valuable thing i own", "the most valuable thing i own. $1."),
    ("a phone lights up beside some toast", "1 sale", "then a stranger bought it."),
    ("more receipts pop onto the wall", "they bought my belief", "they didn't just buy the app. they bought my belief."),
]


def _plan() -> ReelPlan:
    return ReelPlan(
        subject="first receipt",
        subject_visuals=["framed receipt"],
        intention="a laugh at how proud you are of the first dollar",
        story="A museum tour of one receipt.",
        reaction="sent to a friend who just launched",
        first_frame="a framed receipt under a spotlight",
        concept="a museum for one receipt",
        hook="the most valuable thing i own. $1.",
        cover_text="the most valuable thing i own",
        beats=[
            {
                "role": f"scene {i}",
                "seconds": 4,
                "text": shown,
                "say": said,
                "shot": {
                    "setting": "gallery",
                    "setting_tags": [],
                    "action": action,
                    "cast_roles": [],
                    "mood_tags": [],
                    "camera": "static",
                },
                "cuts": [{"framing": "medium", "focus": "the wall", "text": shown}],
            }
            for i, (action, shown, said) in enumerate(SCENES, start=1)
        ],
        captions=["one receipt"],
        hashtags=["#founders"],
        pinned_comment="what was yours?",
        alt_text="a receipt in a frame",
        music_mood="none",
        posting_note="",
    )


def _edit(scene, line, instead):
    return LineEdit(scene=scene, line=line, why="could be anyone's", instead=instead)


BELIEF = _edit(3, "they bought my belief", "sale two was my mum")


class Writer:
    model, enabled = "claude-haiku-5-5", True

    def __init__(self, edits, *reviews, left=0.06):
        self.edits, self.reviews, self.calls = edits, list(reviews), []
        self.spend = SimpleNamespace(reel_left_gbp=lambda _: left)

    def structured(self, **kw):
        self.calls.append(kw)
        if kw["output"] is ReelPlan:
            return _plan()
        if kw["output"] is BlindRead:
            return BlindRead(what_happens="a receipt museum", point="a laugh", why_watch="")
        if kw["output"] is LineEdits:
            if isinstance(self.edits, Exception):
                raise self.edits
            return LineEdits(edits=self.edits)
        return self.reviews.pop(0)

    def write(self):
        return plan_reel(BLANK, PlanContext(), writer=self, subject="REEL_test")[0]

    def purposes(self):
        return [c["purpose"] for c in self.calls]


def test_a_flat_line_changes_everywhere_it_is_used_and_is_reviewed_again():
    writer = Writer([BELIEF], GOOD, GOOD)
    plan = writer.write()
    last = plan.beats[2]
    assert last.say == "they didn't just buy the app. sale two was my mum."
    assert last.text == last.cuts[0].text == "sale two was my mum"
    assert [(b.say, b.cuts) for b in plan.beats[:2]] == [(b.say, b.cuts) for b in _plan().beats[:2]]
    assert plan.review == GOOD and [e.instead for e in plan.line_edits] == ["sale two was my mum"]
    assert writer.purposes() == [
        "plan_reel", "blind_read", "review_script", "sharpen_script", "blind_read", "review_script",
    ]
    call = writer.calls[3]
    # The writer's own model, and only what a viewer gets plus the point to protect.
    assert call["model"] == "claude-sonnet-5-5" and "belief" in call["prompt"]
    assert "sent to a friend" not in call["prompt"]


@pytest.mark.parametrize(
    "writer",
    [
        Writer([], GOOD),
        Writer(RuntimeError("busy"), GOOD),
        # The edit broke something the first draft got right.
        Writer([BELIEF], GOOD, GOOD.model_copy(update={"payoff": 0})),
        # Still a pass, but clearly worse than the script it would replace.
        Writer([BELIEF], GOOD, GOOD.model_copy(update={"payoff": 1, "voice": 1})),
        # Not a line in that scene.
        Writer([_edit(1, "they bought my belief", "sale two was my mum")], GOOD),
    ],
)
def test_the_passed_script_is_kept_when_the_last_pass_is_no_help(writer):
    plan = writer.write()
    assert plan.beats == _plan().beats and plan.review == GOOD and not plan.line_edits


def test_one_mark_less_is_not_worse():
    plan = Writer([BELIEF], GOOD, GOOD.model_copy(update={"voice": 1})).write()
    assert [e.instead for e in plan.line_edits] == ["sale two was my mum"]


def test_a_scene_with_text_but_no_cuts_still_shows_its_line_to_the_editor():
    class Bare(Writer):
        def structured(self, **kw):
            answer = super().structured(**kw)
            if kw["output"] is ReelPlan:
                for beat in answer.beats:
                    beat.say, beat.cuts = "", []
            return answer

    writer = Bare([BELIEF], GOOD, GOOD)
    plan = writer.write()
    assert "they bought my belief" in writer.calls[3]["prompt"]
    assert plan.beats[2].text == "sale two was my mum"


def test_a_line_is_found_as_the_editor_saw_it_after_its_dash_became_a_comma():
    class Dashed(Writer):
        def structured(self, **kw):
            answer = super().structured(**kw)
            if kw["output"] is ReelPlan:
                answer.beats[2].cuts[0].text = answer.beats[2].text = "they bought — my belief"
            return answer

    writer = Dashed([_edit(3, "they bought, my belief", "sale two was my mum")], GOOD, GOOD)
    plan = writer.write()
    assert "they bought, my belief" in writer.calls[3]["prompt"]
    assert plan.beats[2].text == plan.beats[2].cuts[0].text == "sale two was my mum"


def test_the_last_pass_never_spends_what_the_rest_of_the_reel_needs():
    writer = Writer([BELIEF], GOOD, left=0.03)
    assert writer.write().beats == _plan().beats
    assert "sharpen_script" not in writer.purposes()


def test_an_opening_line_stays_the_same_on_the_cover_and_in_the_hook():
    edited = writing.apply_edits(
        _plan(), [_edit(1, "the most valuable thing i own", "this receipt is worth more than my car")]
    )
    assert edited is not None
    assert edited.hook == edited.beats[0].say == "this receipt is worth more than my car. $1."
    assert edited.cover_text == edited.beats[0].text == "this receipt is worth more than my car"


def test_an_edit_that_cannot_fit_is_skipped():
    long = "and that is how i knew the whole thing had been worth it all along"
    assert writing.apply_edits(_plan(), [_edit(2, "1 sale", long)]) is None
    assert writing.apply_edits(_plan(), [_edit(9, "1 sale", "2 sales")]) is None


def test_the_writer_never_fills_in_the_edits_and_the_reel_page_shows_them(factory):
    assert "line_edits" not in dumps(ReelPlan.model_json_schema())
    plan = writing.apply_edits(_plan(), [BELIEF]).model_dump()
    row = {"id": "R", "plan": plan, "recipe": {"beats": [{"parts": []}]}}
    lines = {x["label"]: x["value"] for x in history.made_with(factory.db, row)["lines"]}
    assert lines["Lines improved"] == "“they bought my belief” became “sale two was my mum”"


def test_a_strong_rewrite_leaves_enough_to_record_the_voices() -> None:
    from types import SimpleNamespace

    from content_lab_factory.reels import planner

    def writer(left: float) -> SimpleNamespace:
        return SimpleNamespace(spend=SimpleNamespace(reel_left_gbp=lambda _: left))

    assert planner._short_of_voices(writer(0.03), "REEL_0001")
    assert not planner._short_of_voices(writer(0.06), "REEL_0001")
    assert not planner._short_of_voices(writer(0.03), None)


def test_a_good_narrated_script_is_not_written_twice_with_the_pictures_money():
    from types import SimpleNamespace

    from content_lab_factory.reels import planner
    from content_lab_factory.reels.planner import PlanContext

    def writer(left: float) -> SimpleNamespace:
        return SimpleNamespace(spend=SimpleNamespace(reel_left_gbp=lambda _: left))

    told = PlanContext(brief={"kind": "animation", "telling": "informative"})
    assert planner._short_of_pictures(told, writer(0.068), "REEL_0001")
    assert not planner._short_of_pictures(told, writer(0.09), "REEL_0001")
    acted = PlanContext(brief={"kind": "animation", "telling": "characters"})
    assert not planner._short_of_pictures(acted, writer(0.068), "REEL_0001")
