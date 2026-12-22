"""Background sound follows the script, the drawn place and hour, and the reel's look."""

import numpy as np

from content_lab_factory.reels import ambience, sound, styles
from content_lab_factory.render import foley

NOIR = styles.clean({"name": "n", "light": "noir", "fill": "hatch"})
COMIC = styles.clean({"name": "c", "fill": "halftone", "line": "bold"})


def _scene(world, time=None, atmosphere=(), **extra):
    bg = {"kind": "world", "world": world, **({"time": time} if time else {})}
    return {
        "seconds": 2.0,
        "background": bg,
        "atmosphere": [{"kind": k} for k in atmosphere],
        "layers": [],
        **extra,
    }


def _word(scene, **kw):
    air = ambience.scene_air(scene, **kw)
    return air and air.word


def test_the_hour_changes_what_a_place_sounds_like():
    assert _word(_scene("park", "day")) == "birds"
    assert _word(_scene("park", "night")) == "night"
    assert _word(_scene("office", "dawn")) == "birds"
    assert _word(_scene("office", "night")) == "clock"
    assert _word(_scene("kitchen")) is None  # no reason to hear anything


def test_the_script_wins_and_is_read_carefully():
    office = _scene("office", "day")
    assert _word(office, story="Rain runs down the window. Office") == "rain"
    assert _word(office, story="No rain today. Office") == "city"
    assert _word(office, story="She waves hello, brainstorming. Office") == "city"
    assert _word(_scene("cafe"), story="He sits alone. Cafe") is None
    # Embers floating over an office are decoration, not a fireplace.
    assert _word(_scene("office", "day", ["embers"])) == "city"


def test_the_look_decides_how_it_is_heard():
    street = _scene("street", "day")
    plain, noir, comic = (ambience.scene_air(street, style=s) for s in (None, NOIR, COMIC))
    assert plain.top_hz == 0 and noir.top_hz == 1800
    assert noir.gain_db < plain.gain_db and comic.gain_db < noir.gain_db
    assert _word(_scene("office", "night"), style=NOIR) == "city"
    assert ambience.scene_air(street, style={"sound": "sparse"}) is None


def test_every_look_has_a_sound_and_keeps_its_own():
    assert NOIR["sound"] == "hushed" and COMIC["sound"] == "punchy"
    home = styles.clean({"name": "h", "light": "golden", "sound": "sparse"})
    assert styles.settle({"name": "v"}, home_look=home)["sound"] == "sparse"
    # Drawn as something else, so heard as something else.
    assert styles.settle({"name": "v", "light": "noir"}, home_look=home)["sound"] == "hushed"
    assert styles.settle({"sound": "punchy"}, chosen=home)["sound"] == "sparse"


def test_one_place_is_one_unbroken_background():
    doc = {
        "direction": {"style": COMIC},
        "scenes": [
            _scene("street", "day"),
            _scene("street", "day", transition="whip"),
            _scene("park", "day", transition="whip"),
        ],
    }
    d = sound.Design(mode="asmr", layers=[sound.Layer("crowd", 0.0, 0.0, end=2.0)])
    scored = sound.score_design(d, doc, 6.0, ["", "", ""])
    beds = [la for la in scored.layers if la.air]
    assert [b.word for b in beds] == ["city", "birds"]
    assert beds[0].end > 4.0
    words = [la.word for la in scored.layers]
    assert "crowd" not in words  # guessed before the street was drawn
    assert words.count("page turn") == 2  # a printed look turns its pages


def test_muffling_takes_off_the_top_and_the_clock_ticks_evenly():
    noise = np.random.default_rng(1).standard_normal(48_000)
    spectrum = np.abs(np.fft.rfft(foley.low_pass(noise, 900)))
    assert spectrum[6000:].mean() < 0.05 * spectrum[:600].mean()
    x = np.abs(foley.make("clock", "t")[:, 0])
    assert len(x) == 480_000
    ticks = [int(np.argmax(x[i * 48_000 : (i + 1) * 48_000])) for i in range(10)]
    assert max(ticks) - min(ticks) < 0.02 * 48_000


def test_drawn_scenes_go_by_the_script_not_a_blank_picture():
    beats = [{"asset_id": None, "image": None, "drawn": True, "planned": ["rain"], "text": ""}]

    class Writer:
        enabled = True

    got = sound.hear(beats, writer=Writer(), bank=None, reel_id="r", work=None)
    assert got == [(["rain"], "planned")]


def test_each_scene_keeps_its_own_background_level():
    doc = {"scenes": [_scene("street", "day"), _scene("road", "night")]}
    beds = [la for la in sound.score_design(sound.Design(mode="asmr"), doc, 4.0).layers if la.air]
    assert [b.gain_db for b in beds] == [-9.0, -16.0]


def test_pictures_in_a_row_all_keep_their_rain():
    rainy = {
        "seconds": 2.0,
        "background": {"kind": "media"},
        "atmosphere": [{"kind": "rain"}],
        "layers": [],
    }
    d = sound.score_design(sound.Design(mode="asmr"), {"scenes": [rainy, rainy]}, 4.0)
    beds = [la for la in d.layers if la.air]
    assert len(beds) == 1 and beds[0].end == 4.0
