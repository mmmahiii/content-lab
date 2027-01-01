"""The facts check, with a stand-in for the AI and real paragraphs saved from Wikipedia."""

from types import SimpleNamespace

import pytest
from test_text_looks import answer, deck_for

from content_lab_factory.providers.llm import WriterUnavailable
from content_lab_factory.reels import builder, facts
from content_lab_factory.reels.facts import Claim, Claims, Rewrite, Rewrites, Verdict, Verdicts
from content_lab_factory.reels.planner import PlanContext, check_facts, draft_plan, fact_findings
from content_lab_factory.reels.spec import SOFT_LUXURY_POV

FANTASY = (
    "Amazing Adult Fantasy, retitled Amazing Fantasy in its final issue, is an American comic book"
    " anthology series published by Marvel Comics from 1961 through 1962. The final 1960s issue,"
    " Amazing Fantasy #15 (cover-dated Aug. 1962), introduced the popular superhero Spider-Man.\n"
    "The first episode of a Disney+ series is named after the comic book series, which also has a"
    " reproduction of the last issue falling off of a character's face as he is awakened."
)
SAID = "Amazing Fantasy #15 (cover-dated Aug. 1962), introduced the popular superhero Spider-Man"


def shelf(title):
    return ("Amazing Fantasy", FANTASY) if "Fantasy" in title else None


def spidey(line=1, serious=False, look_up=("Amazing Fantasy",)):
    return Claim(
        line=line,
        claim="Spider-Man first appeared in Amazing Fantasy issue 14",
        serious=serious,
        look_up=list(look_up),
    )


def verdict(what, words=SAID, claim=1):
    return Verdict(claim=claim, verdict=what, source_words=words, actually="issue 15")


class Writer:
    model = "claude-haiku-5-5"
    enabled = True

    def __init__(self, *answers, left=0.09):
        self.answers = list(answers)
        self.calls = []
        self.spend = SimpleNamespace(reel_left_gbp=lambda _: left)

    def structured(self, **kw):
        self.calls.append(kw)
        given = self.answers.pop(0)
        if isinstance(given, Exception):
            raise given
        return given


def run(writer, lines, fetch=shelf, **kw):
    return facts.settle(
        writer,
        list(lines),
        lines_of=lambda item: [facts.Line("screen", t) for t in item],
        edit=lambda item, swaps: [swaps.get(t, t) for t in item],
        subject="REEL_1",
        fetch=fetch,
        **kw,
    )


def none(*_):
    raise AssertionError("looked something up")


def test_a_reel_that_states_nothing_costs_one_small_call_and_is_untouched():
    lines = ["my cat has a job", "he calls it security"]
    writer = Writer(Claims(claims=[]))
    after, check = run(writer, lines, fetch=none)
    assert after == lines and check.rating == "No facts" and not check.findings()
    assert [c["model"] for c in writer.calls] == ["claude-haiku-5-5"]


def test_a_true_claim_passes_with_its_source():
    writer = Writer(Claims(claims=[spidey()]), Verdicts(verdicts=[verdict("true")]))
    after, check = run(writer, ["spider-man started in issue 15"])
    assert after == ["spider-man started in issue 15"] and check.rating == "Passed"
    assert check.facts[0].status == "confirmed"
    assert check.facts[0].url == "https://en.wikipedia.org/wiki/Amazing_Fantasy"
    assert SAID in writer.calls[1]["prompt"]


def test_a_wrong_claim_is_rewritten_once_and_the_new_line_is_looked_up_too():
    writer = Writer(
        Claims(claims=[spidey(line=2)]),
        Verdicts(verdicts=[verdict("false")]),
        Rewrites(correct_after_all=[], rewrites=[Rewrite(line=2, instead="issue 15. a comic they'd already axed")]),
        Claims(claims=[spidey(line=2)]),
        Verdicts(verdicts=[verdict("true")]),
    )
    after, check = run(writer, ["spider-man started WHERE", "issue 14"])
    assert after == ["spider-man started WHERE", "issue 15. a comic they'd already axed"]
    assert [f.status for f in check.facts] == ["fixed", "confirmed"]
    assert check.rating == "Passed" and not check.findings()
    assert [c["purpose"] for c in writer.calls] == [
        "find_facts", "check_facts", "fix_facts", "find_facts", "check_facts",
    ]  # fmt: skip
    assert writer.calls[2]["model"] == "claude-sonnet-5-5"
    assert SAID in writer.calls[2]["prompt"] and "kidney beans" not in writer.calls[2]["prompt"]


def test_a_fix_made_in_another_line_still_shows_as_a_fix():
    writer = Writer(
        Claims(claims=[spidey(line=1)]),
        Verdicts(verdicts=[verdict("false")]),
        Rewrites(correct_after_all=[], rewrites=[Rewrite(line=2, instead="issue 15")]),
        Claims(claims=[spidey(line=1)]),
        Verdicts(verdicts=[verdict("true")]),
    )
    after, check = run(writer, ["spider-man's first comic", "issue 14"])
    assert after[1] == "issue 15" and check.rating == "Passed"
    assert [f.status for f in check.facts] == ["fixed", "confirmed"]


@pytest.mark.parametrize(
    "fix", [RuntimeError("offline"), Rewrites(correct_after_all=[], rewrites=[])]
)
def test_a_claim_that_stays_wrong_stops_the_reel(fix):
    writer = Writer(Claims(claims=[spidey()]), Verdicts(verdicts=[verdict("false")]), fix)
    after, check = run(writer, ["issue 14"])
    assert after == ["issue 14"] and check.rating == "Failed"
    [(severity, message)] = check.findings()
    assert severity == "blocker" and SAID in message


def test_a_quotation_the_source_does_not_contain_counts_for_nothing():
    writer = Writer(
        Claims(claims=[spidey()]),
        Verdicts(verdicts=[verdict("false", "Spider-Man debuted in Strange Tales 101")]),
        Rewrites(correct_after_all=[], rewrites=[]),
    )
    _, check = run(writer, ["issue 15"])
    assert check.facts[0].status == "unsure" and not check.facts[0].source
    assert [s for s, _ in check.findings()] == ["warning"]


@pytest.mark.parametrize(("serious", "severity"), [(False, None), (True, "blocker")])
def test_memory_is_enough_for_trivia_but_not_for_anything_that_could_do_harm(serious, severity):
    writer = Writer(
        Claims(claims=[spidey(serious=serious)]),
        Verdicts(verdicts=[verdict("true", "")]),
        Rewrites(correct_after_all=[1], rewrites=[]),
    )
    _, check = run(writer, ["leave the rice out all day"])
    assert [s for s, _ in check.findings()] == ([severity] if severity else [])


def test_the_better_reader_can_overrule_a_false_alarm():
    writer = Writer(
        Claims(claims=[spidey()]),
        Verdicts(verdicts=[verdict("false")]),
        Rewrites(correct_after_all=[1], rewrites=[Rewrite(line=1, instead="something flatter")]),
    )
    after, check = run(writer, ["issue 15"])
    assert after == ["issue 15"] and check.rating == "Passed"


def test_the_drawing_keeps_its_share_of_the_money():
    writer = Writer(
        Claims(claims=[spidey()]), Verdicts(verdicts=[verdict("false")]), RuntimeError(), left=0.055
    )
    run(writer, ["issue 14"])
    assert writer.calls[-1]["model"] == "claude-haiku-5-5"


def test_owners_fixed_words_are_pointed_out_and_never_changed():
    writer = Writer(Claims(claims=[spidey()]), Verdicts(verdicts=[verdict("false")]))
    after, check = run(writer, ["issue 14"], fixed=frozenset(["issue 14"]))
    assert after == ["issue 14"] and len(writer.calls) == 2
    [(severity, message)] = check.findings()
    assert severity == "warning" and message.startswith("Your fixed line")


def test_no_answer_from_the_ai_says_not_checked_and_changes_nothing():
    after, check = run(Writer(RuntimeError("busy")), ["issue 14"])
    assert after == ["issue 14"] and check.rating == "Not checked"
    assert [s for s, _ in check.findings()] == ["warning"]


def offline(_):
    raise OSError("no route")


def test_without_wikipedia_trivia_is_left_alone_and_pointed_out():
    writer = Writer(Claims(claims=[spidey()]), Verdicts(verdicts=[verdict("unsure", "")]))
    after, check = run(writer, ["issue 14"], fetch=offline)
    assert after == ["issue 14"] and check.rating == "Unconfirmed" and len(writer.calls) == 2
    [(severity, message)] = check.findings()
    assert severity == "warning" and "couldn't be reached" in message


def test_without_wikipedia_unsafe_food_advice_still_stops_the_reel():
    words = "put it in the fridge within one hour and eat it within 24 hours"
    writer = Writer(
        Claims(claims=[spidey(serious=True)]),
        Verdicts(verdicts=[verdict("false", words)]),
        Rewrites(correct_after_all=[], rewrites=[]),
    )
    _, check = run(writer, ["leave the rice out overnight"], fetch=offline)
    assert check.facts[0].source == facts.FOOD_SOURCE
    assert [s for s, _ in check.findings()] == ["blocker"]


def test_a_busy_wikipedia_is_asked_again_after_the_wait_it_wants(monkeypatch):
    waits = []
    monkeypatch.setattr(facts.time, "sleep", waits.append)
    replies = [facts.Busy(429, 7.0), ("Amazing Fantasy", FANTASY)]

    def fetch(_):
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    library = facts.Library(fetch)
    assert library.article("Amazing Fantasy") and waits == [7.0] and not library.failed
    gone = facts.Library(lambda _: (_ for _ in ()).throw(facts.Busy(429, 600.0)))
    assert gone.article("Amazing Fantasy") is None and waits == [7.0]
    assert gone.missed(spidey())


def test_the_right_paragraph_is_found_and_long_ones_are_cut_to_the_point():
    claim = "Spider-Man first appeared in Amazing Fantasy 15 in 1962"
    assert SAID in facts.passages(claim, FANTASY, 1)[0]
    long = "Nothing to see here at all. " * 200 + FANTASY.split("\n")[0]
    [cut] = facts.passages(claim, long, 1)
    assert len(cut) <= facts.PASSAGE_CHARS and "Amazing Fantasy #15" in cut


def test_an_animation_is_corrected_everywhere_the_line_is_used():
    ctx = PlanContext()
    plan = draft_plan(SOFT_LUXURY_POV, ctx)
    old = plan.hook
    where = [x.text for x in facts._distinct([x for x in planner_lines(plan) if x.where != "note"])]
    n = where.index(old.strip()) + 1
    writer = Writer(
        Claims(claims=[spidey(line=n)]),
        Verdicts(verdicts=[verdict("false")]),
        Rewrites(correct_after_all=[], rewrites=[Rewrite(line=n, instead="it was issue 15")]),
        Claims(claims=[]),
    )
    fixed = check_facts(plan, SOFT_LUXURY_POV, ctx, writer=writer, fetch=shelf)
    assert fixed.hook == "it was issue 15"
    assert old not in [x.text for x in planner_lines(fixed)]
    assert fixed.beats[1:] == plan.beats[1:] and not fact_findings(fixed)


def planner_lines(plan):
    from content_lab_factory.reels.planner import fact_lines

    return fact_lines(plan)


def text_reel(factory, monkeypatch, *checks):
    """A paper text reel through the real line, stopping before anything is drawn."""

    deck = deck_for("paper")
    respond, _ = answer(deck)
    given = list(checks)
    monkeypatch.setattr(
        factory.writer.claude,
        "structured",
        lambda **kw: given.pop(0) if "facts" in kw["purpose"] else respond(**kw),
        raising=False,
    )
    monkeypatch.setattr(facts, "wikipedia", shelf)
    row = factory.templates.create(name="Facts", spec=builder.template(deck))
    [rid] = factory.line.queue(template_id=row["id"], run=False)
    return rid


def test_a_text_reel_with_a_wrong_fact_is_made_with_a_warning(factory, monkeypatch):
    rid = text_reel(
        factory, monkeypatch,
        Claims(claims=[spidey()]), Verdicts(verdicts=[verdict("false")]),
        Rewrites(correct_after_all=[], rewrites=[]),
    )  # fmt: skip
    row = factory.line.make(rid)
    assert row["status"] == "needs_look" and row["package_dir"]
    assert row["error"].startswith("Wrong fact")
    assert row["plan"]["facts"]["facts"][0]["status"] == "wrong"


def test_a_text_reel_is_corrected_in_its_design(factory, monkeypatch):
    deck = deck_for("paper")
    respond, _ = answer(deck)
    monkeypatch.setattr(factory.writer, "structured", respond, raising=False)
    ctx = PlanContext(seed="REEL_0001")
    plan, drawn = builder.compose(factory.writer, deck, ctx)
    open_line = next(i for i, s in enumerate(deck.scenes) if not s.fixed)
    writer = Writer(
        Claims(claims=[spidey(line=open_line + 1)]),
        Verdicts(verdicts=[verdict("false")]),
        Rewrites(
            correct_after_all=[], rewrites=[Rewrite(line=open_line + 1, instead="it was *issue 15*")]
        ),
        Claims(claims=[]),
    )
    after, filled = builder.check_facts(writer, deck, ctx, plan, drawn, fetch=shelf)
    assert filled.scenes[open_line].text == "it was *issue 15*"
    assert after.beats[open_line].text == "it was issue 15"
    for i, (a, b) in enumerate(zip(filled.scenes, drawn.scenes, strict=True)):
        assert i == open_line or a == b


def test_a_correction_leaves_the_owners_fixed_scenes_word_for_word():
    from content_lab_factory.reels.planner import police

    deck = deck_for("paper").model_copy(update={"style": "pictures"}, deep=True)
    deck.scenes[-1].fixed = True
    deck.scenes[-1].text = own = "Follow #Kitchen; cook safely."
    spec, ctx = builder.template(deck), PlanContext()
    plan = draft_plan(spec, ctx)
    for i, beat in enumerate(plan.beats):
        beat.text, beat.cuts, beat.say = f"line {i} here", [], ""
    plan.hook, plan.review = plan.beats[0].text, None
    plan, _ = police(plan, spec, ctx)
    plan = builder.keep_fixed(deck, plan)
    writer = Writer(
        Claims(claims=[spidey(line=1)]),
        Verdicts(verdicts=[verdict("false")]),
        Rewrites(correct_after_all=[], rewrites=[Rewrite(line=1, instead="it was issue 15")]),
        Claims(claims=[]),
    )
    fixed = check_facts(plan, spec, ctx, writer=writer, fixed=frozenset([own]), fetch=shelf)
    assert fixed.hook == "it was issue 15"
    assert fixed.beats[-1].text == fixed.beats[-1].say == fixed.beats[-1].cuts[0].text == own


def test_a_line_no_page_mentions_gets_a_second_opinion_before_it_is_cut():
    def reply(certain):
        return Writer(
            Claims(claims=[spidey()]), Verdicts(verdicts=[verdict("unsure")]),
            facts.Recalled(certain=certain), Rewrites(correct_after_all=[], rewrites=[]),
        )  # fmt: skip

    writer = reply([1])
    after, check = run(writer, ["he tears the arm off"])
    assert after == ["he tears the arm off"] and check.facts[0].status == "known"
    assert [c["purpose"] for c in writer.calls][-1] == "recall_facts"
    writer = reply([])
    assert run(writer, ["he tears the arm off"])[1].facts[0].status == "unsure"


def test_a_sensible_reason_is_not_swapped_for_a_fact_beside_the_point():
    """REEL_0087 lost why milk is at the back of the shop to a share of UK milk sales."""

    def after(claim):
        writer = Writer(
            Claims(claims=[spidey().model_copy(update={"claim": claim})]), Verdicts(verdicts=[verdict("unsure")]),
            facts.Recalled(certain=[], fair=[1]), Rewrites(correct_after_all=[], rewrites=[]),
        )  # fmt: skip
        return run(writer, ["it is at the back on purpose"])[1].facts[0].status

    assert after("shops put milk at the back so people walk past the rest") == "known"
    assert after("95% of shops put milk at the back") == "unsure"  # a number is looked up or goes


def test_a_safety_mistake_is_fixed_by_the_strong_model_even_when_money_is_short():
    writer = Writer(
        Claims(claims=[spidey(serious=True)]), Verdicts(verdicts=[verdict("false")]), RuntimeError(), left=0.049
    )  # fmt: skip
    run(writer, ["issue 14"])
    assert writer.calls[-1]["model"] == "claude-sonnet-5-5"


def test_a_wrong_caption_is_left_out_and_never_stops_the_video():
    ctx = PlanContext()
    plan = draft_plan(SOFT_LUXURY_POV, ctx)
    wrong = "issue 14, where it all began"
    plan = plan.model_copy(update={"captions": ["a good one", wrong], "cover_text": wrong})

    def at(p, text):
        return [x.text for x in facts._distinct(planner_lines(p))].index(text) + 1

    def writer(text):
        n = at(plan, text)
        return Writer(Claims(claims=[spidey(line=n)]), Verdicts(verdicts=[verdict("false")]), WriterUnavailable("no fix"))

    kept = check_facts(plan, SOFT_LUXURY_POV, ctx, writer=writer(wrong), fetch=shelf)
    assert kept.captions == ["a good one"] and kept.cover_text == plan.hook
    assert not fact_findings(kept) and kept.facts.facts[0].status == "fixed"
    # So does a dangerous one, and one that is also said inside a longer line.
    risky = writer(wrong)
    risky.answers[0].claims[0].serious = True
    longer = plan.model_copy(update={"hook": f"It was {wrong.upper()}, honestly"})
    n = [x.text for x in facts._distinct(planner_lines(longer))].index(wrong) + 1
    inside = Writer(Claims(claims=[spidey(line=n)]), Verdicts(verdicts=[verdict("false")]), WriterUnavailable("no fix"))  # fmt: skip
    for p, w in ((plan, risky), (longer, inside)):
        stopped = check_facts(p, SOFT_LUXURY_POV, ctx, writer=w, fetch=shelf)
        assert "blocker" in [f.severity for f in fact_findings(stopped)] and wrong in stopped.captions
    # Wrong in the video itself still stops it.
    said = check_facts(plan, SOFT_LUXURY_POV, ctx, writer=writer(plan.hook.strip()), fetch=shelf)
    assert [f.severity for f in fact_findings(said)] == ["blocker"]


def cutting(writer, lines):
    """Like run(), for a reel whose lines may be cut."""

    return facts.settle(
        writer, list(lines),
        lines_of=lambda item: [facts.Line("screen", t) for t in item],
        edit=lambda item, swaps: [n for t in item if (n := swaps.get(t, t))],
        subject="REEL_1", fetch=shelf, can_cut=True,
    )  # fmt: skip


def rewrite(text, line=2, **more):
    return Rewrites(correct_after_all=[], rewrites=[facts.Rewrite(line=line, instead=text)], **more)


def wrong(**more):
    return Claims(claims=[spidey(line=2, **more)]), Verdicts(verdicts=[verdict("false")])


REEL = ["a spider bit him", "it was issue 14", "he told nobody", "he should have"]


def test_a_line_still_wrong_after_its_correction_gets_a_stricter_second_go():
    # REEL_0088: the one rewrite kept the false half, and 4p of script went with it.
    writer = Writer(*wrong(), rewrite("issue 14 it was"), *wrong(), rewrite("it was issue 15"), Claims(claims=[]))
    after, check = cutting(writer, REEL)
    assert after[1] == "it was issue 15" and check.rating != "Failed"
    asked = [c["system"] for c in writer.calls if c["purpose"] == "fix_facts"]
    assert len(asked) == 2 and "corrected once already" not in asked[0] and "corrected once already" in asked[1]


def test_a_harmless_line_that_never_holds_is_cut_and_the_reel_goes_on():
    writer = Writer(*wrong(), rewrite("issue 14 it was"), *wrong(), rewrite("14 was the issue"), *wrong())
    after, check = cutting(writer, REEL)
    assert after == [REEL[0], *REEL[2:]]
    assert not [f for f in check.findings() if f[0] == "blocker"]


def test_a_false_point_or_a_danger_still_stops_the_reel():
    def stops(*answers):
        after, check = cutting(Writer(*answers), REEL)
        return len(after) == 4 and check.rating == "Failed"

    assert stops(*wrong(), rewrite("issue 14 it was"), *wrong(), rewrite("", point_is_false=True))
    # Left out, what could hurt somebody may be the very warning they needed.
    assert stops(*wrong(serious=True), rewrite("issue 14 it was"), *wrong(serious=True), rewrite(""))
    # Nobody read it a second time, so nobody can say that the reel stands without it.
    assert stops(*wrong(), rewrite("issue 14 it was"), *wrong(), WriterUnavailable("no money"))


def test_a_cut_line_takes_its_scene_with_it_and_a_pause_never_hides_a_line():
    from content_lab_factory.reels import canvas, planner

    blank = canvas.open_canvas(canvas.blank_animation())
    ctx = PlanContext(brief={"kind": "animation", "telling": "informative"})
    plan = draft_plan(SOFT_LUXURY_POV, ctx)
    scene = plan.beats[0].model_copy(update={"text": "", "cuts": []})
    said = ["[0.4s] Issue 14.", "It sold out.", "Nobody saw it coming.", "Then came the films."]
    plan = plan.model_copy(update={"beats": [scene.model_copy(update={"say": s}) for s in said], "logic": [], "hook": ""})
    seen = {}

    def settle(writer, item, **kw):
        seen["fixed"] = kw["edit"](item, {"Issue 14.": "Issue 15."})
        seen["cut"] = kw["edit"](item, {"It sold out.": ""})
        seen["opening"] = kw["edit"](item, {"Issue 14.": ""})
        return item, facts.FactCheck()

    old, planner.facts.settle = planner.facts.settle, settle
    try:
        check_facts(plan, blank, ctx, writer=None)
    finally:
        planner.facts.settle = old
    assert seen["fixed"].beats[0].say == "Issue 15."
    assert [b.say for b in seen["cut"].beats] == [said[0], *said[2:]]
    assert seen["opening"] is None


def test_a_line_backed_by_the_quran_and_an_article_together_is_backed():
    """REEL_0115: 8.6p of script thrown away for a caption whose two halves were both confirmed."""

    quran = "Indeed, Allah loves those who fight in His cause in a row as though they are a single structure joined firmly."
    sources = {"Quran 61:4": [quran], "As-Saff": ["As-Saff is the 61st chapter of the Quran with 14 verses (āyāt)."]}
    quoted = f"with 14 verses (āyāt)\n{quran}"
    assert facts._source_of(quoted, sources) == "Quran 61:4"
    assert facts._source_of("with 14 verses (āyāt)", sources) == "As-Saff"
    assert not facts._source_of(f"with 15 verses (āyāt)\n{quran}", sources)
