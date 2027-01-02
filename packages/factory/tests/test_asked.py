"""What the owner typed is what the reel tells (asked.py)."""

import pytest
from test_facts import SAID, shelf
from test_facts import Writer as FactsWriter
from test_ideas import Writer
from test_sharpen import GOOD, _plan

from content_lab_factory.reels import asked, facts
from content_lab_factory.reels.asked import Compared, Point
from content_lab_factory.reels.facts import Claim, Claims, Rewrite, Rewrites, Verdict, Verdicts
from content_lab_factory.reels.planner import PlanContext, Repair, RepairedScene, _told_lines, fact_findings
from content_lab_factory.reels.writing import ScriptReview

ASKED = "how the first receipt you frame is about belief and every later one is about money"


def _said(*lines, point="first is belief, later ones are money"):
    return Compared(points=[Point(point=point, lines=list(lines))])


class Comparing(Writer):
    """The script writer, with each comparison answered in turn."""

    def __init__(self, *found, **kw):
        super().__init__(**kw)
        self.found = list(found)

    def structured(self, **kw):
        answer = super().structured(**kw)
        if kw["output"] is Compared:
            return self.found.pop(0)
        if kw["output"] is Repair:
            return Repair(scenes=[RepairedScene(keep=n) for n in range(1, len(_plan().beats) + 1)])
        return answer


def test_a_brief_that_says_what_to_tell_is_not_swapped_for_another_idea():
    writer = Comparing(_said(1))
    plan = writer.write(PlanContext(brief={"topic": ASKED, "kind": "animation"}))
    assert writer.call("reel_ideas") is None and writer.call("pick_idea") is None and plan.idea is None
    assert f"<<<{ASKED}>>>" in writer.call("plan_reel")["prompt"]
    assert ASKED in writer.call("compare_asked")["prompt"]
    assert "unlike the obvious take" not in writer.call("plan_reel")["prompt"]
    assert writer.call("rewrite_script") is None and plan.review.passed


def test_a_missing_point_is_put_back_before_the_script_is_used():
    writer = Comparing(_said(), _said(2))
    plan = writer.write(PlanContext(brief={"topic": ASKED, "kind": "animation"}))
    asks = writer.call("rewrite_script")["prompt"]
    assert "first is belief, later ones are money" in asks and f"<<<{ASKED}>>>" in asks
    assert plan.review.passed and not plan.review.left_out


def test_the_draft_that_tells_more_of_what_was_asked_is_used():
    writer = Comparing(_said(), _said(1), _said(1), _said(1))
    weaker = GOOD.model_copy(update={"density": 1, "glance": 1, "voice": 1, "payoff": 1})
    real, reviews = writer.structured, [GOOD, weaker, weaker]
    writer.structured = lambda **kw: (real(**kw), reviews.pop(0).model_copy())[1] if kw["output"] is ScriptReview else real(**kw)
    plan = writer.write(PlanContext(brief={"topic": ASKED, "kind": "animation"}))
    assert not plan.review.left_out


def test_a_bare_subject_still_gets_ideas():
    assert not asked.says_what("your first sale")
    assert "different angle" in asked.line("your first sale")
    assert asked.compare(Writer(), "first sale", ["a line"], subject=None) is None


def test_a_comparison_that_fails_never_loses_the_script():
    writer = Writer(fails="compare_asked")
    plan = writer.write(PlanContext(brief={"topic": ASKED, "kind": "animation"}))
    assert plan.review.passed and not plan.review.left_out


def test_the_reviewer_is_never_asked_what_was_left_out():
    assert "left_out" not in ScriptReview.model_json_schema()["properties"]


def test_what_is_still_missing_is_said_on_the_reel():
    plan = _plan().model_copy(update={"left_out": ["later ones are about money"], "read_as": "sun and moon letters"})
    told = [(f.severity, f.message) for f in fact_findings(plan)]
    assert told[0] == ("blocker", "You asked for this and the reel doesn't say it: “later ones are about money”.")
    assert told[1][0] == "warning" and "sun and moon letters" in told[1][1]


LINES = ["it has 14 verses", "the ones ending in nun talk about this world"]


def _claims(line=2, serious=True):
    return Claims(claims=[Claim(line=line, claim="nun verses are about the world", serious=serious, look_up=[])])


UNSURE = Verdicts(verdicts=[Verdict(claim=1, verdict="unsure", source_words="", actually="")])


def _settle(writer, keeps):
    return facts.settle(
        writer, list(LINES),
        lines_of=lambda item: [facts.Line("said", t) for t in item],
        edit=lambda item, swaps: [t for was in item if (t := swaps.get(was, was))],
        subject="R", fetch=lambda _: None, can_cut=True, owned=frozenset(LINES[1:]), keeps=keeps,
    )  # fmt: skip


@pytest.mark.parametrize("kept", [True, False])
def test_the_facts_check_never_takes_the_owners_point_out(kept):
    new = "look at the nun ones: this world, again and again"
    writer = FactsWriter(
        _claims(), UNSURE, Rewrites(correct_after_all=[], rewrites=[Rewrite(line=2, instead=new)]),
        *([_claims(), UNSURE] if kept else []),
    )  # fmt: skip
    after, check = _settle(writer, lambda item: kept)
    assert after == [LINES[0], new if kept else LINES[1]]
    # It is asked about once, never cut, and the doubt is on the reel.
    assert [c["purpose"] for c in writer.calls].count("fix_facts") == 1
    assert '"asked_for"' in writer.calls[2]["prompt"] and "never cut" in writer.calls[2]["system"]
    assert check.findings()[-1][0] == "blocker" and "You asked for this" in check.findings()[-1][1]


def test_only_what_is_in_the_video_counts_as_told():
    lines = _told_lines(_plan())
    assert "they bought my belief" in lines and "one receipt" not in lines and len(lines) == len(set(lines))


def test_cutting_another_line_cannot_take_the_owners_point_with_it():
    """A scene whose spoken line is cut goes whole, with the words it shows."""

    shown = {"a loose claim": "nun is this world"}
    wrong = Verdicts(verdicts=[Verdict(claim=1, verdict="false", source_words=SAID, actually="")])
    claim = Claims(claims=[Claim(line=2, claim="a loose claim", serious=False, look_up=["Amazing Fantasy"])])
    writer = FactsWriter(
        claim, wrong, Rewrites(correct_after_all=[], rewrites=[]), Rewrites(correct_after_all=[], rewrites=[Rewrite(line=2, instead="")]),
    )  # fmt: skip

    def lines_of(item):
        return [facts.Line("said", t) for t in item] + [facts.Line("screen", shown[t]) for t in item if t in shown]

    after, _ = facts.settle(
        writer, ["the opening", "a loose claim"], lines_of=lines_of,
        edit=lambda item, swaps: [t for was in item if (t := swaps.get(was, was))],
        subject="R", fetch=shelf, can_cut=True, owned=frozenset(["nun is this world"]),
        keeps=lambda item: "a loose claim" in item,
    )  # fmt: skip
    assert after == ["the opening", "a loose claim"]
