"""Another reading of the same words goes where the first one said them, without a word being cut."""

from __future__ import annotations

import io
import wave
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest
from test_voice_cuts import RATE, _words

from content_lab_factory.reels import revoice


def _take(tmp_path: Path) -> Path:
    path = tmp_path / "take.wav"
    path.write_bytes(_words(gaps=0.3))
    return path


NOW = [0.3, 1.04, 1.78]  # three words of 0.44 s


def _loud(out: list[tuple[float, Path]]) -> tuple[np.ndarray, list[float]]:
    x = np.zeros(4 * RATE)
    for at, path in out:
        with wave.open(io.BytesIO(path.read_bytes())) as w:
            y = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float)
        a = round(at * RATE)
        x[a : a + len(y)] += y
    on = np.array([np.sqrt(np.mean(q**2)) for q in np.array_split(x, 400)]) > 1000
    edges = np.flatnonzero(np.diff(np.concatenate(([0], on.astype(int), [0]))))
    return x, [e / 100 for e in edges]


def test_each_piece_goes_where_the_first_voice_said_it(tmp_path: Path) -> None:
    then = [0.2, 1.3, 2.4]
    parts = revoice.place(revoice.pieces(_take(tmp_path), NOW, then), 3.0)
    assert len(parts) == 3 and max(abs(o) for p in parts for o in p["off"]) < 0.01
    _, edges = _loud(revoice.cut(parts, tmp_path))
    assert edges[::2] == pytest.approx([t + 0.07 for t in then], abs=0.04)
    assert [b - a for a, b in zip(edges[::2], edges[1::2], strict=True)] == pytest.approx([0.3] * 3, abs=0.03)


def test_pieces_never_run_into_each_other_or_past_the_end(tmp_path: Path) -> None:
    parts = revoice.place(revoice.pieces(_take(tmp_path), NOW, [0.5, 0.7, 1.9]), 2.2)
    for a, b in pairwise(parts):
        assert b["starts"] >= a["starts"] + a["lasts"] + revoice.GAP - 1e-6
    assert parts[-1]["starts"] + parts[-1]["lasts"] <= 2.2
    # The two that would meet are as far off as each other.
    assert parts[0]["off"][0] == pytest.approx(-parts[1]["off"][0], abs=0.01)


def test_a_piece_read_slower_is_stretched_only_a_little(tmp_path: Path) -> None:
    # No silence is known to come before a word, so it is one piece.
    take = _take(tmp_path)
    parts = revoice.place(revoice.pieces(take, [0.3, 0.8, 1.5, 2.0], [0.3, 1.0, 2.1, 2.9]), 4.0)
    assert len(parts) == 1 and parts[0]["stretch"] == pytest.approx(1 + revoice.STRETCH)
    [(at, path)] = revoice.cut(parts, tmp_path)
    with wave.open(str(path)) as w, wave.open(str(take)) as was:
        assert w.getnframes() == pytest.approx(was.getnframes() * 1.06 - 0, rel=0.03) and at >= 0
