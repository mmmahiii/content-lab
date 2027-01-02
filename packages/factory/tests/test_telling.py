"""How an animation reel tells its topic (reels/telling.py): a narrator explains, unless asked not to."""

from __future__ import annotations

from content_lab_factory.reels import canvas, telling, writing
from content_lab_factory.reels.planner import (
    PlanContext,
    PlannedVoice,
    ToldPlan,
    _one_narrator,
    _review,
    draft_plan,
)


def test_a_new_animation_is_informative_unless_somebody_chose_otherwise() -> None:
    assert telling.settled({"kind": "animation"})["telling"] == "informative"
    assert telling.settled({"kind": "animation"}, "acted")["telling"] == "acted"
    assert telling.settled({"kind": "animation", "telling": "acted"})["telling"] == "acted"
    assert telling.settled({"kind": "animation"}, "nonsense")["telling"] == "informative"
    assert "telling" not in telling.settled({"kind": "text"}, "informative")


def test_a_reel_from_before_the_choice_stays_as_it_was() -> None:
    assert not telling.informs({"kind": "animation"})  # a redo of an older reel is still acted
    assert not telling.informs({"kind": "text", "telling": "informative"})
    assert telling.informs({"kind": "animation", "telling": "informative"})


def test_only_the_narrator_is_heard() -> None:
    template = canvas.open_canvas(canvas.blank_animation())
    plan = draft_plan(template, PlanContext())
    plan.beats[0].say = "Bee: honey never goes off."
    plan.voices = [PlannedVoice(who="Bee", sounds="woman, 30, bright")]
    plan = _one_narrator(plan)
    assert plan.beats[0].say.lower().startswith("honey") and not plan.voices


class _Reviewer:
    """Passes the script but isn't sure of one claim."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    def structured(self, *, purpose: str, prompt: str, output: type, **_: object) -> object:
        if purpose == "blind_read":
            self.asked.append(prompt)
            return output(what_happens="a", point="b", why_watch="c")
        scores = {
            n: 2 for n, f in output.model_fields.items() if n not in ("problem", "unsure_facts", "left_out")
        }
        return output(**scores, problem="", unsure_facts=["honey keeps for 3,000 years"])


def test_a_doubt_from_memory_is_looked_up_instead_of_stopping_the_reel() -> None:
    template = canvas.open_canvas(canvas.blank_animation())
    page = {"dna": {"audience": "beekeepers"}}
    for way, stops in (("informative", False), ("acted", True)):
        ctx = PlanContext(page=page, brief={"kind": "animation", "telling": way, "topic": "honey"})
        plan = draft_plan(template, PlanContext())
        plan.review = None
        plan.story, plan.intention = "Why honey keeps.", "It tells you why honey keeps."
        plan.reaction, plan.first_frame = "Sent to whoever bins old honey", "a jar of honey"
        plan.subject, plan.hook = "jar of honey", "This jar of honey is older than you"
        plan.beats[0].say = "This jar of honey is older than you."
        plan.beats[0].shot.action = "a jar of honey"
        if not stops:
            # Nor are the writer's own doubt or a note nobody sees worth a second script.
            plan.unsure_facts, plan.reaction = ["most of it never spoils"], ""
        reviewer = _Reviewer()
        review, _ = _review(plan, canvas.fit(template, plan), ctx, reviewer, "m", None)  # type: ignore[arg-type]
        assert reviewer.asked and "beekeepers" in reviewer.asked[0], review.problem
        assert bool(review.unsure_facts) is stops
        assert any("never spoils" in ref for ref in plan.fact_checks) is not stops
        assert any("3,000 years" in ref for ref in plan.fact_checks) is not stops


def test_no_script_is_bought_again_for_a_rule_about_words() -> None:
    template = canvas.open_canvas(canvas.blank_animation())
    page = {"dna": {"audience": "anybody"}}
    for way, read in (("informative", True), ("acted", False)):
        ctx = PlanContext(page=page, brief={"kind": "animation", "telling": way, "topic": "hair"})
        plan = draft_plan(template, PlanContext())
        plan.review = None
        plan.story, plan.intention = "The lie we tell.", "It tells you they can tell."
        plan.reaction, plan.first_frame = "Sent to a mate", "a salon chair with a cape on it"
        plan.subject, plan.subject_visuals = "Hairdresser lie", ["split ends"]
        plan.hook = " ".join(["You tell them it was six weeks and it was eight months"] * 2)
        plan.beats[0].say = "You tell them it was six weeks."
        plan.beats[0].shot.action = "a salon chair with a cape on it"
        reviewer = _Reviewer()
        review, _ = _review(plan, canvas.fit(template, plan), ctx, reviewer, "m", None)  # type: ignore[arg-type]
        assert bool(reviewer.asked) is read, review.problem


def test_the_reviewer_judges_a_narrator_as_a_narrator() -> None:
    assert telling.critic(writing.CRITIC) != writing.CRITIC


def test_informative_is_a_narrator_telling_us_anything() -> None:
    # Mahi, 29 December: "it just needs to be a narrator telling us stuff", and nothing is ruled out.
    for words in (telling.THINK, telling.PICK):
        assert "Anything can be told" in words and "Let the\ntopic decide" in words
    assert telling.SHARPEN.endswith("The last line lands the best part.")


def test_a_narrated_script_is_asked_for_without_what_only_filmed_reels_use() -> None:
    from json import dumps

    from content_lab_factory.providers.llm import answer_schema
    from content_lab_factory.reels.planner import ReelPlan

    short = len(dumps(answer_schema(ToldPlan, "plan_reel")))
    assert short < 0.45 * len(dumps(answer_schema(ReelPlan, "plan_reel")))
    # A note left out costs nothing, and the scenes keep who and what they show.
    told = ToldPlan.model_validate(
        {
            "subject": "milk",
            "scenes": [
                {"say": "[0.4s] Milk has two dates. Only one matters.", "action": "a bottle"},
                {"say": "Ask a baker.", "action": "she sniffs it", "who": ["baker (woman)"]},
            ],
        }
    )
    plan = told.whole()
    assert plan.hook == "Milk has two dates." and len(plan.beats) == 2
    assert plan.beats[1].shot.cast_roles == ["baker (woman)"]
    assert plan.beats[1].shot.action == "she sniffs it" and plan.beats[0].say.startswith("[0.4s]")


def test_the_writer_of_a_narrated_reel_picks_its_own_idea() -> None:
    """Choosing the idea in a call of its own took the money that draws the objects (REEL_0077)."""

    from content_lab_factory.reels import ideas, planner

    pool = [
        telling.Finding(idea=t, first_picture="", reaction="")
        for t in ("a toaster dial counts minutes on some makes", "bread browns twice as fast the second time")
    ]

    class Cheap:
        def __init__(self) -> None:
            self.asked: list[str] = []

        def structured(self, **kw):  # type: ignore[no-untyped-def]
            self.asked.append(kw["purpose"])
            return telling.FindingPool(ideas=pool)

    cheap = Cheap()
    idea = ideas.choose(cheap, "toast", told=[], banned=[], cheap="c", model="s", subject=None,
                        script_tokens=(1, 1), ways=telling.Ways)  # fmt: skip
    assert cheap.asked == ["reel_ideas"] and idea
    told = ideas.lines(idea)
    assert "`picked`" in told and all(p.idea in told for p in pool)
    done = ideas.settled(idea, "a toaster dial counts minutes, not brownness, on some makes")
    assert done.passed_over == [pool[1].idea] and "not brownness" in ideas.lines(done)
    assert "picked" in planner.ToldPlan.model_fields
