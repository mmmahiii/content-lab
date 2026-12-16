"""The story-led reel line: music, framing, captions, the test page and the template mix."""

from __future__ import annotations

import numpy as np
from PIL import Image

from content_lab_factory.reels.framing import Box, Framings, frame_cuts, heuristic_box
from content_lab_factory.render.captions import Caption, CaptionTrack
from content_lab_factory.render.edit import frame_box
from content_lab_factory.render.music import SAMPLE_RATE, beat_seconds, compose, style_for


def test_music_styles_and_length():
    assert style_for("soft romantic") == "soft"
    assert style_for("lofi chill") == "lofi"
    assert style_for("playful upbeat") == "playful"
    assert style_for("anything else") == "soft"
    assert abs(beat_seconds("soft") - 60 / 78) < 1e-9
    out = compose("lofi", 3.0, seed="x")
    assert out.shape == (3 * SAMPLE_RATE, 2)
    assert 0.5 < np.max(np.abs(out)) <= 1.0
    assert np.array_equal(out, compose("lofi", 3.0, seed="x"))  # same reel, same music


def test_frame_box_is_reel_shaped_and_inside_the_picture():
    cx, cy, w, h = frame_box((0.9, 0.9, 1.0, 1.0), (768, 1376))
    assert abs(w / h - 1080 / 1920) < 1e-6
    assert w >= 0.5 * 768 - 1e-6  # never so close that the picture goes soft
    assert cx + w / 2 <= 768 + 1e-6 and cy + h / 2 <= 1376 + 1e-6


class _Writer:
    enabled = True
    calls = 0

    def structured(self, **kwargs):
        self.calls += 1
        return Framings(boxes=[Box(x0=0.1, y0=0.2, x1=0.6, y1=0.5)])


def test_framing_asks_once_then_remembers(tmp_path):
    pic = tmp_path / "p.png"
    Image.new("RGB", (60, 100)).save(pic)
    writer = _Writer()
    wanted = [("wide", "the room"), ("close", "her face")]
    boxes, fresh, source = frame_cuts(wanted, picture=pic, cache={}, writer=writer, subject="R")
    assert source == "claude" and boxes[0] == (0, 0, 1, 1) and boxes[1] == (0.1, 0.2, 0.6, 0.5)
    again, more, source = frame_cuts(wanted, picture=pic, cache=fresh, writer=writer, subject="R")
    assert again == boxes and not more and source == "remembered" and writer.calls == 1
    # No key: rules of thumb, hands and cups framed low.
    plain, _, source = frame_cuts(
        [("close", "his hands on the mug")], picture=pic, cache={}, writer=None, subject=None
    )
    assert source == "rule of thumb" and plain[0] == heuristic_box("detail", "")


def test_captions_draw_every_look():
    caps = [
        Caption("three things he does", 0, 1, "serif", "words", kicker="01"),
        Caption("boxed line here", 1, 2, "boxed", "pop"),
        Caption("are you awake", 2, 3, "chat", "pop", who="her"),
        Caption("you're on my legs", 3, 4, "chat", "pop", who="him", history=[("her", "hi")]),
        Caption("a note title", 4, 5, "note", "type", history=[("", "earlier line")]),
    ]
    track = CaptionTrack(caps)
    blank = Image.new("RGBA", (1080, 1920), (0, 0, 0, 255))
    for t in (0.5, 1.5, 2.5, 3.1, 3.9, 4.6):
        frame = track.draw(blank.copy(), t)
        assert frame.getbbox() and frame.convert("L").getextrema()[1] > 0


def _set_up_page(factory, image_file):
    page = factory.pages.create("@lovedripworld")
    factory.pages._write_dna(page["id"], {"niche": "couples"}, "approved")
    ref = image_file("ref.png")
    for name, role in (("Ava", "girlfriend"), ("Leo", "boyfriend")):
        c = factory.pages.create_character(
            page["id"], name=name, profile={"role_in_template": role}
        )
        factory.pages.add_reference(c["id"], ref)
        factory.pages.update_character(c["id"], status="approved")
    return page


def test_the_test_page_is_a_faceless_cooking_page(factory):
    test = next(p for p in factory.pages.list() if p["test_page"])
    assert test["handle"] == "@faceless.kitchen" and test["niche"] == "cooking"
    assert test["dna_status"] == "approved" and test["template_id"] == "mix"
    assert factory.pages.ensure_test_page() is None  # only ever once
    # No cast needed: the day's reels can be queued straight away, all cooking templates.
    ids = factory.pilot.fill(test["id"], run=False)
    assert len(ids) == 3
    for reel_id in ids:
        spec = factory.templates.spec(factory.line.require(reel_id)["template_id"])
        assert spec.niche == "cooking" and spec.faceless


def test_existing_pages_become_couples_and_the_old_test_page_pauses(factory, image_file):
    real = _set_up_page(factory, image_file)
    old = factory.pages.create("@couples.lab")
    factory.db.set_setting("dev_world:" + old["id"], real["id"])
    factory.db.set_setting("test_page_setup", old["id"])
    factory.db.set_setting("kitchen_page_setup", None)
    kitchen = factory.pages.ensure_test_page()
    assert kitchen["handle"] == "@faceless.kitchen2"
    assert factory.pages.require(old["id"])["status"] == "paused"
    assert factory.pages.niche_of(real["id"]) == "couples"
    assert factory.line.mix_templates(kitchen["id"]) != factory.line.mix_templates(real["id"])


def test_faceless_pictures_ask_for_hands_and_food_only():
    from content_lab_factory.assets.maker import build_prompt

    prompt = build_prompt(
        kind="background", description="pasta in a pan", tags={"shot": ["faceless"]}
    )
    assert "never a face" in prompt


def test_mix_rotates_through_every_template(factory):
    ids = factory.line.queue(template_id="mix", count=4, run=False)
    used = [factory.line.require(i)["template_id"] for i in ids]
    assert len(set(used)) == 4
    nxt = factory.line.queue(template_id="mix", count=1, run=False)
    assert factory.line.require(nxt[0])["template_id"] not in used


def test_library_template_makes_a_multi_cut_reel(factory):
    from content_lab_factory.reels.library import LIBRARY

    spec = dict(LIBRARY)["Then vs now"].model_copy(deep=True)
    spec.min_seconds, spec.max_seconds = 4, 7
    t = factory.templates.create(name="Short then vs now", spec=spec)
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    reel = factory.line.make(reel_id)
    assert reel["status"] == "ready", reel["error"]
    beats = reel["recipe"]["beats"]
    cuts = [c for b in beats for c in b["cuts"]]
    assert len(cuts) == sum(b.cuts for b in spec.beats)
    # "then" re-cuts the hook's picture: nothing new is resolved for it.
    assert beats[1]["parts"] == [] and beats[1]["decisions"][0]["decision"] == "reuse"
    # No computer-made music: without a bank track the reel uses real sounds only.
    assert reel["recipe"]["sound"]["mode"] == "no music: real sounds only"
    assert "generated" not in reel["recipe"]["sound"]
    assert 4 - 0.5 <= reel["qa"]["media"]["duration"] <= 7 + 0.5


def test_long_chat_keeps_the_new_message_inside_the_safe_area():
    long = " ".join(["word"] * 18)
    history = [("her" if i % 2 else "him", long) for i in range(5)]
    track = CaptionTrack([Caption(long, 0, 1, "chat", "pop", who="him", history=history)])
    _cap, sprites, _extra = track.items[0]
    newest = sprites[-1]
    assert newest.y + newest.image.height <= 1920 - 520 + 30


def test_mirrored_picture_mirrors_its_framing():
    from content_lab_factory.render.edit import Cut, render_cut_frame

    img = Image.new("RGB", (1000, 1800), (0, 0, 0))
    img.paste((255, 255, 255), (0, 0, 500, 1800))  # left half white
    left = (0.0, 0.0, 0.5, 0.5)
    plain = render_cut_frame(img, Cut(img, 1, left, "locked"), 0)
    flipped = Image.eval(img, lambda v: v).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    mirrored = render_cut_frame(flipped, Cut(img, 1, left, "locked", transform={"mirror": True}), 0)
    assert plain.convert("L").getextrema()[1] == 255
    assert mirrored.convert("L").getpixel((540, 960)) == plain.convert("L").getpixel((540, 960))


def test_new_pages_get_a_niche_from_their_dna(factory):
    couples = factory.pages.create("@newcouple")
    factory.pages._write_dna(couples["id"], {"niche": "soft luxury couples"}, "approved")
    food = factory.pages.create("@cheapdinners")
    factory.pages._write_dna(food["id"], {"niche": "budget recipes"}, "approved")
    assert factory.line.page_niche(couples["id"]) == "couples"
    assert factory.line.page_niche(food["id"]) == "cooking"
    for tid in factory.line.mix_templates(couples["id"]):
        assert factory.templates.spec(tid).niche == "couples"


def test_the_built_in_drafter_writes_cooking_for_cooking_templates(factory):
    from content_lab_factory.reels.cooking import COOKING_LIBRARY
    from content_lab_factory.reels.planner import PlanContext, draft_plan

    spec = dict(COOKING_LIBRARY)["3-ingredient dinner"]
    plan = draft_plan(spec, PlanContext(seed="x"))
    dishes = {b.shot.dish for b in plan.beats}
    assert len(dishes) == 1 and "" not in dishes
    assert " he " not in f" {plan.hook.lower()}" and not any(b.shot.cast_roles for b in plan.beats)
