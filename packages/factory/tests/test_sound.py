"""The sound director: hearing scenes, the sound shelf, music-or-not, and the mix."""

from __future__ import annotations

import subprocess
import time
import wave

import numpy as np
from PIL import Image

from content_lab_factory.reels import sound as director
from content_lab_factory.reels.cooking import COOKING_LIBRARY
from content_lab_factory.reels.library import LIBRARY
from content_lab_factory.render import foley
from content_lab_factory.render.captions import Caption
from content_lab_factory.render.edit import Cut
from content_lab_factory.sounds import VARIANTS, clean_words, hear_text, pack_sounds

COOK = dict(COOKING_LIBRARY)
IMG = Image.new("RGB", (8, 8))


def test_scene_text_is_heard_as_sound_words():
    assert hear_text("onions frying in a pan") == ["sizzle"]
    assert hear_text("a pot of pasta at a rolling boil") == ["boil"]  # not "oil" -> sizzle
    assert "chop" in hear_text("hands dicing garlic on a board")
    assert hear_text("the finished plate on the table") == ["clink"]
    assert hear_text("a quiet kitchen window") == []
    assert hear_text("two batteries, a search on a server") == []  # not batter, sear, serve
    assert hear_text("she chopped, seared and served it") == ["sizzle", "chop", "clink"]
    assert clean_words(["Sizzle", "sizzling oil", "violin", "chop"]) == ["sizzle", "chop"]


def test_every_generated_sound_is_clean():
    for name, recipe in foley.RECIPES.items():
        x = foley.make(name, "t")
        assert x.ndim == 2 and x.shape[1] == 2, name
        assert np.isfinite(x).all() and np.max(np.abs(x)) <= 0.9, name
        assert len(x) > (foley.SR * 5 if recipe.kind == "bed" else foley.SR * 0.1), name
    assert not np.array_equal(foley.make("chop", "a"), foley.make("chop", "b"))


def test_starter_effects_are_in_the_bank_once(factory):
    sounds = factory.bank.list(kind="sound", limit=500)
    assert len(sounds) == len(pack_sounds()) == 76
    assert all(s["rights"]["licence"] == "CC0-1.0" for s in sounds)
    from content_lab_factory.sounds import PACK_SETTING, ensure_pack

    assert ensure_pack(factory.bank, factory.db) == 0
    # A bank filled by an older version of the app gets the new effects and no second copies.
    new = next(s for s in sounds if s["provenance"]["id"] == "impact-heavy-firm")
    factory.db.execute(
        "UPDATE assets SET provenance = ? WHERE id = ?", ('{"source": "sfx-kit"}', new["id"])
    )
    factory.db.set_setting(PACK_SETTING, 42)
    assert ensure_pack(factory.bank, factory.db) == 1
    assert len(factory.bank.list(kind="sound", limit=500)) == 77


def test_what_happens_in_the_picture_is_heard_when_it_happens(factory, tmp_path):
    doc = {
        "scenes": [
            {"seconds": 2.0, "background": {"kind": "world", "world": "kitchen"}, "layers": []},
            {"seconds": 2.0, "background": {"kind": "world", "world": "kitchen"}, "layers": []},
        ]
    }
    cues = [
        [
            {"at": 0.4, "what": "step", "loud": 0.3},
            {"at": 0.9, "what": "step", "loud": 0.3},
            {"at": 1.2, "what": "smash", "loud": 1.0},
            {"at": 1.22, "what": "set down", "loud": 0.4},  # lost under the smash
            {"at": 1.5, "what": "a word nobody knows", "loud": 1.0},
        ],
        [{"at": 0.5, "what": "door", "loud": 0.7}],
    ]
    scored = director.score_design(director.Design(mode="asmr"), doc, 4.0, ["", ""], cues)
    acts = [(la.word, round(la.start, 2)) for la in scored.layers if la.act]
    assert acts == [("step", 0.4), ("step", 0.9), ("smash", 1.2), ("door", 2.5)]
    assert any("heard as it happens" in w for w in scored.why)

    out, _ = director.mix(
        scored,
        total=4.0,
        shelf=factory.line.shelf,
        music=None,
        out=tmp_path / "s.wav",
        page_id=None,
        reel_id="r",
    )
    with wave.open(str(out)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, w.getnchannels())
        rate = w.getframerate()
    x = np.abs(x.astype(float)).max(axis=1)
    smash = x[int(1.2 * rate) : int(1.35 * rate)].max()
    assert smash > 2.5 * x[int(1.0 * rate) : int(1.18 * rate)].max()  # it stands out


def test_recordings_are_measured_where_they_are_strongest():
    quiet, loud = foley.make("clap", "a") * 0.1, foley.make("clap", "a")
    assert abs((director._strength(loud) - director._strength(quiet)) - 20) < 0.1


def test_shelf_makes_a_few_takes_then_reuses(factory):
    shelf = factory.line.shelf
    made = []
    for i in range(VARIANTS + 2):
        path, rec = shelf.get("sizzle", page_id=None, reel_id=f"r{i}")
        assert path is not None and path.exists()
        made.append(rec["decision"])
        if rec.get("asset_id"):
            factory.bank.record_usage(
                asset_id=rec["asset_id"], reel_id=f"r{i}", page_id=None, role="s", decision="reuse"
            )
    assert made[:VARIANTS] == ["create"] * VARIANTS
    assert made[VARIANTS:] == ["reuse", "reuse"]
    # Shipped effects are found by their words.
    path, rec = shelf.get("message in", page_id=None, reel_id="x")
    assert path is not None and rec["decision"] == "reuse"
    # A word nobody can make or find.
    assert shelf.get("violin", page_id=None, reel_id="x")[0] is None


def _design(template, heard, *, captions=(), mood="", reel_id="r1", music=True):
    spans = [(i * 2.0, i * 2.0 + 2.0) for i in range(len(heard))]
    cuts = [Cut(IMG, 2.0, transition="whip" if i else "cut") for i in range(len(heard))]
    return director.design(
        template=template,
        plan_mood=mood,
        heard=heard,
        beat_spans=spans,
        beat_roles=[f"beat {i}" for i in range(len(heard))[:-1]] + ["payoff"],
        cuts=cuts,
        cut_starts=[s for s, _e in spans],
        captions=list(captions),
        style="playful",
        beat=0.6,
        reel_id=reel_id,
        music_available=music,
    )


def test_cooking_reels_choose_music_or_real_sound():
    tpl = COOK["3-ingredient dinner"]
    assert tpl.sound.mode == "auto"
    heard = [["sizzle"], ["chop"], ["sizzle", "stir"], ["clink"]]
    modes = {_design(tpl, heard, reel_id=f"r{i}").mode for i in range(30)}
    assert modes == {"asmr", "music_and_sounds"}  # both happen, chosen per reel
    asmr = _design(tpl, heard, mood="no music")
    assert asmr.mode == "asmr" and asmr.room_db is not None
    chops = [lay for lay in asmr.layers if lay.word == "chop"]
    assert len(chops) >= 3  # a rhythm, not one hit
    # Nothing heard: music carries it.
    assert _design(tpl, [[], [], [], []]).mode == "music"


def test_quiet_shot_keeps_the_pan_going_softly():
    tpl = COOK["3-ingredient dinner"]
    d = _design(tpl, [["sizzle"], [], ["sizzle"]], mood="no music")
    beds = [lay for lay in d.layers if lay.word == "sizzle"]
    assert len(beds) == 3
    assert beds[1].gain_db < beds[0].gain_db - 6


def test_text_reels_get_phone_sounds():
    chat = COOK["Mum's recipe by text"]
    caps = [
        Caption("hi", 0, 2, look="chat", motion="pop", who="me"),
        Caption("yes", 2, 4, look="chat", motion="pop", who="mum"),
    ]
    d = _design(chat, [["simmer"], ["simmer"]], captions=caps)
    assert d.mode == "music_and_sounds"
    words = [lay.word for lay in d.layers]
    assert "message out" in words and "message in" in words
    notes = COOK["Notes app recipe"]
    caps = [Caption("tuesday traybake", 0, 2, look="note", motion="type")]
    d = _design(notes, [[], []], captions=caps)
    assert any(lay.word == "typing" for lay in d.layers)


def test_couples_templates_keep_their_music():
    tpl = dict(LIBRARY)["Then vs now"]
    d = _design(tpl, [["rain"], []])
    assert d.mode == "music_and_sounds"
    assert director.choose_style(tpl, "", "r1") in (
        "playful",
        "lofi",
        "soft",
        "cinematic",
        "dreamy",
    )
    # Dreamy is never used under food.
    assert all(
        director.choose_style(COOK["Notes app recipe"], "", f"r{i}") != "dreamy" for i in range(20)
    )


def test_mix_is_the_reels_length_and_loudness(factory, tmp_path):
    tpl = COOK["3-ingredient dinner"]
    d = _design(tpl, [["sizzle"], ["chop"], ["clink"]], mood="no music")
    out, used = director.mix(
        d,
        total=6.0,
        shelf=factory.line.shelf,
        music=None,
        out=tmp_path / "s.wav",
        page_id=None,
        reel_id="r1",
    )
    assert out is not None
    with wave.open(str(out)) as w:
        assert abs(w.getnframes() / w.getframerate() - 6.0) < 0.05
    words = {u["word"] for u in used}
    assert {"sizzle", "chop", "clink"} <= words and "room" not in words
    record = director.describe(d, used, ["planned"] * 3)
    assert record["mode"] == "no music: real sounds only" and record["why"]


def test_cooking_templates_already_saved_switch_to_auto(factory):
    row = next(t for t in factory.templates.list() if t["name"] == "3-ingredient dinner")
    spec = dict(row["spec"])
    spec["sound"] = {**spec["sound"], "mode": "music"}
    from content_lab_factory.db import dumps

    factory.db.execute("UPDATE templates SET spec = ? WHERE id = ?", (dumps(spec), row["id"]))
    factory.db.execute("DELETE FROM settings WHERE key = ?", (f"builtin_spec:{row['id']}",))
    factory.templates.ensure_starters()
    row = next(t for t in factory.templates.list() if t["name"] == "3-ingredient dinner")
    assert row["spec"]["sound"]["mode"] == "auto"


def test_page_kind_comes_from_the_dna_niche_only(factory):
    pages = factory.pages
    couple = pages.create("@couple.test", "instagram", daily_target=3)
    pages._write_dna(
        couple["id"],
        {"niche": "couples and relationships", "past_winners": ["our favourite dinner date"]},
        "approved",
    )
    assert pages.niche_of(couple["id"]) == "couples"
    assert factory.line.page_niche(couple["id"]) == "couples"
    cook = pages.create("@cook.test", "instagram", daily_target=3)
    pages._write_dna(cook["id"], {"niche": "easy weeknight recipes", "niche_tags": []}, "approved")
    # The page store and the reel line agree, so a cooking page needs no cast.
    assert pages.niche_of(cook["id"]) == factory.line.page_niche(cook["id"]) == "cooking"


def test_no_bank_music_means_no_music_at_all():
    for tpl in (
        COOK["3-ingredient dinner"],
        COOK["Mum's recipe by text"],
        dict(LIBRARY)["Then vs now"],
    ):
        for i in range(10):
            d = _design(tpl, [["sizzle"], []], reel_id=f"r{i}", music=False)
            assert d.mode == "asmr" and not d.drops and d.music_in == 0


def test_outdoor_and_comic_scenes_are_heard():
    from content_lab_factory.sounds import hear_text

    assert "city" in hear_text("gotham skyline, a figure above the traffic")
    assert "waves" in hear_text("a lone figure on the beach at sunset")
    assert "page turn" in hear_text("a comic panel of the hero")
    assert "wind" in hear_text("standing on a cliff above the clouds")


def test_comic_pages_turn_a_page_per_panel():
    tpl = COOK["3-ingredient dinner"].model_copy(update={"niche": "comics"})
    d = _design(tpl, [[], [], []], music=False)
    turns = [lay for lay in d.layers if lay.word == "page turn"]
    assert len(turns) == 2  # one per new panel, none on the first
    assert not [lay for lay in d.layers if lay.word == "whoosh"]  # the turn replaces it


def test_quiet_drawn_scenes_get_a_soft_air():
    tpl = COOK["3-ingredient dinner"].model_copy(
        update={"niche": "visionary", "visual_style": "dreamy night sky illustration"}
    )
    d = _design(tpl, [[], [], []], music=False)
    beds = [lay for lay in d.layers if lay.end is not None]
    assert [b.word for b in beds] == ["night"]
    # Cooking reels never get it.
    d2 = _design(COOK["3-ingredient dinner"], [[], [], []], music=False)
    assert not [lay for lay in d2.layers if lay.word in ("night", "wind", "birds")]


def test_every_food_shot_names_its_dish():
    from content_lab_factory.reels.planner import PlanContext, draft_plan, police

    tpl = COOK["3-ingredient dinner"]
    plan = draft_plan(tpl, PlanContext(seed="dish"))
    main = plan.beats[1].shot.dish or "pea soup"
    for i, b in enumerate(plan.beats):
        b.shot.dish = main if i == 1 else ""
    fixed, _ = police(plan, tpl, PlanContext(seed="dish"))
    assert {b.shot.dish for b in fixed.beats} == {main}


def test_hits_on_stills_land_on_the_cut_in():
    tpl = COOK["3-ingredient dinner"]
    spans = [(0.0, 3.0)]
    cuts = [Cut(IMG, 1.5), Cut(IMG, 1.5, transition="punch")]
    d = director.design(
        template=tpl,
        plan_mood="no music",
        heard=[["clink"]],
        beat_spans=spans,
        beat_roles=["payoff"],
        cuts=cuts,
        cut_starts=[0.0, 1.5],
        captions=[],
        style="",
        beat=0.6,
        reel_id="cut",
        music_available=False,
    )
    clinks = [lay for lay in d.layers if lay.word == "clink"]
    assert clinks and abs(clinks[0].start - 1.5) < 1e-6


def test_designed_reels_are_scored_to_their_own_scenes():
    d = director.Design(
        mode="asmr",
        layers=[
            director.Layer("sizzle", 0.0, 0.0, end=2.0),
            director.Layer("message in", 0.5, -9.0),  # the classic edit's ping: not on screen
            director.Layer("wind", 0.0, -7.0, end=4.0),  # reel-long air picked before worlds
        ],
        why=["Heard on screen: hook: sizzle."],
    )
    doc = {
        "scenes": [
            {
                "seconds": 2.0,
                "background": {"kind": "media", "media": 0},
                "layers": [
                    {
                        "kind": "text",
                        "text": "hot pan",
                        "effect": "slam",
                        "delay": 0.2,
                        "duration": 0.5,
                    }
                ],
                "transition": "cut",
            },
            {
                "seconds": 2.0,
                "background": {"kind": "world", "world": "cafe"},
                "layers": [
                    {
                        "kind": "chat",
                        "delay": 0.0,
                        "duration": 0.5,
                        "messages": [{"from": "them", "text": "hi"}, {"from": "me", "text": "yo"}],
                    },
                ],
                "transition": "whip",
            },
        ]
    }
    scored = director.score_design(d, doc, 4.0)
    words = [(lay.word, round(lay.start, 2)) for lay in scored.layers]
    assert ("message in", 0.5) not in words and not any(w == "wind" for w, _ in words)
    assert ("impact-medium-firm", 0.6) in words  # the slam lands
    assert ("whoosh-fast-medium", 1.88) in words  # the whip into scene 2
    assert any(w == "crowd" for w, _ in words)  # the cafe murmurs
    assert ("message in", 2.03) in words and any(w == "message out" for w, _ in words)
    assert any("Scored to the design" in w for w in scored.why)


def test_word_wall_sounds_follow_the_rows_the_renderer_shows():
    from content_lab_factory.reels.sound import _scene_events

    scene = {
        "seconds": 4.0,
        "layers": [{"kind": "wordwall", "text": "ONE TWO THREE FOUR", "style": "flash"}],
    }
    hits = [round(e.start, 2) for e in _scene_events(scene, 0.0, "asmr")]
    assert hits == [0.0, 1.85]  # two rows ("ONE TWO", "THREE FOUR"), flashed across the scene


def test_smoothing_matches_a_plain_moving_average_and_is_quick():
    x = (np.random.default_rng(1).random(5000) > 0.5).astype(float)
    for win in (1, 2, 7, 480, 1201):
        plain = np.convolve(x, np.ones(win) / win, mode="same")
        assert np.allclose(director._smooth(x, win), plain, atol=1e-9), win
    long = np.ones(60 * director.SR)
    began = time.perf_counter()
    director._smooth(long, int(0.25 * director.SR))
    assert time.perf_counter() - began < 5  # the old way took minutes on a laptop


def _narrator(seconds: float) -> np.ndarray:
    t = np.arange(int(seconds * director.SR)) / director.SR
    wave_ = 0.2 * np.sin(2 * np.pi * 220 * t) * (np.sin(2 * np.pi * 0.7 * t) > -0.3)
    return np.stack([wave_, wave_], axis=1)


def test_a_narrated_reel_comes_out_at_full_loudness(tmp_path):
    # Reels 31 to 40 came out about 17 dB too quiet and nothing noticed.
    voice = _narrator(6.0)
    bed = np.random.default_rng(2).normal(0, 0.02, voice.shape)
    out = director._master_voiced(voice, bed, bed * 0.1, tmp_path / "v.wav", "ffmpeg")
    with wave.open(str(out)) as w:
        raw = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    mixed = raw.reshape(-1, 2) / 32767
    level = director._loudness(mixed, tmp_path / "check.wav", "ffmpeg")
    assert level is not None and abs(level - director.TARGET_LUFS) < 2


def test_a_failed_loudness_reading_is_not_believed(tmp_path, monkeypatch):
    # An ffmpeg that rejects the filter still prints a summary of zeros.
    failed = subprocess.CompletedProcess([], 1, "", "Summary:\n    I:           0.0 LUFS\n")
    monkeypatch.setattr(director.subprocess, "run", lambda *a, **k: failed)
    assert director._loudness(_narrator(0.5), tmp_path / "x.wav", "ffmpeg") is None


def test_no_reel_has_wind_in_the_background(factory, tmp_path):
    """Room air, places humming away and airy swishes were all heard as wind."""

    airy = ["room", "wind", "city", "crowd", "birds", "waves", "whoosh-fast-soft", "swish-soft"]
    design = director.Design(
        mode="asmr",
        layers=[director.Layer(w, 0.0, -6.0, end=4.0) for w in airy]
        + [director.Layer("sizzle", 0.0, -6.0, end=4.0), director.Layer("door", 1.0, -6.0, act=True)],
        room_db=-6.0,
    )
    left = director.nothing_blowing(design)
    assert [la.word for la in left.layers] == ["sizzle", "door"] and left.room_db is None
    # Under a narrator nothing runs on, not even a pan.
    assert [la.word for la in director.nothing_blowing(design, voiced=True).layers] == ["door"]
    said = director.describe(design, [], [])
    assert not any("air" in w for w in said["why"]) and said["layers"] == 2

    out, used = director.mix(
        design, total=4.0, shelf=factory.line.shelf, music=None, out=tmp_path / "s.wav",
        page_id=None, reel_id="r1",
    )  # fmt: skip
    assert out and {u["word"] for u in used} == {"sizzle", "door"}


def test_a_fire_is_heard_until_it_is_put_out():
    cues = [
        {"at": 0.5, "what": "fire", "loud": 0.45, "until": 2.0},
        {"at": 0.9, "what": "fire", "loud": 0.45, "until": 2.6},  # the second candle
        {"at": 0.5, "what": "catch fire", "loud": 0.6},
        {"at": 2.0, "what": "spray", "loud": 0.5},
    ]
    layers = director._act_events(cues, 10.0, 4.0)
    beds = [(la.word, la.start, la.end) for la in layers if la.end is not None]
    assert beds == [("fire", 10.5, 12.6)]
    assert "spray" in [la.word for la in layers if la.end is None]


def test_every_sound_of_the_stage_can_be_made(factory):
    for word, _trim in director.ACT_SOUND.values():
        path, rec = factory.line.shelf.get(word, page_id=None, reel_id="r")
        assert path is not None, (word, rec)
