"""Reels of 25 and 26 December 2026 that were stopped although their scripts were usable."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_facts import Writer as FactsWriter
from test_facts import run, verdict
from test_repair import FIX, Repairer
from test_sharpen import BLANK, GOOD, Writer, _plan

from content_lab_factory.providers.llm import (
    ANSWER_TOOL,
    AnswerUnreadable,
    ClaudeWriter,
    WriterUnavailable,
    _tool_answer,
    reread,
    salvage,
)
from content_lab_factory.reels import canvas, facts
from content_lab_factory.reels.facts import Claim, Claims, Rewrites, Verdict, Verdicts
from content_lab_factory.reels.planner import PlanContext, ReelPlan, Repair, plan_reel, police
from content_lab_factory.spend import SpendBlocked

# ---- REEL_0047: an opening line spread over two cuts was glued into one that was too long


LINES = ["someone left their draft", "one sentence. three years old"]


def split_opening(text=""):
    data = _plan().model_dump()
    cut = data["beats"][0]["cuts"][0]
    data["beats"][0] |= {"text": text, "cuts": [cut | {"text": line} for line in LINES]}
    return ReelPlan.model_validate(data)


def test_an_opening_spread_over_two_cuts_stays_that_way_and_passes_first_time():
    class Opening(Writer):
        def structured(self, **kw):
            given = super().structured(**kw)
            return split_opening() if kw["output"] is ReelPlan else given

    writer = Opening([], GOOD)
    plan = writer.write()
    assert "rewrite_script" not in writer.purposes() and plan.review.passed
    # The line cleans the plan again before drawing it.
    for _ in range(2):
        plan, findings = police(plan, canvas.fit(BLANK, plan), PlanContext())
        assert [c.text for c in plan.beats[0].cuts] == LINES
        assert not [f for f in findings if f.severity == "blocker"]


def test_an_opening_that_disagrees_with_its_cuts_still_shows_the_written_opening():
    plan = split_opening("the most valuable thing i own")
    clean, _ = police(plan, canvas.fit(BLANK, plan), PlanContext())
    assert clean.beats[0].cuts[0].text == "the most valuable thing i own"


def test_one_opening_cut_that_is_really_too_long_is_still_sent_back():
    plan = split_opening()
    plan.beats[0].cuts[0].text = "someone left their draft here one very long sentence ago"
    plan.beats[0].text = " ".join(c.text for c in plan.beats[0].cuts)
    _, findings = police(plan, canvas.fit(BLANK, plan), PlanContext())
    assert "voice" in [f.check for f in findings if f.severity == "blocker"]


# ---- REEL_0046: a script that couldn't be read ended the reel and left no trace


NOTES = ["posting_note", "music_mood", "hashtags", "pinned_comment", "alt_text", "cover_text"]


def test_a_script_without_its_side_notes_is_still_a_script():
    data = _plan().model_dump()
    for name in NOTES:
        del data[name]
    for beat in data["beats"]:
        del beat["text"], beat["shot"]["mood_tags"]
    plan = salvage(ReelPlan, data)
    assert plan and len(plan.beats) == 3 and plan.beats[0].cuts == _plan().beats[0].cuts
    assert plan.posting_note == "" and plan.music_mood == "no music"
    # The writer is still asked for them.
    assert set(NOTES) <= set(ReelPlan.model_json_schema()["required"])


# ---- REEL_0061: two complete scripts were paid for and lost over a note nobody sees


def test_a_complete_script_is_kept_whatever_note_is_missing(factory):
    whole = _plan().model_dump(exclude_none=True)
    whole["intention"] = "a laugh at the one who keeps losing " * 9
    for name in ("concept", "hook", "captions", "subject_visuals"):
        data = {k: v for k, v in whole.items() if k != name} | {"logic": ""}
        create, go = ask(factory, reply(data))
        plan = go()
        assert create.call_count == 1 and len(plan.beats) == len(whole["beats"])
        assert plan.concept and plan.captions[0] and plan.subject and plan.subject_visuals[0]
        assert 0 < len(plan.intention) <= 240 and plan.logic == []
    assert not factory.db.events_for("REEL_0001")
    # They're still asked for: only leaving one out is forgiven.
    assert {"concept", "hook", "captions"} <= set(ReelPlan.model_json_schema()["required"])


def test_a_scene_is_not_dropped_for_a_missing_camera_role_or_length(factory):
    data = _plan().model_dump(exclude_none=True)
    del data["beats"][0]["shot"]["camera"], data["beats"][0]["role"], data["beats"][-1]["seconds"]
    _, go = ask(factory, reply(data))
    plan = go()
    assert len(plan.beats) == len(data["beats"])
    plan, _ = police(plan, canvas.fit(BLANK, plan), PlanContext())
    assert all(b.shot.camera and b.seconds > 0 for b in plan.beats)


def test_a_redo_uses_the_script_already_paid_for(factory, monkeypatch):
    from content_lab_factory.reels import line, redo

    def lost(reel_id, **change):
        data = _plan().model_dump(exclude_none=True) | change
        detail = {"purpose": "plan_reel", "reply": json.dumps([data])}
        factory.db.log_event(reel_id, "unreadable_answer", detail)
        factory.db.execute("UPDATE reels SET status = 'failed' WHERE id = ?", (reel_id,))

    def again(reel_id):
        return redo.redo(factory.line, [reel_id], run=False)["made"][0]["id"]

    brief = {"kind": "animation", "topic": "t"}
    [first] = factory.line.queue(template_id=None, brief=brief, run=False)
    lost(first, hook="the older one")
    lost(first, hook="the newer one")
    second = again(first)
    given = []

    def stop(*_, draft=None, **__):
        given.append(draft)
        raise line.WriterUnavailable("no credit")

    monkeypatch.setattr(line, "plan_reel", stop)
    factory.line.make(second)
    assert given[-1].hook == "the newer one"
    factory.line.make(again(second))  # still waiting when that redo stopped before using it
    assert given[-1].hook == "the newer one"
    # A reel that did get a script is redone with a fresh one.
    factory.db.execute("UPDATE reels SET plan = ? WHERE id = ?", (json.dumps({"hook": "x"}), first))
    assert factory.line._paid_script(second) is None


def test_a_saved_script_is_read_again_however_it_was_written():
    data = _plan().model_dump(exclude_none=True)
    for block in (data, json.dumps(data), "Here it is:\n" + json.dumps(data), {"script": data}):
        assert reread(ReelPlan, json.dumps([block])).hook == data["hook"]
    assert reread(ReelPlan, json.dumps([data])[:-9]) is None
    assert reread(ReelPlan, json.dumps(["sorry, no"])) is None


def test_a_paid_script_is_reviewed_but_not_bought_again():
    writer = Writer([], GOOD)
    plan, source = plan_reel(BLANK, PlanContext(), writer=writer, draft=_plan())
    assert source == "claude" and plan.review.passed and writer.purposes()
    assert not {"plan_reel", "reel_ideas", "pick_idea"} & set(writer.purposes())


def reply(data):
    return SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", name=ANSWER_TOOL, input=data)],
        usage=SimpleNamespace(input_tokens=100, output_tokens=50),
        model="claude-sonnet-5-5",
        stop_reason="tool_use",
    )


def ask(factory, *replies, purpose="plan_reel"):
    client = Mock()
    client.beta.messages.create.side_effect = list(replies)
    writer = ClaudeWriter(
        spend=factory.spend, model="claude-sonnet-5-5", enabled=True, client=client
    )
    call = {"purpose": purpose, "system": "s", "prompt": "p", "output": ReelPlan}
    return client.beta.messages.create, lambda: writer.structured(**call, subject="REEL_0001")


def unreadable():
    data = _plan().model_dump(exclude_none=True)
    del data["beats"]
    return reply(data)


def test_an_unreadable_script_is_saved_and_asked_for_once_more(factory):
    create, go = ask(factory, unreadable(), reply(_plan().model_dump(exclude_none=True)))
    assert go().hook == _plan().hook and create.call_count == 2
    [event] = factory.db.events_for("REEL_0001")
    assert event["kind"] == "unreadable_answer"
    assert "beats: Field required" in event["detail"]["problems"]
    assert _plan().hook in event["detail"]["reply"]
    # Both answers were paid for, and both count against the reel.
    rows = factory.db.all("SELECT cost_gbp FROM spend WHERE subject = 'REEL_0001'")
    assert len(rows) == 2 and all(r["cost_gbp"] > 0 for r in rows)


def test_it_is_asked_for_once_more_and_no_further(factory):
    create, go = ask(factory, unreadable(), unreadable())
    with pytest.raises(WriterUnavailable, match="no usable answer"):
        go()
    assert create.call_count == 2 and len(factory.db.events_for("REEL_0001")) == 2


def test_no_money_for_a_second_script_reports_the_first_problem(factory, monkeypatch):
    create, go = ask(factory, unreadable())
    real, calls = factory.spend.authorize, []

    def authorize(**kw):
        calls.append(kw)
        if len(calls) > 1:
            raise SpendBlocked("over the reel limit", reason="reel_cap")
        return real(**kw)

    monkeypatch.setattr(factory.spend, "authorize", authorize)
    with pytest.raises(AnswerUnreadable):
        go()
    assert create.call_count == 1 and factory.spend.reserved_gbp() == 0


# ---- REEL_0048: true rice advice was stopped for want of one quotation covering all of it


RICE = "cooked rice can carry spores that survive the cooking. cool it within an hour, eat it within a day"
SPORES = "spores of Bacillus cereus, which can survive cooking"
COOL = "put it in the fridge within one hour and eat it within 24 hours"


def claim(says):
    return Claim(line=1, claim=says, serious=True, look_up=[])


def offline(_):
    raise OSError("no route")


def test_rice_advice_is_backed_fact_by_fact():
    writer = FactsWriter(
        Claims(claims=[claim("Spores in rice survive cooking"), claim("Cool rice within an hour")]),
        Verdicts(verdicts=[verdict("true", SPORES), verdict("true", COOL, claim=2)]),
    )
    _, check = run(writer, [RICE], fetch=offline)
    assert check.rating == "Passed" and not check.findings()
    assert {f.source for f in check.facts} == {facts.FOOD_SOURCE}
    assert "several claims" in writer.calls[0]["system"]


@pytest.mark.parametrize(
    ("words", "rating"),
    [
        (f"{SPORES}\n{COOL}", "Passed"),
        ("Reheating\ndoesn't get rid of those toxins.", "Passed"),
        (f"{SPORES}\nrice keeps for a week in the fridge", "Failed"),
        ("", "Failed"),
    ],
)
def test_every_quotation_has_to_be_real(words, rating):
    writer = FactsWriter(
        Claims(claims=[claim("Rice carries spores and should be cooled within an hour")]),
        Verdicts(verdicts=[Verdict(claim=1, verdict="true", source_words=words, actually="")]),
        Rewrites(correct_after_all=[1], rewrites=[]),
    )
    _, check = run(writer, [RICE], fetch=offline)
    assert check.rating == rating
    assert check.facts[0].unmatched_words == ("" if rating == "Passed" else words)


def test_one_unbacked_safety_claim_still_stops_the_reel():
    writer = FactsWriter(
        Claims(claims=[claim("Cool rice within an hour"), claim("Rice keeps for a week")]),
        Verdicts(verdicts=[verdict("true", COOL), verdict("unsure", "", claim=2)]),
        Rewrites(correct_after_all=[2], rewrites=[]),
    )
    _, check = run(writer, [RICE], fetch=offline)
    assert [s for s, _ in check.findings()] == ["blocker"]


# ---- REEL_0050 and REEL_0056: scripts that scored well enough were stopped by a suggestion


HINT = "Consider ending with a closing line"
FAIR = GOOD.model_copy(update={"payoff": 1, "glance": 1, "problem": HINT})
FUZZY = FAIR.model_copy(update={"lands": 1})

SINGLE = GOOD.model_copy(update={"payoff": 1})
SIX = ("makes_sense", "payoff", "clear_subject", "density", "glance", "lands")
CLEAN_BUT_WORSE = FUZZY.model_copy(update={"problem": ""})


def test_a_rewrite_that_settles_the_suggestion_wins_even_one_mark_down():
    plan = Repairer([FIX], GOOD.model_copy(update={"problem": HINT}), SINGLE).write()
    assert plan.payoff == "it was mum" and plan.review == SINGLE


def stopped(plan):
    return [f for f in police(plan, canvas.fit(BLANK, plan), PlanContext())[1] if f.severity == "blocker"]


def test_a_suggestion_earns_one_rewrite_and_then_the_reel_is_made():
    writer = Repairer([FIX], FAIR, FAIR)
    plan = writer.write()
    assert plan.payoff == "it was mum" and not stopped(plan)
    assert [c["model"] for c in writer.calls if c["purpose"] == "rewrite_script"] == [
        "claude-sonnet-5-5"
    ]
    _, findings = police(plan, canvas.fit(BLANK, plan), PlanContext())
    assert [(f.severity, HINT in f.message) for f in findings if f.check == "script"] == [
        ("warning", True)
    ]


@pytest.mark.parametrize("after", [FUZZY, GOOD.model_copy(update={"payoff": 0}), CLEAN_BUT_WORSE])
def test_a_rewrite_that_does_worse_is_dropped(after):
    first = GOOD.model_copy(update={"problem": HINT}) if after is CLEAN_BUT_WORSE else FAIR
    plan = Repairer([FIX], first, after).write()
    assert plan.beats == _plan().beats and plan.review == first and not stopped(plan)


@pytest.mark.parametrize("why", [SpendBlocked("limit", reason="reel_cap"), AnswerUnreadable("no")])
def test_a_usable_script_survives_a_rewrite_that_never_came(why):
    class Broke(Repairer):
        def structured(self, **kw):
            if kw["purpose"] == "rewrite_script":
                raise why
            return super().structured(**kw)

    plan = Broke([], FAIR).write()
    assert plan.review == FAIR and not stopped(plan)


@pytest.mark.parametrize(
    "bad",
    [
        GOOD.model_copy(update={"lands": 0, "problem": "No point"}),
        GOOD.model_copy(update=dict.fromkeys(SIX, 1) | {"voice": 1}),
        FAIR.model_copy(update={"unsure_facts": ["a week"]}),
    ],
)
def test_a_script_that_really_fails_is_still_stopped(bad):
    plan = Repairer([FIX, FIX], bad, bad, bad).write()
    assert stopped(plan)


def test_a_weak_script_gets_both_rewrites_then_the_best_one_is_made_with_a_note():
    """REEL_0057: a failed draft, then five weak marks, then four. Nothing was broken."""

    four = GOOD.model_copy(update=dict.fromkeys(("density", "lands", "makes_sense", "payoff"), 1))
    five = four.model_copy(update={"glance": 1})
    writer = Repairer([FIX, FIX], GOOD.model_copy(update={"lands": 0}), five, four)
    plan = writer.write()
    assert plan.review == four and not stopped(plan)
    assert [c["purpose"] for c in writer.calls].count("rewrite_script") == 2
    [note] = [
        f for f in police(plan, canvas.fit(BLANK, plan), PlanContext())[1] if f.check == "script"
    ]
    assert note.severity == "warning" and "Weak: makes sense, payoff" in note.message


def test_an_answer_inside_one_extra_layer_is_read():
    fix = FIX.model_dump()
    for given, read in (({"repair": fix}, FIX), ({"repair": "nothing"}, None)):
        block = SimpleNamespace(type="tool_use", name=ANSWER_TOOL, input=given)
        assert _tool_answer(SimpleNamespace(content=[block]), Repair) == read


def test_the_reviewer_is_not_shown_an_empty_ending_note():
    writer = Writer([], GOOD)
    writer.write()
    prompt = next(c["prompt"] for c in writer.calls if c["purpose"] == "review_script")
    assert '"payoff"' not in prompt and '"logic"' not in prompt


def test_scenes_written_out_as_text_are_read():
    fixed = salvage(Repair, {"scenes": json.dumps([{"keep": 1}, {"keep": 2}]), "hook": "hi"})
    assert [s.keep for s in fixed.scenes] == [1, 2] and fixed.hook == "hi"
    assert salvage(Repair, {"scenes": "not a list"}) is None


def test_scenes_whose_text_runs_on_into_the_rest_of_the_answer_are_read():
    """REEL_0074's rewrite, whole and paid for, came as {"scenes": "[...], \\"hook\\": ...}"}."""

    whole = json.dumps({"scenes": [{"keep": 1}, {"keep": 2}], "hook": "hi", "story": "a queue"})
    block = {"scenes": whole.removeprefix('{"scenes": ')}
    fixed = reread(Repair, json.dumps(["", block]))
    assert [s.keep for s in fixed.scenes] == [1, 2] and fixed.hook == "hi" and fixed.story == "a queue"
    assert salvage(Repair, {"scenes": block["scenes"][:-9]}) is None


def test_fields_run_together_by_their_marks_are_taken_apart():
    from pydantic import BaseModel

    class Plan(BaseModel):
        subject: str = ""
        seen: list[str] = []
        hook: str = ""

    ran_on = 'Tony watching footage</subject>\n<parameter name="seen">["old TV", "bunker"]'
    plan = salvage(Plan, {"subject": ran_on, "seen": [ran_on], "hook": "a < b </i>"})
    assert plan == Plan(subject="Tony watching footage", seen=["old TV", "bunker"], hook="a < b </i>")
