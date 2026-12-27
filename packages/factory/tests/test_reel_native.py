"""Reels that feel like reels, not books (Mahi 2026-12-20): spoken captions, an edit
rhythm, a built first frame, a loop ending, and a critic that checks for all of it."""

from __future__ import annotations

import itertools

from content_lab_factory.reels import captions, design, writing
from content_lab_factory.reels.writing import ScriptReview


def test_spoken_captions_follow_the_voice_in_short_chunks() -> None:
    text = "you've been boiling them wrong. drain, shake, then 40 minutes at 220."
    chunks = captions.chunks(text, 0.15, 4.0)
    words = [w["text"] for c in chunks for w in c["words"]]
    assert words == [w.rstrip(".,") for w in text.split()]
    assert all(1 <= len(c["words"]) <= captions.MAX_WORDS for c in chunks)
    # In time order, each on screen until the next, the first as the voice starts.
    assert chunks[0]["at"] == 0.15
    for a, b in itertools.pairwise(chunks):
        assert a["at"] < b["at"] and a["end"] == b["at"]
    assert 4.0 < chunks[-1]["end"] <= 4.6
    # A full stop ends a chunk: "wrong" never shares a caption with "drain".
    assert any(c["words"][-1]["text"] == "wrong" for c in chunks)


def test_captions_avoid_the_words_already_on_screen() -> None:
    clear, _ = captions.spot([{"kind": "text", "y": 300, "max_h": 300}])
    assert clear == 1220
    busy, _ = captions.spot([{"kind": "text", "y": 1180, "max_h": 260}])
    assert busy != 1220
    layer = captions.layer_for("hi there", 1.0, [], ["#111111", "#222222", "#eeeeee", "#ffc93c"])
    assert layer and layer["kind"] == "captions" and layer["accent"] == "#ffc93c"


def _scene(seconds: float, layers: list[dict] | None = None) -> dict:
    return {"seconds": seconds, "layers": layers or [], "transition": "fade"}


def test_long_scenes_get_editor_cuts_so_nothing_sits_still() -> None:
    sc = _scene(7.0, [{"kind": "text", "delay": 0}])
    cuts = design._rhythm(None, sc)
    marks = [0.0, *cuts, 7.0]
    assert cuts and max(b - a for a, b in itertools.pairwise(marks)) <= design.MAX_STILL
    # Something already changing (a layer landing, an action) counts as new.
    busy = _scene(4.0, [{"kind": "text", "delay": 2.0}])
    assert design._rhythm(None, busy) == []
    # The designer's own cuts are kept when sane, junk dropped.
    assert design._rhythm([1.5, "x", -2, 99], _scene(3.0)) == [1.5]
    assert design._rhythm(None, _scene(1.8)) == []


def test_first_frame_is_built_and_the_end_loops() -> None:
    first = _scene(
        3.0,
        [
            {"kind": "character", "delay": 0.4, "effect": "rise"},
            {"kind": "text", "delay": 0.8, "effect": "pop"},
        ],
    )
    last = _scene(3.0, [{"kind": "text", "exit": "fade", "until": 2.8}])
    design._frame_zero([first, last])
    design._loop_end([first, last])
    assert first["layers"][0]["delay"] == 0 and first["layers"][0]["effect"] == "none"
    assert first["layers"][1]["delay"] == 0.8  # words may still land on the beat
    assert first["transition"] == "cut"
    assert "exit" not in last["layers"][0] and "until" not in last["layers"][0]


def test_book_narration_is_caught() -> None:
    assert writing.literary("air got in. the hum went soft")
    assert writing.literary("and the room fell silent")
    assert not writing.literary("you've been boiling them wrong")
    assert not writing.literary("air fryer, 12 minutes")
    assert writing.voice_problem("the hum went soft", cooking=False)


def test_the_critic_must_score_the_reel_checks() -> None:
    required = ScriptReview.model_json_schema()["required"]
    assert {"scroll_stop", "density", "sendable"} <= set(required)
    base = {
        "makes_sense": 2,
        "hook_clear": 2,
        "beats_follow": 2,
        "payoff": 2,
        "voice": 2,
        "problem": "",
        "unsure_facts": [],
    }
    assert ScriptReview(**base).passed
    assert not ScriptReview(**base, scroll_stop=0).passed
    assert not ScriptReview(**{**base, "voice": 1}, density=1, sendable=1, scroll_stop=1).passed
    assert writing.rejection("no").scroll_stop == 0


def test_writer_is_told_how_reels_work() -> None:
    for rules in (writing.FREE_RULES, writing.RULES):
        assert "Frame one is the best frame" in rules
        assert "every 1-2 seconds" in rules
    assert "poem" not in writing.FREE_RULES and "poet" not in writing.STORY
    assert "Narration is optional" in writing.STORY


def test_a_line_replaced_at_the_end_still_leaves() -> None:
    last = _scene(
        3.0,
        [
            {"kind": "text", "exit": "fade", "until": 2.3},
            {"kind": "text", "delay": 2.4},
        ],
    )
    design._loop_end([last])
    assert last["layers"][0]["exit"] == "fade" and last["layers"][0]["until"] == 2.3


def test_spoken_words_show_even_without_a_voice() -> None:
    from types import SimpleNamespace

    from content_lab_factory.reels.line import ReelLine

    line = SimpleNamespace(_voices={"r1": [None, None]})
    plan = SimpleNamespace(
        beats=[SimpleNamespace(say=""), SimpleNamespace(say="drain them, then shake hard.")]
    )
    props = {
        "direction": {"palette": ["#111111", "#222222", "#eeeeee", "#ffc93c"]},
        "scenes": [{"seconds": 1.5, "layers": []}, {"seconds": 2.5, "layers": []}],
    }
    ReelLine._spoken_captions(line, props, "r1", plan)
    assert props["scenes"][0]["layers"] == []
    [cap] = props["scenes"][1]["layers"]
    words = [w["text"] for c in cap["chunks"] for w in c["words"]]
    assert words == ["drain", "them", "then", "shake", "hard"]
    assert cap["chunks"][0]["at"] == 0.15 and cap["chunks"][-1]["end"] <= 2.6


def test_free_form_rules_are_short_and_say_what_to_aim_for() -> None:
    # Mahi 2026-12-23: scripts felt flat; ~7 KB of mostly "don't" rules nudged it to play safe.
    # 2026-12-27: longer by how people talk, because scripts still "read very, very book-like".
    assert len(writing.FREE_RULES) + len(writing.FREE_STORY) < 4500
    assert "Bold and specific beats safe and general" in writing.FREE_RULES
    assert "A look with no words at all is often the\nbest line in it" in writing.FREE_STORY
