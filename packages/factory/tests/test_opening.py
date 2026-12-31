"""The opening alone says what a reel is about (reels/opening.py)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from content_lab_factory.reels import opening, planner
from content_lab_factory.reels.canvas import blank_animation, open_canvas
from content_lab_factory.reels.planner import PlanContext, PlannedBeat, PlannedShot, ReelPlan
from content_lab_factory.reels.writing import ScriptReview

ISLAM = {"id": "p", "handle": "@secret.handle", "dna": {"niche": "Islam for everyday life", "niche_tags": ["islam"]}}
COOKING = {"id": "c", "handle": "@kitchen", "dna": {"niche": "Home cooking"}}
SPRINT = "Most of us start doing good like a sprint, and by the second week we're done."
ASKED = "Someone asked the Prophet, peace be upon him, which deed is liked most, and it was a small one."


def a_plan(say: str = SPRINT, frame: str = "A runner at dawn") -> ReelPlan:
    def beat(line: str, action: str) -> PlannedBeat:
        shot = PlannedShot(setting="a path", setting_tags=[], cast_roles=[], action=action, mood_tags=[], camera="static")
        return PlannedBeat(role="scene", seconds=5, text="", say=line, shot=shot)

    return ReelPlan(
        subject="Steady small deeds", subject_visuals=["a small deed"], concept="c", intention="Small and steady wins",
        story="s", first_frame=frame, hook=say[:30], cover_text=say[:30], captions=["c"], pinned_comment="",
        hashtags=[], alt_text="", music_mood="", posting_note="",
        beats=[beat(say, frame), beat("So pick one small thing you can keep.", "a coin in a box"), beat("Then keep it.", "a full box")],
        review=ScriptReview.model_validate(
            {n: 2 for n, f in ScriptReview.model_fields.items() if f.annotation is int} | {"problem": "", "unsure_facts": []}
        ),
    )  # fmt: skip


class Stranger:
    """Knows a video is about Islam only when the first words name the Prophet."""

    enabled, model = True, "claude-haiku-5-5"

    def __init__(self, new: str = ASKED, broken: bool = False) -> None:
        self.new, self.broken, self.asked = new, broken, []
        self.spend = SimpleNamespace(reel_left_gbp=lambda _: 0.1)
        self.known = self.off_topic = False

    def estimate_gbp(self, **_: object) -> float:
        return 0.001

    def structured(self, *, purpose: str, prompt: str, output: type, **kw: object) -> object:
        self.asked.append((purpose, prompt, kw))
        if self.broken:
            raise RuntimeError("no")
        if output is opening.Guess:
            self.known = "Prophet" in prompt
            return output(sees="s", about="the Prophet" if self.known else "running", world="religion" if self.known else "sport")
        if output is opening.Verdict:
            return output(world=self.known, subject=self.known, picture_helps=self.known and not self.off_topic, missing="" if self.known else "Name the Prophet")
        assert output is opening.NewOpening
        return output(say=self.new, first_frame="A Quran being opened", action="A Quran being opened", hook="Which deed is liked most")

    def of(self, purpose: str) -> list[str]:
        return [p for name, p, _ in self.asked if name == purpose]


def test_the_stranger_is_told_neither_the_page_nor_the_topic():
    writer = Stranger()
    found = opening.of_plan(writer, a_plan(), ISLAM)
    assert found and not found["clear"]
    guess = writer.of("opening_guess")[0]
    for hidden in ("Islam", "secret", "Steady", "Small and steady"):
        assert hidden not in guess
    # Only what is heard before a thumb decides.
    assert "like a sprint" in guess and "second week" not in guess
    assert "Islam" in writer.of("opening_match")[0]


def test_an_opening_that_says_nothing_is_written_again_before_anything_is_paid_for():
    writer = Stranger()
    ctx = PlanContext(page=ISLAM, brief={"kind": "animation"})
    plan, looks = planner.settle_opening(a_plan(), open_canvas(blank_animation()), ctx, writer=writer, subject="r")
    assert [x["clear"] for x in looks] == [False, True]
    assert plan.beats[0].say == ASKED and plan.first_frame == "A Quran being opened"
    assert plan.beats[1:] == a_plan().beats[1:]  # the rest stays as it was reviewed
    assert "like a sprint" in writer.of("rewrite_opening")[0]


@pytest.mark.parametrize("picture, clear", [("A cheetah running", False), ("", True)])
def test_naming_it_over_a_picture_of_something_else_is_not_clear(picture, clear):
    writer = Stranger()
    writer.off_topic = True
    found = opening.check(writer, page=ISLAM, subject="Steady small deeds", said=ASKED, picture=picture)
    assert found and found["clear"] is clear and found["words_clear"]
    assert opening.misdrawn(found) is not clear
    assert ("first picture" in opening.warning(found, "small deeds")) is not clear


def test_a_clear_opening_is_left_alone():
    writer = Stranger()
    before = a_plan(ASKED)
    plan, looks = planner.settle_opening(before, open_canvas(blank_animation()), PlanContext(page=ISLAM), writer=writer)
    assert plan == before and looks[0]["clear"] and not writer.of("rewrite_opening")


def test_it_gives_up_after_two_goes_and_a_broken_check_loses_nothing():
    stubborn = Stranger(new="Most of us start like a sprint and soon we're done.")
    ctx = PlanContext(page=ISLAM, brief={"kind": "animation"})
    _, looks = planner.settle_opening(a_plan(), open_canvas(blank_animation()), ctx, writer=stubborn, subject="r")
    assert len(stubborn.of("rewrite_opening")) == opening.TRIES and not looks[-1]["clear"]
    before = a_plan()
    assert planner.settle_opening(before, open_canvas(blank_animation()), ctx, writer=Stranger(broken=True)) == (before, [])


def test_a_much_longer_first_scene_is_refused():
    plan = a_plan()
    result = {"took_it_as": "x", "saw": "y", "missing": "z"}
    assert opening.rewrite(Stranger(new=ASKED * 4), plan, PlanContext(page=ISLAM), result, model="m", reel_id=None) is None


def test_the_finished_reel_says_when_a_stranger_could_not_place_it():
    bad = {"clear": False, "took_it_as": "running (sport)", "picture_helps": False}
    assert "running (sport)" in opening.warning(bad, "small deeds")
    assert opening.misdrawn(bad) and not opening.misdrawn(bad | {"picture_helps": True})
    assert not opening.warning({"clear": True}, "x") and not opening.warning(None, "x")


@pytest.mark.parametrize("brief", [{"kind": "animation"}, {"kind": "animation", "telling": "clips"}, {"kind": "animation", "telling": "neon"}, {"kind": "animation", "telling": "acted"}])  # fmt: skip
def test_every_way_of_telling_gets_the_rule(brief):
    template = open_canvas(blank_animation())
    for page, words in ((ISLAM, "Islam for everyday life"), (COOKING, "Home cooking")):
        ctx = PlanContext(page=page, brief=brief)
        for prompt in (
            planner.plan_prompt(template, ctx), planner._idea_brief(template, ctx),
            planner.repair_prompt(template, ctx, a_plan()),
        ):  # fmt: skip
            assert "THE OPENING SAYS WHAT THIS IS ABOUT" in prompt and words in prompt
            assert ("knows at once that it's about Islam" in prompt) == (page is ISLAM)


def test_a_new_opening_does_not_say_the_next_line_first():
    """Both lines of REEL_0105 gave the same answer in the same words."""

    asked = "A hadith on steady small deeds: the Prophet, peace be upon him, was asked which deed Allah loves most."
    data = {"beats": [
        {"say": asked + " And he named the one done continuously, even if it's small."},
        {"say": "He said it's the one done continuously, even if it is small. That's in Sahih Muslim."},
    ]}  # fmt: skip
    assert opening.unrepeated(data) and data["beats"][0]["say"] == asked
    # What leads into the next line stays, and so does an only sentence.
    assert not opening.unrepeated(data)
    same = {"beats": [{"say": "Small deeds done every day win."}, {"say": "Small deeds done every day win."}]}
    assert not opening.unrepeated(same)
    paid = {"beats": [{"say": "Here is the mix-up. Alice paid Bob five pounds."}, {"say": "Bob paid Alice five pounds."}]}
    assert not opening.unrepeated(paid)
