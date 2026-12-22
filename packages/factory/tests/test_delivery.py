"""The narrator's tone follows the reel's look, and each line gets its own inflection."""

from content_lab_factory.providers import voice
from content_lab_factory.reels import delivery

LINES = ["You see the launch.", "", "But who sees tuesday?", "Then it broke, but he stayed.", "Go."]


def test_one_tone_with_an_inflection_per_line():
    noir = delivery.direct("deadpan", LINES, {"sound": "hushed"})
    comic = delivery.direct("deadpan", LINES, {"sound": "punchy"})
    assert all("low, close" in d and d.startswith("deadpan") for d in noir)
    assert all("bold" in d for d in comic)
    assert "curious" in noir[2] and "'but'" in noir[3] and "land it" in noir[4]
    assert len({noir[0], noir[2], noir[3], noir[4]}) == 4
    assert "energetic" not in noir[0] and "energetic" in comic[0]


def test_the_pace_is_never_cut_off():
    # The voice service gets 200 characters; a long style used to push the pace out.
    for sound in delivery.LOOK_VOICE:
        for d in delivery.direct("a very particular storyteller " * 12, LINES, {"sound": sound}):
            assert len(d) <= 200 and d.endswith((voice.PACE, voice.CALM_PACE))


def test_no_look_still_sounds_like_a_person():
    assert delivery.direct("", ["Hello there."], None)[0].startswith(delivery.DEFAULT)
