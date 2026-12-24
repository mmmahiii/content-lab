"""The text reel looks: what the writer must give each one, reading time, batch colours and the
files the live preview shares with the finished reel."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.reels import builder, looks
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


def answer(deck: CardDeck, lines: list[str] | None = None, extras=None):
    """A writer that fills every scene, and records what it was asked."""

    asked: list[dict] = []

    def respond(**args):
        asked.append(args)
        fields = {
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
                else [[f"extra {n}" for n in range(len(s.extras))] for s in deck.scenes]
            )
        return args["output"](**fields)

    return respond, asked


@pytest.mark.parametrize("name", STARTERS)
def test_every_starter_saves_as_a_template_that_can_be_read(name):
    deck = CardDeck.model_validate(STARTERS[name])
    spec = builder.template(deck)
    assert spec.cards == deck
    assert looks.contrast(deck.ink, deck.paper) >= 4.5
    for scene in deck.scenes:
        assert scene.seconds >= looks.reading_seconds(scene, deck.screen) - 0.06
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
        sent.update(json.loads(kw["prompt"]))
        return builder.LookCopy(
            subject="Dinner", subject_visuals=["phone"], lines=[f"line number {i}" for i in range(6)],
            caption="c", comment="q", extras=[[] for _ in range(6)],
        )

    factory.writer.structured = structured
    _, drawn = builder.compose(factory.writer, deck, PlanContext(seed="REEL_0001"))
    assert [s["label"] for s in sent["scenes"]] == ["Priya", "Tom", "Priya", "Marcus", "", "Priya"]
    assert [s.label for s in drawn.scenes] == [s.label for s in deck.scenes]
