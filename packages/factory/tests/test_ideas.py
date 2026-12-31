"""An open-canvas reel starts from the best of several ideas; anything going wrong there never
stops the script."""

from types import SimpleNamespace

import pytest
from test_sharpen import BLANK, GOOD, _plan

from content_lab_factory.db import dumps
from content_lab_factory.reels import history, ideas
from content_lab_factory.reels.ideas import Idea, IdeaPick, IdeaPool
from content_lab_factory.reels.planner import PlanContext, ReelPlan, plan_reel
from content_lab_factory.reels.writing import BlindRead, LineEdits
from content_lab_factory.spend import SpendBlocked, llm_cost_usd


def _idea(text):
    return Idea(idea=text, first_picture="a receipt under a spotlight", reaction="friends laugh")


MUSEUM = _idea("a museum guide shows visitors around one framed $1 receipt")
POOL = [
    _idea("a till prints a receipt that will not stop growing"),
    _idea("two receipts argue over which was the first sale"),
    _idea("a founder casino night paid for in receipts"),
    _idea("a detective dusts the first receipt for fingerprints"),
]


class Writer:
    model, enabled = "claude-haiku-5-5", True

    def __init__(self, *, winner=MUSEUM, fails=None, left=0.10):
        self.winner, self.fails, self.calls = winner, fails, []
        self.spend = SimpleNamespace(reel_left_gbp=lambda _: left)

    def estimate_gbp(self, *, input_tokens, output_tokens, model=None):
        usd = llm_cost_usd(model, input_tokens=input_tokens, output_tokens=output_tokens)
        return usd * 0.79

    def structured(self, **kw):
        self.calls.append(kw)
        if kw["purpose"] == self.fails:
            raise SpendBlocked("at the limit", reason="reel_cap")
        return {
            IdeaPool: IdeaPool(ideas=POOL),
            IdeaPick: IdeaPick(yours=[MUSEUM], why="", winner=self.winner, keeps_going="more rooms"),
            ReelPlan: _plan(),
            BlindRead: BlindRead(what_happens="a receipt museum", point="a laugh", why_watch=""),
            LineEdits: LineEdits(edits=[]),
        }.get(kw["output"], GOOD)

    def write(self, ctx=None, template=BLANK):
        return plan_reel(template, ctx or PlanContext(), writer=self, subject="REEL_test")[0]

    def call(self, purpose):
        return next((c for c in self.calls if c["purpose"] == purpose), None)


def test_the_winning_idea_reaches_the_writer_and_the_reels_page(factory):
    writer = Writer()
    plan = writer.write(PlanContext(brief={"topic": "your first sale", "kind": "animation"}))
    assert [c["purpose"] for c in writer.calls[:3]] == ["reel_ideas", "pick_idea", "plan_reel"]
    # Many cheap ideas, then the script's own model decides.
    assert [c["model"] for c in writer.calls[:2]] == ["claude-haiku-5-5", "claude-sonnet-5-5"]
    assert "your first sale" in writer.calls[0]["prompt"]
    script = writer.call("plan_reel")["prompt"]
    assert MUSEUM.idea in script and "till prints" not in script
    row = {"id": "R", "plan": plan.model_dump(), "recipe": {"beats": [{"parts": []}]}}
    lines = {x["label"]: x["value"] for x in history.made_with(factory.db, row)["lines"]}
    assert lines["Idea"] == f"{MUSEUM.idea} (best of 5)"
    assert "till prints" in lines["Ideas passed over"]
    assert "passed_over" not in dumps(ReelPlan.model_json_schema())


@pytest.mark.parametrize(
    "writer",
    [
        Writer(fails="reel_ideas"),
        Writer(fails="pick_idea"),
        Writer(left=0.05),
        Writer(winner=_idea("a casino where every chip is a receipt")),
    ],
)
def test_without_a_usable_idea_the_script_is_written_from_the_brief(writer):
    plan = writer.write(PlanContext(page={"dna": {"off_limits": ["casino"]}}))
    assert plan.idea is None and plan.review.passed
    assert "THE IDEA FOR THIS REEL" not in writer.call("plan_reel")["prompt"]


@pytest.mark.parametrize("model", ["claude-haiku-5-5", "claude-opus-5-5"])
def test_ideas_never_cost_a_reel_its_script(factory, model):
    """With the dearest writer there is no room for ideas under 10p, and the script still runs."""

    writer = Writer()
    writer.model, writer.spend = model, factory.spend
    real = writer.structured

    def charged(**kw):
        hold = writer.estimate_gbp(
            input_tokens=kw["estimate_input_tokens"], output_tokens=kw["max_tokens"], model=kw["model"]
        )
        token = factory.spend.authorize(
            provider="anthropic", model=kw["model"], purpose=kw["purpose"],
            estimate_gbp=hold, subject=kw["subject"],
        )
        # Every idea call costs the most it can.
        cost = hold / 0.79 if kw["output"] in (IdeaPool, IdeaPick) else 0.001
        factory.spend.record(
            provider="anthropic", model=kw["model"], purpose=kw["purpose"],
            cost_usd=cost, subject=kw["subject"], reservation=token,
        )
        return real(**kw)

    writer.structured = charged
    plan = writer.write()
    assert plan.review.passed
    assert (plan.idea is not None) == (model == "claude-haiku-5-5")


def test_off_limits_and_already_told_ideas_never_reach_the_choice():
    writer = Writer()
    writer.write(
        PlanContext(
            page={"dna": {"off_limits": ["casino"], "sound_style": "keyboard clicks"}},
            previous={"REEL_1": {"concept": "a detective dusts the first receipt for prints"}},
        )
    )
    pool = writer.call("pick_idea")["prompt"].split("The pool:")[1]
    assert "till prints" in pool and "argue" in pool
    assert "casino" not in pool and "detective" not in pool
    assert "keyboard clicks" not in writer.call("reel_ideas")["prompt"]
    assert "keyboard clicks" in writer.call("plan_reel")["prompt"]


def test_the_winners_own_rough_version_is_not_listed_as_beaten():
    """From the paid test on 2026-12-24: the winner was listed among the ideas it beat."""

    rough = _idea(
        "The founder sends the first product to their own mother, who returns it with a"
        " handwritten note listing three problems, and the founder frames the note."
    )
    winner = _idea(
        "A founder mails the first finished product to their own mother, the only first customer"
        " they trust, and she returns it with a handwritten list of three problems; the founder"
        " frames the list and hangs it over the desk."
    )
    other = _idea("The first customer is a stranger who pays in coins counted out slowly.")
    assert ideas._beaten(winner, [rough, other]) == [other]


def test_a_saved_format_keeps_its_own_idea():
    writer = Writer()
    ideas_asked = writer.write(template=BLANK.model_copy(update={"freeform": False}))
    assert ideas_asked.idea is None and writer.call("reel_ideas") is None


def test_the_idea_stage_never_asks_for_a_structure():
    for text in (ideas.THINK, ideas.PICK):
        assert "Any form and any tone are open" in text


def test_the_pool_has_room_to_be_finished():
    """At 3,200 tokens four pools in thirteen were cut off and paid for with nothing to show (REEL_0102)."""

    writer = Writer()
    writer.write()
    assert writer.call("reel_ideas")["max_tokens"] >= 6000
