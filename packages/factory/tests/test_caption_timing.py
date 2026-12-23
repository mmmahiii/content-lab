"""Captions follow the pauses heard in the narrator's take."""

from __future__ import annotations

import wave

import numpy as np
import pytest

from content_lab_factory.providers import voice
from content_lab_factory.reels import captions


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
