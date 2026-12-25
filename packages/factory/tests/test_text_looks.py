"""The text reel looks: what the writer must give each one, reading time, batch colours and the
files the live preview shares with the finished reel."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.reels import builder, clear, looks
from content_lab_factory.reels import line as line_module
from content_lab_factory.reels.planner import PlanContext
from content_lab_factory.reels.spec import CardDeck
from content_lab_factory.render.designed import DesignedRenderError
from content_lab_factory.studio.npcs import NpcStore

STARTERS = {
    s["id"]: s["deck"]
    for s in json.loads((looks.KIT / "starters.json").read_text(encoding="utf-8"))
}


def deck_for(screen: str) -> CardDeck:
    return CardDeck.model_validate(
        next(d for d in STARTERS.values() if d.get("screen", "paper") == screen)
    )


def fitting(screen: str, scene: int, count: int) -> list[str]:
    """Small words of the kind each look asks for."""

    first = {"diary": f"{8 + scene}:00", "reviews": "4", "switches": "Off"}.get(screen, "extra 0")
    return [first, *(f"extra {n}" for n in range(1, count))][:count]


def answer(deck: CardDeck, lines: list[str] | None = None, extras=None):
    """A writer that fills every scene, and records what it was asked."""

    asked: list[dict] = []

    def respond(**args):
        if args["purpose"].startswith("clear_"):
            return None  # no second reader here: see the tests at the end
        asked.append(args)
        fields = {
            "premise": "A kettle and its owner",
            "subject": "kettles",
            "subject_visuals": ["kettle"],
            "lines": lines or [f"Line *{i}* about kettles" for i in range(len(deck.scenes))],
            "caption": "Tea",
            "comment": "Yours?",
        }
        if "answer" in args["output"].model_fields:
            fields["answer"] = "kettles"
        if "extras" in args["output"].model_fields:
            fields["extras"] = (
                extras
                if extras is not None
                else [fitting(deck.screen, i, len(s.extras)) for i, s in enumerate(deck.scenes)]
            )
        return args["output"](**fields)

    return respond, asked


@pytest.mark.parametrize("name", STARTERS)
def test_every_starter_saves_as_a_template_that_can_be_read(name):
    deck = CardDeck.model_validate(STARTERS[name])
    spec = builder.template(deck)
    assert spec.cards == deck
    assert looks.contrast(deck.ink, deck.paper) >= 4.5
    for i, scene in enumerate(deck.scenes):
        assert scene.seconds >= looks.reading_seconds(scene, deck.screen, i == 0) - 0.06
        assert len(looks.bare(scene.text).split()) <= looks.screens()[deck.screen]["words"]


@pytest.mark.parametrize("screen", list(looks.screens()))
def test_each_look_gets_its_own_words_and_extras(factory, monkeypatch, screen):
    deck = deck_for(screen)
    respond, asked = answer(deck)
    monkeypatch.setattr(factory.writer, "structured", respond)
    plan, drawn = builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))
    prompt = json.loads(asked[0]["prompt"])
    assert prompt["screen"]["voice"] == looks.screens()[screen]["voice"]
    for scene, filled, beat, sent in zip(
        deck.scenes, drawn.scenes, plan.beats, prompt["scenes"], strict=True
    ):
        assert "*" not in beat.text
        assert len(filled.extras) == len(scene.extras)
        assert beat.seconds == filled.seconds >= scene.seconds
        if scene.fixed:
            assert filled.extras == scene.extras
        else:
            assert sent.get("text") is None  # the example must not pull the writer back
            assert filled.text.count("*") == 2  # stars are kept for drawing


def test_missing_extras_are_refused(factory, monkeypatch):
    deck = deck_for("quiz")
    respond, _ = answer(deck, extras=[[] for _ in deck.scenes])
    monkeypatch.setattr(factory.writer, "structured", respond)
    with pytest.raises(ValueError, match="left out"):
        builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))


def test_longer_lines_stay_up_longer():
    deck = deck_for("paper")
    deck.scenes[0].seconds = 1
    deck.scenes[0].text = "one two three four five six seven eight nine ten eleven twelve"
    assert looks.paced(deck).scenes[0].seconds == 3.5
    assert deck.scenes[0].seconds == 1


def test_one_sided_choice_and_answerless_quiz_cannot_be_saved():
    versus, quiz = deck_for("versus"), deck_for("quiz")
    next(s for s in versus.scenes if s.extras).extras = ["Toast"]
    with pytest.raises(ValueError, match="two sides"):
        builder.template(versus)
    for scene in quiz.scenes:
        scene.extras = []
    with pytest.raises(ValueError, match="at least one scene"):
        builder.template(quiz)


def test_batch_looks_differ_and_apps_stay_believable():
    for screen in ("paper", "texts"):
        deck = deck_for(screen).model_copy(update={"vary": True})
        batch = [looks.recoloured(deck, turn, "REEL_0001") for turn in range(5)]
        assert batch[0] == deck
        assert len({(d.paper, d.accent) for d in batch}) == 5
        for d in batch:
            assert looks.contrast(d.ink, d.paper) >= 4.5
        if screen == "texts":
            # A phone is only ever in day or night colours.
            assert {d.paper for d in batch} == {deck.paper, looks.NIGHT["paper"]} or {
                d.paper for d in batch
            } == {deck.paper, looks.DAY["texts"]["paper"]}
        else:
            assert len({d.font for d in batch}) >= 4
    same = deck.model_copy(update={"vary": False})
    assert looks.recoloured(same, 3, "REEL_0001") == same


def test_old_saved_templates_load_and_save_unchanged():
    old = {
        "name": "Tiny trivia", "direction": "Ask first.", "font": "Inter", "paper": "#ddeeff",
        "ink": "#000000", "accent": "#aa0033",
        "scenes": [{"layout": "poster", "kind": "hook", "label": "Quiz", "text": "What glows?",
                    "fixed": False, "seconds": 3.0}],
    }  # fmt: skip
    deck = CardDeck.model_validate(old)
    assert deck.screen == "paper"
    assert deck.model_dump() == old


@pytest.mark.parametrize("broken", [False, True])
def test_a_reel_is_drawn_by_the_preview_code_or_flagged(factory, monkeypatch, broken):
    deck = deck_for("texts")
    respond, _ = answer(deck)
    monkeypatch.setattr(factory.writer, "structured", respond)
    monkeypatch.setattr(line_module, "render_available", lambda: True)
    monkeypatch.setattr(factory.line._bundle, "start", lambda: None)
    monkeypatch.setattr(factory.line._bundle, "wait", lambda: None)
    sent: list[dict] = []

    def draw(drawn, folder, out, **_):
        sent.append(drawn)
        # Never beside another reel's drawing: together each took several times as long.
        assert factory.line._browser.locked()
        if broken:
            raise DesignedRenderError("no browser today")
        card = builder.card_cut(deck_for("paper"), 0, "Hi")
        cuts = [replace(card, duration=s["seconds"]) for s in drawn["scenes"]]
        line_module.render_reel(
            cuts, line_module.CaptionTrack([]), out, subject="x", overlays=(),
            ffmpeg=factory.config.ffmpeg_bin,
        )  # fmt: skip
        return {"ms": 1}

    monkeypatch.setattr(line_module, "render_text_reel", draw)
    row = factory.line.templates.create(
        name=deck.name, spec=builder.template(deck), source="builder"
    )
    [rid] = factory.line.queue(template_id=row["id"], brief={"topic": "Kettles"}, run=False)
    reel = factory.line.make(rid)
    # The plain stand-in is never passed off as the real look.
    assert reel["status"] == ("needs_look" if broken else "ready"), reel["error"]
    assert sent[0]["scenes"][0]["text"] == "Line *0* about kettles"
    design = reel["recipe"]["design"]
    assert bool(design.get("fallback")) is broken
    assert bool(design.get("rendered")) is not broken


def test_preview_files_are_served_and_nothing_else(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    client = TestClient(server.app)
    font = next(server.FONTS.glob("*.woff2")).name
    sound = next(server.SOUNDS.glob("*.ogg")).name
    assert client.get(f"/builder/assets/fonts/{font}").status_code == 200
    assert client.get(f"/builder/assets/sounds/{sound}").status_code == 200
    for bad in ("fonts/OFL.txt", "sounds/..%2F..%2Fserver.py", f"sounds/{font}", "other/x"):
        assert client.get(f"/builder/assets/{bad}").status_code == 404


def test_every_look_is_ready_to_use_and_added_once(factory):
    factory.templates.ensure_looks()
    rows = [t for t in factory.templates.list() if t["spec"].get("cards")]
    assert {t["spec"]["cards"].get("screen", "paper") for t in rows} == set(looks.screens())
    factory.templates.update(rows[0]["id"], status="archived")
    factory.templates.ensure_looks()
    again = [t for t in factory.templates.list() if t["spec"].get("cards")]
    assert len(again) == len(rows)
    assert factory.templates.require(rows[0]["id"])["status"] == "archived"


def test_create_moves_through_the_looks_and_falls_back_without_a_writer(factory, monkeypatch):
    factory.templates.ensure_looks()
    page = factory.db.one("SELECT id FROM pages LIMIT 1") or factory.pages.create(handle="@x")
    store = NpcStore(
        db=factory.db, pages=factory.pages, templates=factory.templates, line=factory.line,
        spend=factory.spend,
    )  # fmt: skip
    old = store.batch_templates(page["id"], "Rice")
    assert old and not any(t["spec"].get("cards") for t in old)
    monkeypatch.setattr(factory.writer.claude, "enabled", True)
    first = store.batch_templates(page["id"], "Rice")
    assert {t["spec"]["cards"].get("screen", "paper") for t in first} == set(looks.screens())
    assert first == store.batch_templates(page["id"], "Rice")  # the preview is what gets made
    used = [t["id"] for t in first[:3]]
    for tid in used:
        factory.line.queue(template_id=tid, brief={"topic": "Rice"}, run=False)
    then = [t["id"] for t in store.batch_templates(page["id"], "Rice")]
    assert then[-3:] == used
    assert not any(t["spec"].get("cards") for t in store.batch_templates(page["id"], ""))


def test_the_writer_knows_the_page(factory, monkeypatch):
    deck = deck_for("notes")
    respond, asked = answer(deck)
    monkeypatch.setattr(factory.writer, "structured", respond)
    page = {"handle": "@k", "dna": {"voice": "dry and warm", "off_limits": ["diet talk"]}}
    builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001", page=page))
    sent = json.loads(asked[0]["prompt"])
    assert sent["page"] == {"voice": "dry and warm", "off_limits": "diet talk"}


def test_words_get_the_script_model_unless_the_reel_cannot_afford_it(factory, monkeypatch):
    deck = deck_for("notes")
    respond, asked = answer(deck)
    monkeypatch.setattr(factory.writer, "structured", respond)
    monkeypatch.setattr(type(factory.writer), "model", "claude-haiku-5-5")
    builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))
    factory.spend.set_reel_cap(0.01)
    builder.compose(factory.writer, deck, PlanContext(seed="REEL_0002"))
    assert [a["model"] for a in asked] == ["claude-sonnet-5-5", "claude-haiku-5-5"]


def test_a_deleted_first_go_has_time_and_new_words(factory, monkeypatch):
    deck = CardDeck.model_validate(STARTERS["almost-sent"])
    slow = next(s for s in deck.scenes if s.act == "rethink" and s.side == "me")
    plain = slow.model_copy(update={"act": "", "extras": []})
    assert looks.reading_seconds(slow, "texts") > looks.reading_seconds(plain, "texts") + 1.5
    respond, asked = answer(deck)
    monkeypatch.setattr(factory.writer, "structured", respond)
    _, drawn = builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))
    sent = json.loads(asked[0]["prompt"])["scenes"]
    assert [s.get("act", "") for s in sent] == [s.act for s in deck.scenes]
    assert [s.act for s in drawn.scenes] == [s.act for s in deck.scenes]
    assert all(s.extras == ["extra 0"] for s in drawn.scenes if s.extras)


def test_group_chat_tells_the_writer_who_is_speaking(factory):
    deck = next(d for d in (CardDeck.model_validate(x) for x in looks.starters())
                if d.name == "The group chat decides")
    sent = {}

    def structured(**kw):
        if kw["purpose"].startswith("clear_"):
            return None
        sent.update(json.loads(kw["prompt"]))
        return builder.LookCopy(
            premise="p", subject="Dinner", subject_visuals=["phone"], lines=[f"line number {i}" for i in range(6)],
            caption="c", comment="q", extras=[[] for _ in range(6)],
        )

    factory.writer.structured = structured
    _, drawn = builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))
    assert [s["label"] for s in sent["scenes"]] == ["Priya", "Tom", "Priya", "Marcus", "", "Priya"]
    assert [s.label for s in drawn.scenes] == [s.label for s in deck.scenes]


def tries(monkeypatch, factory, deck, *goes):
    """A writer that answers with each (lines, extras) in turn."""

    asked: list[dict] = []

    def respond(**args):
        if args["purpose"].startswith("clear_"):
            return None
        lines, extras = goes[min(len(asked), len(goes) - 1)]
        return answer(deck, lines, extras)[0](**args) if not asked.append(args) else None

    monkeypatch.setattr(factory.writer, "structured", respond)
    return asked


SEARCHES = ["how long does wood glue take to dry", "how to sand a shelf", "can a shelf be haunted"]


def test_search_suggestions_are_only_the_ending_and_never_cut_inside_a_word(factory, monkeypatch):
    deck = deck_for("search")
    extras = [
        ["how long does wood glue take to dry overnight", "on carpet", "On Carpet", "if it is raining"],
        ["quietly", "without waking anyone " * 5, "at 2am"],
        ["yes", "or just crooked"],
    ]
    asked = tries(monkeypatch, factory, deck, (SEARCHES, extras))
    _, drawn = builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))
    assert drawn.scenes[0].extras == ["overnight", "on carpet", "if it is raining"]
    # One that can't be shown whole is left out, after asking once for a shorter one.
    assert drawn.scenes[1].extras == ["quietly", "at 2am"]
    assert json.loads(asked[1]["prompt"])["fix_these_and_keep_what_works"] == [
        "Scene 2: give 3 suggestions, all different and only a few words each."
    ]


def test_words_that_do_not_fit_get_one_better_go(factory, monkeypatch):
    deck = deck_for("versus")
    lines = ["Keep one", "Now this", "Last one"]
    good = [["Tea", "Coffee"], ["Bath", "Shower"], ["Cats", "Dogs"]]
    asked = tries(monkeypatch, factory, deck, (lines, [["Tea", "tea"], *good[1:]]), (lines, good))
    _, drawn = builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))
    assert drawn.scenes[0].extras == good[0]
    assert len(asked) == 2

    asked = tries(monkeypatch, factory, deck, (lines, [["Tea", "tea"], *good[1:]]))
    with pytest.raises(ValueError, match="different"):
        builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))
    assert len(asked) == 2  # never a third


def test_a_usable_first_go_is_kept_when_there_is_no_money_for_another(factory, monkeypatch):
    deck = deck_for("notes")
    lines = ["things i said", "one two three", "one two three", "four", "five"]
    asked = tries(monkeypatch, factory, deck, (lines, None))
    monkeypatch.setattr(
        type(factory.spend), "spent_on", lambda self, reel, purpose=None: 0.1 if asked and not purpose else 0.0
    )
    _, drawn = builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))
    assert [s.text for s in drawn.scenes] == lines
    assert len(asked) == 1


def test_small_words_are_made_right_for_their_look():
    assert looks.fitted_extras("reviews", "x", ["5 stars", "Dave"], 2) == (["5", "Dave"], [], [])
    assert looks.fitted_extras("switches", "x", ["OFF"], 1) == (["Off"], [], [])
    assert looks.fitted_extras("switches", "x", ["sometimes"], 1)[1]
    assert looks.fitted_extras("reviews", "x", ["terrible"], 1)[1]
    assert not looks.diary_faults(["7:00", "14:05", "23:50", "0:20"])
    assert looks.diary_faults(["7:00", "6:30"])
    assert looks.diary_faults(["7am"])


def test_long_choices_that_shorten_to_the_same_words_are_refused():
    ends = [f"spend the rest of your life living near {c}" for c in ("London", "Chicago")]
    assert looks.fitted_extras("versus", "x", ends, 2)[1]


def test_a_suggestion_that_shares_only_some_typed_words_is_shown_whole():
    typed = "is it too late to finish something i started in march"
    given = [
        "is it too late to finish something i started for someone else",
        "is it too late to finish a shelf i abandoned in spring",
    ]
    assert looks.fitted_extras("search", typed, given, 2) == (given, [], [])
    deck = deck_for("search").model_dump()
    deck["scenes"][0]["extras"] = given
    CardDeck.model_validate(deck)
    with pytest.raises(ValueError, match="at most 44"):
        CardDeck.model_validate(deck | {"screen": "quiz"})


def test_a_receipt_adds_up_unless_its_total_is_a_joke():
    deck = deck_for("receipt")
    deck.scenes[-1].extras = ["£50.00"]
    looks.add_up(deck.scenes)
    assert deck.scenes[-1].extras == ["£37.00"]
    deck.scenes[-1].extras = ["my dignity"]
    looks.add_up(deck.scenes)
    assert deck.scenes[-1].extras == ["my dignity"]


@pytest.mark.parametrize("screen", list(looks.screens()))
def test_the_writer_is_told_how_each_look_works(factory, monkeypatch, screen):
    deck = deck_for(screen)
    respond, asked = answer(deck)
    monkeypatch.setattr(factory.writer, "structured", respond)
    builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))
    assert len(asked) == 1
    sent = json.loads(asked[0]["prompt"])
    assert sent["screen"]["craft"] == looks.screens()[screen]["craft"]
    # A scene is only asked for small words when its design has some.
    assert [("extras" in s) for s in sent["scenes"]] == [bool(s.extras) for s in deck.scenes]


def second_reader(monkeypatch, factory, deck, writes, reads):
    """A writer whose lines are read by a stranger. Each read is (scenes not got, matches)."""

    seen: list[dict] = []
    wrote: list[dict] = []

    def respond(**args):
        if args["purpose"] == "clear_read":
            seen.append(args)
            missed = reads[len(wrote) - 1][0]
            return clear.Read(
                lines=[
                    clear.LineRead(line=i, told_me="an airport?", at_once=i not in missed)
                    for i in range(1, len(deck.scenes) + 1)
                ],
                whole_reel="something about flights",
            )
        if args["purpose"] == "clear_match":
            seen.append(args)
            _, understood, post = reads[len(wrote) - 1]
            return clear.Match(problem="It never says who.", understood=understood, post_matches=post)
        wrote.append(args)
        return answer(deck, writes[len(wrote) - 1])[0](**args)

    monkeypatch.setattr(factory.writer, "structured", respond)
    return wrote, seen


CRYPTIC = ["Now boarding: worst", "Gate 5: the Hulk", "Last call: Stark", "Gate closed: Thanos"]
PLAIN = ["Three snaps, *ranked*", "Thanos wiped out half", "Hulk brought them back", "Stark won it"]


def test_lines_a_stranger_has_to_decode_are_rewritten_once(factory, monkeypatch):
    deck = deck_for("flap")
    wrote, seen = second_reader(
        monkeypatch, factory, deck, [CRYPTIC, PLAIN], [({2, 4}, False, False), (set(), True, True)]
    )
    _, drawn = builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))
    assert [s.text for s in drawn.scenes] == PLAIN
    fixes = json.loads(wrote[1]["prompt"])["fix_these_and_keep_what_works"]
    assert len(fixes) == 4 and "Scene 2" in fixes[0] and "caption" in fixes[3]
    assert {a["model"] for a in seen} == {"claude-haiku-5-5"}
    # The stranger never sees what the reel was meant to say.
    assert "A kettle and its owner" not in seen[0]["prompt"]
    assert "A kettle and its owner" in seen[1]["prompt"]


def test_a_clear_reel_is_written_once_and_the_clearer_try_wins(factory, monkeypatch):
    deck = deck_for("flap")
    wrote, _ = second_reader(monkeypatch, factory, deck, [PLAIN], [(set(), True, True)])
    builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))
    assert len(wrote) == 1
    wrote, _ = second_reader(
        monkeypatch, factory, deck, [PLAIN, CRYPTIC], [({3}, True, True), ({1, 2, 3}, False, True)]
    )
    _, drawn = builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))
    assert [s.text for s in drawn.scenes] == PLAIN and len(wrote) == 2


@pytest.mark.parametrize(
    ("topic", "best", "never"),
    [
        ("ranking every infinity gauntlet wielder from worst to best", "ranking", "flap"),
        ("tea vs coffee", "versus", "receipt"),
        ("why your roast potatoes go soggy", "marker", "terminal"),
        ("leftover rice turned into crispy cakes", "paper", "switches"),
        ("trying to sleep on a Sunday", "terminal", "ranking"),
    ],
)
def test_the_look_suits_the_topic(topic, best, never):
    groups = looks.suiting(topic)
    assert best in groups[0]
    assert not any(never in g for g in groups)
    assert {s for g in groups for s in g} <= set(looks.screens())


def test_create_picks_a_look_that_suits_and_keeps_big_batches_varied(factory, monkeypatch):
    factory.templates.ensure_looks()
    page = factory.db.one("SELECT id FROM pages LIMIT 1") or factory.pages.create(handle="@x")
    store = NpcStore(
        db=factory.db, pages=factory.pages, templates=factory.templates, line=factory.line,
        spend=factory.spend,
    )  # fmt: skip
    monkeypatch.setattr(factory.writer.claude, "enabled", True)
    topic = "ranking every Batman villain"
    one = store.suited_templates(page["id"], topic, 1)
    assert [t["spec"]["cards"]["screen"] for t in one] == ["ranking"]
    many = {t["spec"]["cards"].get("screen", "paper") for t in store.suited_templates(page["id"], topic, 5)}
    assert many == {"ranking", *looks.PLAIN}


def test_flipping_letters_do_not_eat_the_reading_time():
    scene = deck_for("flap").scenes[1].model_copy(update={"text": "HULK BROUGHT EVERYONE BACK"})
    plain = looks.reading_seconds(scene, "slam")
    assert looks.reading_seconds(scene, "flap") == pytest.approx(plain + 0.8)
    assert looks.reading_seconds(scene, "flap", first=True) == pytest.approx(plain)
    longer = scene.model_copy(update={"text": "HULK BROUGHT 1000000 BACK"})
    short = scene.model_copy(update={"text": "HULK BROUGHT THEM BACK"})
    assert looks.reading_seconds(longer, "slam") > looks.reading_seconds(short, "slam")
