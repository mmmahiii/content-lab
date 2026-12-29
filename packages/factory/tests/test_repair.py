"""A drawn reel's draft that fails its review is repaired, not paid for all over again."""

import pytest
from test_sharpen import BLANK, GOOD, Writer, _plan

from content_lab_factory.reels.ideas import ChosenIdea
from content_lab_factory.reels.planner import (
    PlanContext,
    PlannedBeat,
    ReelPlan,
    Repair,
    _script_tokens,
    apply_repair,
    plan_prompt,
    plan_reel,
    repair_prompt,
)
from content_lab_factory.reels.writing import complaint

WEAK = GOOD.model_copy(update={"payoff": 0, "problem": "Nobody finds out who bought it"})


def _scene(text="", cut="sale two was my mum") -> PlannedBeat:
    beat = _plan().beats[2].model_copy(deep=True)
    beat.text, beat.say, beat.cuts[0].text = text, "it was my mum.", cut
    return beat


FIX = Repair(scenes=[{"keep": 1}, {"keep": 2}, {"scene": _scene()}], payoff="it was mum")


class Repairer(Writer):
    def __init__(self, repairs, *reviews):
        super().__init__([], *reviews)
        self.repairs = list(repairs)

    def structured(self, **kw):
        if kw["output"] is not Repair:
            return super().structured(**kw)
        self.calls.append(kw)
        return self.repairs.pop(0)


def test_only_the_broken_scene_is_written_again():
    writer = Repairer([FIX], WEAK, GOOD)
    plan = writer.write()
    assert plan.beats[:2] == _plan().beats[:2]
    # The scene's text comes from its cuts, so the words still reach the screen.
    assert plan.beats[2].text == plan.beats[2].cuts[0].text == "sale two was my mum"
    assert plan.payoff == "it was mum" and plan.hook == _plan().hook and plan.review == GOOD
    assert WEAK.problem in plan.sent_back[0]
    # The repair fixes flat lines too, so the same model isn't paid for a second pass.
    assert writer.purposes() == [
        "plan_reel", "blind_read", "review_script", "rewrite_script", "blind_read", "review_script",
    ]  # fmt: skip
    call = writer.calls[3]
    assert call["model"] == "claude-sonnet-5-5" and WEAK.problem in call["prompt"]


def test_a_repair_that_makes_no_sense_leaves_the_draft_for_the_last_try():
    writer = Repairer([Repair(scenes=[{"keep": 9}]), FIX], WEAK, GOOD, GOOD)
    plan = writer.write()
    assert plan.review == GOOD and plan.payoff == "it was mum"
    writer = Repairer([Repair(scenes=[]), Repair(scenes=[{}])], WEAK)
    plan = writer.write()
    assert plan.review == WEAK and not plan.review.passed


def test_scenes_can_be_cut_added_and_reordered():
    new = _scene()
    fixed = apply_repair(_plan(), Repair(scenes=[{"keep": 3}, {"scene": new}, {"keep": 1}]))
    old = _plan().beats
    assert fixed.beats == [old[2], new, old[0]]


def test_a_repair_can_remove_the_hook_but_not_what_the_reel_is():
    keep = [{"keep": 1}]
    assert apply_repair(_plan(), Repair(scenes=keep)).hook == _plan().hook
    fixed = apply_repair(_plan(), Repair(scenes=keep, hook="", pinned_comment="", story=""))
    assert fixed.hook == fixed.pinned_comment == "" and fixed.story == _plan().story


@pytest.mark.parametrize("field", [f for f in Repair.model_fields if f != "scenes"])
def test_every_repairable_field_belongs_to_the_plan(field):
    assert field in ReelPlan.model_fields


def test_the_repair_reads_the_brief_and_draft_but_not_what_was_for_inventing_it():
    ctx = PlanContext(
        brief={"kind": "animation", "topic": "first customer"},
        page={"handle": "@nova", "dna": {"voice": "dry", "off_limits": ["crypto"]}},
        recent_hooks=["an old hook"],
    )
    plan = _plan()
    plan.review = WEAK
    plan.idea = ChosenIdea(idea="mum returns the product", passed_over=["a lonely lighthouse"])
    prompt = repair_prompt(BLANK, ctx, plan)
    for needed in ("first customer", "dry", "crypto", "mum returns the product", WEAK.problem,
                   "framed receipt on a gallery wall", "the most valuable thing i own"):  # fmt: skip
        assert needed in prompt
    for spare in ("lighthouse", "an old hook", "OPEN CANVAS", "scroll_stop"):
        assert spare not in prompt
    before = len(plan_prompt(BLANK, ctx) + plan.model_dump_json())
    assert len(prompt) < before


def test_a_low_mark_without_a_reason_still_says_what_is_weak():
    weak = GOOD.model_copy(update={"sendable": 1, "only_this": 1, "density": 1, "glance": 1})
    assert not weak.passed
    assert complaint(weak) == "Weak: density, sendable, glance, only this"


def test_text_reels_are_still_rewritten_whole():
    from test_writing import SPEC, fake_writer

    from content_lab_factory.reels.planner import draft_plan

    draft = draft_plan(SPEC, PlanContext())
    writer = fake_writer(draft, WEAK, draft, GOOD)
    plan_reel(SPEC, PlanContext(), writer=writer)
    assert writer.structured.call_args_list[2].kwargs["output"] is ReelPlan
    assert _script_tokens("", "claude-sonnet-5-5")[1] == 5600


def test_a_strong_script_with_a_suggestion_has_lines_edited_not_a_rewrite():

    from content_lab_factory.reels.planner import _only_lines

    plan = _plan()
    plan.review = GOOD.model_copy(update={"problem": "say the last line plainer"})
    assert _only_lines(plan)
    for review in (GOOD, WEAK, plan.review.model_copy(update={"lands": 1})):
        plan.review = review
        assert not _only_lines(plan)
