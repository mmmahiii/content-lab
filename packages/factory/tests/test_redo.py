from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.reels import design, redo
from content_lab_factory.reels.line import (
    ReelError,
    only_the_pictures_failed,
    only_the_voice_failed,
)


@pytest.fixture()
def client(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    monkeypatch.setattr(factory.line, "start", lambda reel_id: None)  # nothing is made here
    return TestClient(server.app)


def _page(factory, status="active", dna="approved"):
    factory.db.execute(
        "INSERT INTO pages(id, handle, platform, status, dna, dna_status, created_at, updated_at)"
        " VALUES ('PAGE_900', '@test', 'instagram', ?, '{}', ?, 'now', 'now')",
        (status, dna),
    )
    return "PAGE_900"


def _failed(factory, *, page=None, template=None, **brief):
    [reel_id] = factory.line.queue(
        template_id=template, page_id=page, brief=brief or None, run=False
    )
    factory.db.execute(
        "UPDATE reels SET status = 'failed', error = 'no credit' WHERE id = ?", (reel_id,)
    )
    return reel_id


def _text_template(factory):
    return factory.line.mix_templates(None)[0]


def _brief(factory, reel_id):
    return factory.db.get_setting(f"reel_brief:{reel_id}")


def test_a_redo_keeps_every_choice(factory, client):
    page, template = _page(factory), _text_template(factory)
    drawn = _failed(
        factory, page=page, kind="animation", topic="a cracked laptop", themes=["work"],
        angle="POV hook", quality="3d", style="STYLE_1",
    )  # fmt: skip
    text = _failed(factory, page=page, template=template, kind="text", topic="onions")
    res = client.post("/reels/redo", json={"reel_ids": [drawn, text]})
    assert res.status_code == 202
    made = {m["redo_of"]: m["id"] for m in res.json()["made"]}
    assert set(made) == {drawn, text}
    for old, new in made.items():
        before, after = factory.line.require(old), factory.line.require(new)
        assert _brief(factory, new) == _brief(factory, old)
        assert (after["page_id"], after["template_id"]) == (page, before["template_id"])
        assert after["status"] == "queued" and before["status"] == "failed"
    rows = {r["id"]: r for r in client.get("/reels").json()["reels"]}
    assert rows[drawn]["redone_as"] == made[drawn]
    assert rows[made[drawn]]["redo_of"] == drawn
    assert rows[drawn]["topic"] == "a cracked laptop"  # it failed before it had a hook


def test_a_reel_without_saved_choices_repeats_its_template(factory, client):
    old = _failed(factory, template=_text_template(factory))
    [made] = client.post("/reels/redo", json={"reel_ids": [old]}).json()["made"]
    assert factory.line.require(made["id"])["template_id"] == factory.line.require(old)["template_id"]


def test_a_second_press_does_not_make_it_twice(factory, client):
    old = _failed(factory, kind="animation", topic="a kite")
    assert client.post("/reels/redo", json={"reel_ids": [old, old]}).status_code == 202
    again = client.post("/reels/redo", json={"reel_ids": [old]})
    assert again.status_code == 409 and "already being redone" in again.json()["detail"]
    new = redo.links(factory.db)[old]
    factory.db.execute("UPDATE reels SET status = 'failed' WHERE id = ?", (new,))
    assert client.post("/reels/redo", json={"reel_ids": [old]}).status_code == 202


def test_only_the_reels_that_cannot_be_redone_are_left_out(factory, client):
    page = _page(factory, status="paused")
    paused = _failed(factory, page=page, kind="animation", topic="rain")
    fine = _failed(factory, kind="animation", topic="sun")
    [busy] = factory.line.queue(template_id=None, brief={"kind": "animation"}, run=False)
    ids = [paused, fine, busy, "REEL_9999"]
    preview = client.post("/reels/redo/preview", json={"reel_ids": ids}).json()
    assert preview["ready"] == [fine]
    assert {s["id"] for s in preview["skipped"]} == {paused, busy, "REEL_9999"}
    count = len(factory.line.list())
    res = client.post("/reels/redo", json={"reel_ids": ids}).json()
    assert [m["redo_of"] for m in res["made"]] == [fine]
    assert len(factory.line.list()) == count + 1


def test_an_imported_video_cannot_be_redone(factory):
    old = _failed(factory, kind="animation", topic="x")
    factory.db.execute("DELETE FROM settings WHERE key = ?", (f"reel_brief:{old}",))
    with pytest.raises(ReelError, match="choices"):
        redo.redo(factory.line, [old], run=False)


def test_the_price_follows_each_reels_quality(factory, client):
    plain = _failed(factory, kind="animation", topic="a")
    filmed = _failed(factory, kind="animation", topic="b", quality="filmed")

    def price(*ids):
        body = client.post("/reels/redo/preview", json={"reel_ids": list(ids)}).json()
        return body["estimate_gbp"]["typical_gbp"]

    assert price(filmed) > 0.5 > price(plain) > 0
    assert price(plain, filmed) == pytest.approx(price(plain) + price(filmed), abs=0.011)


def test_nothing_is_redone_while_paused_or_over_the_months_money(factory, client, monkeypatch):
    filmed = _failed(factory, kind="animation", topic="b", quality="filmed")
    before = len(factory.line.list())
    monkeypatch.setattr(factory.spend, "reserved_gbp", lambda: 10_000.0)
    assert "money is left" in client.post(
        "/reels/redo", json={"reel_ids": [filmed]}
    ).json()["detail"]
    monkeypatch.setattr(type(factory.spend), "paused", True)
    assert client.post("/reels/redo", json={"reel_ids": [filmed]}).status_code == 409
    assert len(factory.line.list()) == before


def test_an_edited_design_is_used_but_an_archived_one_stays_as_it_was(factory):
    factory.templates.ensure_looks()
    row = next(t for t in factory.templates.text_templates(status="active") if t["spec"].get("cards"))
    old = _failed(factory, template=row["id"], kind="text", topic="x")
    factory.templates.update(row["id"], name="Edited")
    [first] = redo.redo(factory.line, [old], run=False)["made"]
    assert _brief(factory, first["id"])["card_template"]["name"] == "Edited"
    factory.templates.update(row["id"], status="archived", name="Later")
    factory.db.execute("UPDATE reels SET status = 'failed' WHERE id = ?", (first["id"],))
    [second] = redo.redo(factory.line, [old], run=False)["made"]
    assert _brief(factory, second["id"])["card_template"]["name"] == row["name"]


@pytest.mark.parametrize(("status", "moves"), [("failed", True), ("posted", False)])
def test_a_planned_post_follows_its_redo(factory, status, moves):
    old = _failed(factory, kind="animation", topic="x", planned_post="POST_1")
    factory.db.execute("UPDATE reels SET status = ? WHERE id = ?", (status, old))
    factory.db.execute(
        "INSERT INTO planned_posts(id, page_id, position, topic, kind, status, made_by, reel_id,"
        " created_at, updated_at) VALUES ('POST_1','P',1,'x','animation','made','you',?,'n','n')",
        (old,),
    )
    [made] = redo.redo(factory.line, [old], run=False)["made"]
    now = factory.db.one("SELECT reel_id FROM planned_posts")["reel_id"]
    assert now == (made["id"] if moves else old)


def _not_understood(factory, reel_id):
    """Its script and voices are paid for; only its pictures made no sense (REEL_0063)."""

    factory.db.execute(
        "UPDATE reels SET plan = ? WHERE id = ?", ('{"hook": "he snapped"}', reel_id)
    )
    factory.db.log_event(reel_id, "not_understood", {"why": "x"})
    takes = factory.config.files_dir / "voice-takes" / reel_id
    takes.mkdir(parents=True)
    (takes / "a.wav").write_bytes(b"said")


def test_a_reel_whose_pictures_failed_keeps_its_script_and_voices_once(factory, client):
    old = _failed(factory, page=_page(factory), kind="animation", topic="the snap")
    whole = client.post("/reels/redo/preview", json={"reel_ids": [old]}).json()
    assert whole["same_script"] == 0
    _not_understood(factory, old)
    kept = client.post("/reels/redo/preview", json={"reel_ids": [old]}).json()
    assert kept["same_script"] == 1
    # REEL_0064's price: two rounds of scenes and nothing else.
    assert kept["estimate_gbp"]["typical_gbp"] == redo.DRAW_AGAIN_GBP

    [made] = client.post("/reels/redo", json={"reel_ids": [old]}).json()["made"]
    new = made["id"]
    assert factory.line._script_to_draw_again(new) == {"hook": "he snapped"}
    takes = factory.config.files_dir / "voice-takes"
    assert (takes / new / "a.wav").read_bytes() == b"said"
    assert factory.db.get_setting(f"voices_of:{new}") == old

    # Drawn twice and still not understood: the script is the problem.
    factory.db.execute("UPDATE reels SET status = 'failed' WHERE id = ?", (new,))
    factory.db.execute("UPDATE reels SET plan = '{}' WHERE id = ?", (new,))
    factory.db.log_event(new, "not_understood", {"why": "x"})
    [third] = client.post("/reels/redo", json={"reel_ids": [new]}).json()["made"]
    assert factory.line._script_to_draw_again(third["id"]) is None


def test_a_reel_that_failed_for_another_reason_gets_a_new_script(factory, client):
    old = _failed(factory, page=_page(factory), kind="animation", topic="the snap")
    [made] = client.post("/reels/redo", json={"reel_ids": [old]}).json()["made"]
    assert factory.line._script_to_draw_again(made["id"]) is None


def test_a_reel_whose_drawings_could_not_be_planned_keeps_its_script(factory):
    """REEL_0080: the internet dropped after the script and voices were paid for."""

    reel = {"id": "REEL_X", "status": "needs_look", "plan": {"beats": []}, "recipe": {"design": {"designer": "built-in"}}}  # fmt: skip
    assert only_the_pictures_failed(factory.db, reel)
    assert not only_the_pictures_failed(factory.db, {**reel, "status": "ready"})
    assert not only_the_pictures_failed(factory.db, {**reel, "recipe": {"design": {"designer": "claude"}}})  # fmt: skip


def test_a_reel_whose_voice_failed_keeps_its_script_and_drawings(factory, client, monkeypatch):
    """REEL_0091: 6p of script and drawings, and a narrator who could not record."""

    old = _failed(factory, page=_page(factory), kind="animation", topic="to-do lists")
    factory.db.execute(
        "UPDATE reels SET plan = ?, status = 'needs_look', recipe = ? WHERE id = ?",
        ('{"hook": "taxes"}', '{"narration": {"on": true}}', old),
    )
    factory.db.log_event(old, "narration_failed", {"error": "no free slot"})
    # It got its voice at the second go: nothing is wrong with that one.
    assert not only_the_voice_failed(factory.db, factory.line.get(old))
    factory.db.execute(
        "UPDATE reels SET recipe = ? WHERE id = ?", ('{"narration": {"on": false}}', old)
    )
    board = {"scenes": [{"beat": 0, "words": [], "figures": []}]}
    folder = factory.config.files_dir / "reels" / old
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "storyboard.json").write_text(json.dumps(board))
    assert client.post("/reels/redo/preview", json={"reel_ids": [old]}).json()["same_script"] == 1

    [made] = client.post("/reels/redo", json={"reel_ids": [old]}).json()["made"]
    new = made["id"]
    assert factory.line._drawings_kept(new) is None  # nothing is kept until it is picked up
    assert factory.line._script_to_draw_again(new) == {"hook": "taxes"}
    assert factory.line._drawings_kept(new) == board

    # The narrator failing again is no reason to pay for a new script.
    factory.db.execute("UPDATE reels SET status = 'failed', plan = ? WHERE id = ?", ('{"hook": "taxes"}', new))
    factory.db.log_event(new, "voice_lost", {"error": "no free slot"})
    [third] = client.post("/reels/redo", json={"reel_ids": [new]}).json()["made"]
    assert factory.line._script_to_draw_again(third["id"]) == {"hook": "taxes"}
    assert factory.line._drawings_kept(third["id"]) == board
    # The same narrator all along, or the lines already recorded are bought again.
    assert factory.db.get_setting(f"voices_of:{third['id']}") == old


def test_kept_drawings_are_not_paid_for_again():
    class Writer:
        enabled = True

        def structured(self, **_):
            raise AssertionError("asked the AI again")

    scenes = [{"narration": "Taxes will never get done.", "seconds": 2.0, "words": []}]
    board = {"scenes": [{"beat": 0, "figures": []}]}
    made, who, _ = design.design_reel(
        writer=Writer(), script={"glows": True}, scenes=scenes, kind="animation",
        reel_id="REEL_X", recent_looks=[], page=None, board=board,
    )  # fmt: skip
    assert who == "kept" and made["board"] == board


def test_a_silent_reel_finished_later_is_not_called_a_copy_of_itself(factory, monkeypatch):
    """REEL_0094 was stopped for being too close to REEL_0091, the silent reel it was finishing."""

    say = [
        "Taxes will never get done on your list.",
        "It's a whole project wearing a task's name.",
        "So write the first move instead.",
    ]
    plan = {
        "hook": say[0], "concept": "A vague item never gets done.", "subject": "to-do item",
        "subject_visuals": ["a card"], "music_mood": "no music", "voice_style": "quick, dry",
        "captions": ["a", "b", "c"], "hashtags": ["#a", "#b", "#c"], "cover_text": "Taxes",
        "alt_text": "card", "source": "brief",
        "beats": [
            {"role": f"scene {i}", "say": s, "text": "", "seconds": 4.0,
             "shot": {"action": f"card {i}", "camera": "push_in", "setting": "plain"}}
            for i, s in enumerate(say)
        ],
    }  # fmt: skip
    [old] = factory.line.queue(
        template_id=None, page_id=None, run=False,
        brief={"kind": "animation", "telling": "neon", "topic": "to-do lists"},
    )  # fmt: skip
    factory.db.execute(
        "UPDATE reels SET status = 'needs_look', plan = ?, recipe = ? WHERE id = ?",
        (json.dumps(plan), '{"narration": {"on": false}}', old),
    )
    factory.db.log_event(old, "narration_failed", {"error": "x"})
    [made] = redo.redo(factory.line, [old], run=False)["made"]

    def lost(plan, page, reel_id, *_):
        factory.line._voice_failed[reel_id] = "still busy"
        return [None] * len(plan.beats)

    monkeypatch.setattr(factory.line, "_narrate", lost)
    row = factory.line.make(made["id"])
    # It got as far as its narrator, and nothing was written or paid for on the way.
    assert "could not record" in row["error"] and row["cost_gbp"] == 0


def test_a_finished_reel_made_again_is_not_held_against_its_redo(factory):
    page = _page(factory)
    first = _failed(factory, page=page, kind="animation", topic="the thirsty dog")
    other = _failed(factory, page=page, kind="animation", topic="patience")
    for reel_id, hook in ((first, "He was already out of the well"), (other, "Wait a day")):
        factory.line._set(reel_id, status="ready", error=None, plan={"hook": hook, "beats": []})
    second = redo.redo(factory.line, [first], run=False)["made"][0]["id"]
    third = redo.redo(factory.line, [other], run=False)["made"][0]["id"]
    row = factory.pages.get(page)
    ctx = factory.line._context(None, row, second)
    assert set(ctx.previous) == {other} and ctx.recent_hooks == ["Wait a day"]
    assert set(factory.line._context(None, row, third).previous) == {first}
