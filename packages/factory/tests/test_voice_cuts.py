"""The narrator's take keeps its words whole when the silence in it is shortened."""

from __future__ import annotations

import io
import wave

import numpy as np
import pytest

from content_lab_factory.providers import voice

RATE = voice.SAMPLE_RATE


def _words(*, gaps: float, noise: float = 6.0, channels: int = 1) -> bytes:
    """Three "words": a soft hiss, a voiced sound and a soft hiss again, with a faint room behind them."""

    rng = np.random.default_rng(3)
    t = np.arange(int(0.3 * RATE)) / RATE
    hiss = rng.normal(0, 160, int(0.07 * RATE)) * np.hanning(int(0.07 * RATE)) ** 0.3  # an "f", about -46 dB
    word = np.concatenate([hiss, 9000 * np.sin(2 * np.pi * 140 * t) * np.hanning(len(t)) ** 0.5, hiss])
    gap = np.zeros(int(gaps * RATE))
    x = np.concatenate([gap, word, gap, word, gap, word, gap])
    x = (x + rng.normal(0, noise, len(x))).astype("<i2")
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.repeat(x, channels).tobytes())
    return out.getvalue()


def _samples(wav: bytes) -> np.ndarray:
    with wave.open(io.BytesIO(wav)) as w:
        assert w.getnchannels() == 1
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float)


@pytest.mark.parametrize("channels", [1, 2])
def test_only_silence_is_taken_out(channels: int) -> None:
    raw = _words(gaps=0.9)
    out = _samples(voice.without_dead_air(_words(gaps=0.9, channels=channels), pauses=voice.QUICK_PAUSE))
    assert len(out) / RATE == pytest.approx(3 * 0.44 + 2 * voice.QUICK_PAUSE + 0.13, abs=0.06)
    # Every word is still there, sample for sample, its soft ends too.
    x, size = _samples(raw), int(0.44 * RATE)
    for n in range(3):
        start = int(0.9 * RATE) * (n + 1) + size * n
        word = x[start : start + size]
        tries = np.lib.stride_tricks.sliding_window_view(out, size)[:, ::97]
        assert np.abs(tries - word[::97]).max(axis=1).min() <= 1, f"word {n + 1} was cut"


def test_it_never_starts_ends_or_joins_with_a_click() -> None:
    out = _samples(voice.without_dead_air(_words(gaps=0.9), pauses=voice.QUICK_PAUSE))
    assert abs(out[0]) < 2 and abs(out[-1]) < 2
    assert np.abs(np.diff(out)).max() <= np.abs(np.diff(_samples(_words(gaps=0.9)))).max()


def test_short_pauses_and_a_take_without_silence_are_left_alone() -> None:
    assert voice.wav_seconds(voice.without_dead_air(_words(gaps=0.2), pauses=voice.QUICK_PAUSE)) == pytest.approx(3 * 0.44 + 0.4 + 0.13, abs=0.04)
    noisy = _words(gaps=0.5, noise=900)
    assert voice.wav_seconds(voice.without_dead_air(noisy, pauses=voice.QUICK_PAUSE)) == pytest.approx(voice.wav_seconds(noisy), abs=0.02)
    silent = voice._wav(np.zeros(RATE, "<i2").tobytes(), RATE)
    assert voice.without_dead_air(silent) == silent


def test_a_take_used_again_is_worked_on_from_its_recording(tmp_path) -> None:
    from content_lab_factory.reels import line

    line._keep_take(tmp_path / "REEL_1", "k", b"worked", {"seconds": 1.0, "model": "m"}, raw=b"as recorded")
    assert (tmp_path / "REEL_1" / "k.raw").read_bytes() == b"as recorded"
    assert line._kept_take(tmp_path / "REEL_1", "k") == {"seconds": 1.0, "model": "m"}
