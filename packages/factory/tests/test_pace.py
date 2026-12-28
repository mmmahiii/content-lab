"""The script sets the pace: silences, cutting in, and how long a picture stays."""

from __future__ import annotations

import io
import wave
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from content_lab_factory.providers import voice
from content_lab_factory.reels import design, planner, talk
from content_lab_factory.reels.line import ReelLine


def script(*says: str) -> Any:
    beats = [SimpleNamespace(say=s, text="", cuts=[], seconds=2.0, shot=SimpleNamespace(cast_roles=["her", "him"])) for s in says]  # fmt: skip
    return SimpleNamespace(beats=beats, voices=[])


def take(seconds: float) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(voice.SAMPLE_RATE)
        w.writeframes((np.ones(int(seconds * voice.SAMPLE_RATE)) * 5000).astype("<i2").tobytes())
    return out.getvalue()


def test_a_silence_is_read_wherever_it_is_written_and_never_said() -> None:
    plan = script("her: it's 600 each.\nhim: [1.4s] 600. [0.5] amazing.\n[2s]")
    assert [(t.who, t.text, t.rest) for t in talk.of(plan, 0)] == [
        ("her", "it's 600 each.", None),
        ("him", "600.", 1.4),
        ("him", "amazing.", 0.5),
    ]
    assert talk.hold(plan, 0) == 2.0
    assert "[" not in talk.heard(plan, 0)
    early = script("her: hi.\n[0.6s] him: here.")
    assert [(t.who, t.rest) for t in talk.of(early, 0)] == [("her", None), ("him", 0.6)]
    assert talk.hold(script("her: hi."), 0) is None
    assert talk.of(script("[1.5s]"), 0) == []


def test_only_pauses_survive_the_cleaning_of_a_line() -> None:
    kept = planner._spoken("him: [sighs] [1.2s] fine.\nher: [cut in] no.")
    assert kept == "him: [1.2s] fine.\nher: [cut in] no."


def test_the_recording_waits_and_cuts_in_where_the_script_does() -> None:
    _, spans = talk.join([take(1), take(1), take(1)], ["her", "him", "her"], [0.5, 1.5, talk.CUT_IN])
    assert [round(a, 2) for a, _ in spans] == [0.5, 3.0, 3.78]
    assert spans[1][0] + spans[1][1] == pytest.approx(spans[2][0])
    _, spans = talk.join([take(1), take(1)], ["her", "him"])
    assert round(spans[1][0], 2) == 1.12


def test_a_scene_lasts_as_long_as_its_words_and_the_silence_after_them() -> None:
    plan = script("her: one two three four five six.", "him: no.\n[1.8s]", "her: oh.")
    spec = SimpleNamespace(min_seconds=1, max_seconds=90, freeform=True)
    _, per = ReelLine._timing(plan, spec, 0.1, [1.5, 0.4, 0.4], talk.rests(plan))  # type: ignore[arg-type]
    assert per == [19, 24, 13]
    # Words on the screen as well never cut the voice off.
    sale = script("her: a very long line.", "him: no.")
    sale.beats[0].text = "SALE"
    assert ReelLine._timing(sale, spec, 0.1, [5.0, 0.4], talk.rests(sale))[1][0] >= 52  # type: ignore[arg-type]
    # A voice over waits where it is told to, and is timed as ever where it isn't.
    assert talk.rests(script("well? [3s]", "no.")) == [3.0, None]
    assert talk.rests(script("well?", "no.")) is None
    silent = script("her: oh.", "[2.6s]")
    assert ReelLine._timing(silent, spec, 0.1, [0.4, 0.0], talk.rests(silent))[1][1] == 26  # type: ignore[arg-type]


def test_the_director_is_told_of_a_silence_and_it_is_not_cut_up() -> None:
    plan = script("her: well?\nhim: [3s] no.")
    [(a, b)] = talk.quiet(plan, 0, None)
    assert b - a == pytest.approx(3.0, abs=0.11)
    row = {"role": "x", "seconds": 5.0, "lines": [], "talk": talk.script_of(plan, 0, None), "quiet": [(a, b)], "picture": ""}  # fmt: skip
    assert "nobody speaks" in design._beat_rows([row], "animation")
    people = [{"id": n, "kind": "character", "actions": []} for n in ("her", "him")]
    shots = design._police_shots([{"at": 0, "size": "medium", "on": "him"}], people, 5.0, row["talk"], [(a, b)])  # type: ignore[arg-type]
    assert shots and not any(a < s["at"] < b for s in shots)
