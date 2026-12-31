"""Captions follow the pauses heard in the narrator's take."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np
import pytest

from content_lab_factory.providers import voice
from content_lab_factory.reels import captions, hearing


def _take(path, parts: list[tuple[float, float]], rate: int = 24000):
    """A stand-in take: (seconds, loudness) stretches of a buzz."""

    pcm = np.concatenate(
        [np.sin(np.arange(int(s * rate)) * 0.05) * 9000 * loud for s, loud in parts]
    )
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.astype("<i2").tobytes())
    return path


def test_pauses_are_heard_but_a_short_stop_inside_a_word_is_not(tmp_path) -> None:
    path = _take(tmp_path / "take.wav", [(1.0, 1), (0.06, 0), (0.5, 1), (0.8, 0.01), (1.0, 1)])
    found = voice.pauses(path)
    assert len(found) == 1
    assert found[0] == pytest.approx((1.56, 2.36), abs=0.03)
    assert voice.pauses(_take(tmp_path / "tiny.wav", [(0.05, 1)])) == []


def test_the_second_sentence_waits_for_the_voice() -> None:
    line = "nobody films this part. he just comes in sometimes."
    guessed = dict(captions.word_times(line, 0.15, 2.95))
    heard = dict(captions.word_times(line, 0.15, 2.95, [(1.1, 1.92)]))
    assert heard["he"] == pytest.approx(0.15 + 1.92)
    assert guessed["he"] < heard["he"] - 0.5
    assert heard["part."] < 0.15 + 1.1
    assert max(heard.values()) < 0.15 + 2.95


def test_a_held_word_is_not_taken_for_the_full_stop() -> None:
    line = "one note stays up. that's the work."
    times = dict(captions.word_times(line, 0, 2.38, [(0.45, 0.73), (1.23, 1.8)]))
    assert times["that's"] == pytest.approx(1.8)


def test_every_word_keeps_its_order_whatever_is_heard() -> None:
    line = "well, no. yes! maybe - or not: who knows?"
    for pauses in ([], [(0.0, 0.3)], [(0.2, 0.5), (0.9, 1.2), (1.5, 1.7), (2.7, 3.0)]):
        times = [at for _, at in captions.word_times(line, 0, 3.0, pauses)]
        assert len(times) == len(line.split())
        assert times == sorted(times) and times[0] >= 0 and times[-1] < 3.0


def test_nothing_heard_keeps_the_old_estimate() -> None:
    words = captions.word_times("no crowd. just a rip.", 0, 2.0)
    # Each full stop rests 1.2 syllables, and the word before it is held a little.
    per = 2.0 / (1 + 1.3 + 1.2 + 2 + 1.3 + 1.2)
    assert words[2] == ("just", pytest.approx(per * 3.5, abs=0.002))


def test_word_lengths_follow_how_they_are_said() -> None:
    assert [captions._length(w) for w in ("makes", "looked", "wanted", "boxes", "little")] == [
        1, 1, 2, 2, 2,
    ]  # fmt: skip
    assert captions._length("47") > captions._length("four")


#: Three seconds of a real narrator, with most of a second of nothing after "deeds" (REEL_0108).
TAKE = Path(__file__).parent / "data" / "steady-small-deeds.wav"
SAID = "steady small deeds: the Prophet, peace be"


def test_each_word_comes_up_when_it_is_heard() -> None:
    heard = dict(captions.spoken_words(SAID, 3.3, voice.pauses(TAKE), wav=TAKE))
    # The voice stops at 1.5 s and is back at 2.35 s; captions count from 0.15 s into the scene.
    assert heard["the"] == pytest.approx(0.15 + 2.33, abs=0.08)
    assert heard["Prophet,"] == pytest.approx(0.15 + 2.4, abs=0.1)
    assert heard["small"] == pytest.approx(0.15 + 0.6, abs=0.1)
    layer = captions.layer_for(SAID, 3.3, [], [], wav=TAKE)
    on = {w["text"]: w["at"] for c in layer["chunks"] for w in c["words"]}
    assert on["Prophet"] == heard["Prophet,"]


def test_a_turn_is_listened_to_where_it_is_in_the_take() -> None:
    turns = [{"text": "steady small deeds:", "start": 0.0, "seconds": 1.9}, {"text": "the Prophet, peace be", "start": 1.9, "seconds": 1.4}]
    whole = captions.spoken_words(SAID, 3.3, wav=TAKE)
    apart = captions.spoken_words("", 3.3, (), turns, TAKE)
    assert [w for w, _ in apart] == [w for w, _ in whole]
    assert all(abs(a - b) < 0.12 for (_, a), (_, b) in zip(apart, whole, strict=True))


def test_a_take_that_cannot_be_listened_to_shares_the_words_by_length(tmp_path) -> None:
    line = "one note stays up."
    assert captions.word_times(line, 0, 2.0, (), tmp_path / "gone.wav") == captions.word_times(line, 0, 2.0)


@pytest.mark.parametrize(
    ("written", "said"),
    [("£20", "twenty pounds"), ("£3.50", "three pounds fifty"), ("2.5%", "two point five percent"), ("1990", "nineteen ninety"),
     ("3:30pm", "three thirty p m"), ("—", ""), ("it’s", "it's"), ("$1,200", "one thousand two hundred dollars"), ("twenty-one", "twenty one"), ("1st", "one")],
)  # fmt: skip
def test_figures_are_listened_for_as_they_are_said(written: str, said: str) -> None:
    assert " ".join(hearing.spoken(written)) == said


def test_a_name_no_dictionary_has_is_listened_for_by_its_letters_and_other_words_are_refused() -> None:
    times = hearing.when_said("steady smawl deeds: the Prophet, peace be", TAKE)
    assert times is not None and times[1] == pytest.approx(0.6, abs=0.1)
    assert hearing.when_said("bring the potatoes over here before they burn in the pan again", TAKE) is None
