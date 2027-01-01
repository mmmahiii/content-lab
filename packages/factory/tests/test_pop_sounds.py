"""What is heard when something pops up over a clip, and adding more sounds."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import numpy as np
import pytest

from content_lab_factory.reels import pop_sounds, pops
from content_lab_factory.reels import sound as director
from content_lab_factory.render import foley
from content_lab_factory.sounds import PACK_DIR

SR = foley.SR


def _pop(kind: str, name: str, move: str, at: float = 2.0, until: float = 3.6, **more) -> dict:
    return {"kind": kind, "name": name, "move": move, "at": at, "until": until} | more


def _both(x: np.ndarray) -> np.ndarray:
    return np.stack([x, x], axis=1)


def _wav(tmp_path: Path, seconds: float = 0.3, name: str = "x.wav") -> bytes:
    t = np.arange(int(SR * seconds)) / SR
    return foley.write_wav(_both(0.4 * np.sin(2 * np.pi * 500 * t) * np.exp(-t * 9)), tmp_path / name).read_bytes()


def test_everything_in_the_list_is_really_there() -> None:
    assert set(pop_sounds._said()) <= {k.what for k in pop_sounds.kinds()}
    icons = {icon for icon, _move, _marks in pops.library().values()}
    moves = {"~" + move for _icon, move, _marks in pops.library().values()} | {"~type", "~card", "~slam", "~count"}
    for k in pop_sounds.kinds():
        assert k.lands in ("peak", "start", "end") and k.names
        assert all((PACK_DIR / f"{s}.ogg").exists() for s in k.stored), k
        assert not set(k.goes_with) - icons - moves - {"~plus"} - set(pop_sounds._MOVES), k
    heard = {x for k in pop_sounds.kinds() if k.stored and "light" not in k.marks for x in k.goes_with}
    assert not moves - heard, "a move that makes no sound"


@pytest.mark.parametrize(
    ("name", "what"),
    [("Woosh", "whoosh"), ("Swoosh Down", "down"), ("Swoosh Up", "whoosh"), ("Keyboard Typing", "typing"), ("Typewriter Ding", "bell"),
     ("Camera Shutter", "camera"), ("Sub Boom", "boom"), ("Error Buzz", "wrong"), ("Phone Vibrate", "buzz"), ("whoosh_3", "whoosh"),
     ("Dog bark", "dog"), ("Cat Meow", "cat"), ("Tick Tock", "tick"), ("Heartbeat", "heart"), ("Snare Roll", "roll"), ("Tension Riser", "build"), ("VHS Rewind", "back"),
     ("Thud - when the alarm stops", "slam")],
)  # fmt: skip
def test_a_sound_is_known_by_its_name(name: str, what: str) -> None:
    assert pop_sounds.goes_with(name) == (what,)


def test_a_name_that_says_nothing_is_kept_but_not_used() -> None:
    assert pop_sounds.goes_with("Final v2 export") == () and pop_sounds.used_for("Loop 4") == ""


def test_the_apps_own_sounds_do_until_others_are_added(factory, tmp_path: Path) -> None:
    extras = [_pop("icon", "clock", "clock"), _pop("typed", "Sahih Muslim 782", "type", 6, 8), _pop("name", "muhammad", "slam", 10, 12)]
    before = pop_sounds.choose(extras, factory.bank, reel_id="R1")
    assert {"typing", "slam"} < {s["what"] for s in before}
    assert before == pop_sounds.choose(extras, factory.bank, reel_id="R1")
    pop_sounds.add(factory.bank, [("Tick Tock.wav", _wav(tmp_path))], tmp_path)
    many = [s for n in range(20) for s in pop_sounds.choose(extras, factory.bank, reel_id=f"R{n}")]
    assert {s["title"] for s in many if s["what"] == "tick"} == {"Tick Tock"}
    assert all(s["until"] < 7 for s in many if s["what"] == "typing")  # the keys stop with the last letter


def test_an_added_sound_named_after_a_thing_goes_with_it(factory, tmp_path: Path) -> None:
    dog = [_pop("icon", "dog", "rise")]
    assert [s["what"] for s in pop_sounds.choose(dog, factory.bank, reel_id="R")] == ["whoosh"]
    pop_sounds.add(factory.bank, [("Dog bark.wav", _wav(tmp_path))], tmp_path)
    assert "dog" in {s["what"] for n in range(5) for s in pop_sounds.choose(dog, factory.bank, reel_id=f"R{n}")}


def test_silly_sounds_stay_off_an_islam_page_and_one_boom_is_enough(factory, tmp_path: Path) -> None:
    pop_sounds.add(factory.bank, [("Record Scratch.wav", _wav(tmp_path))], tmp_path)
    card = [_pop("card", "HOWEVER", "card")]

    def played(**more) -> set[str]:
        return {pop_sounds.choose(card, factory.bank, reel_id=f"R{n}", **more)[0]["what"] for n in range(20)}

    assert played() == {"scratch", "slam"}
    assert played(faith=True) == played(said="He died in the war.") == {"slam"}
    twice = [_pop("icon", "collision", "grow"), _pop("icon", "volcano", "shake", 6, 8)]
    for n in range(20):
        assert [s["what"] for s in pop_sounds.choose(twice, factory.bank, reel_id=f"R{n}")].count("boom") < 2


def test_a_pack_is_added_once_and_nothing_else_in_it(factory, tmp_path: Path) -> None:
    pack = io.BytesIO()
    with zipfile.ZipFile(pack, "w") as z:
        z.writestr("Pack 1/01 - Woosh.wav", _wav(tmp_path))
        z.writestr("../../02 - Pop.wav", _wav(tmp_path, 0.1))
        z.writestr("READ ME.pdf", b"%PDF")
    got = pop_sounds.add(factory.bank, [("pack.zip", pack.getvalue())], tmp_path)
    assert [(g["title"], g["added"]) for g in got] == [("Woosh", True), ("Pop", True)]
    again = pop_sounds.add(factory.bank, [("pack.zip", pack.getvalue())], tmp_path)
    assert not any(g["added"] for g in again)
    assert pop_sounds.add(factory.bank, [("notes.txt", b"hello")], tmp_path)[0]["why"] == "not a sound"


@pytest.mark.parametrize("lands", ["peak", "start"])
def test_it_is_heard_as_it_lands_and_under_the_narrator(factory, tmp_path: Path, lands: str) -> None:
    quiet = np.zeros(int(0.2 * SR))
    swell = np.sin(np.arange(int(0.4 * SR)) * 0.2) * np.linspace(0.1, 0.8, int(0.4 * SR))
    file = foley.write_wav(_both(np.concatenate([quiet, swell])), tmp_path / "s.wav")
    t = np.arange(SR) / SR
    voice = foley.write_wav(_both(0.3 * np.sin(2 * np.pi * 220 * t)), tmp_path / "v.wav")
    out, _ = director.mix(
        director.Design(mode="silent"), total=5.0, shelf=None, music=None, out=tmp_path / "o.wav", page_id=None, reel_id="R",
        voice=[(0.0, voice)], extras=[{"file": file, "lands": lands, "at": 3.0, "until": 4.5, "level": -20.0}],
    )  # fmt: skip
    x = np.abs(director._load(out, "ffmpeg", {})).max(axis=1)
    on = np.flatnonzero(x[2 * SR :] > 0.003) / SR + 2
    assert on[0] == pytest.approx(3.0 if lands == "start" else 2.6, abs=0.05)
    assert on[-1] < 4.5
    assert x[2 * SR :].max() < 0.7 * x[:SR].max()


def test_sounds_are_added_over_the_app(factory, tmp_path: Path, monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from content_lab_factory import server

    monkeypatch.setattr(server, "factory", lambda: factory)
    client = TestClient(server.app)
    got = client.post("/sounds", files=[("files", ("Woosh.wav", _wav(tmp_path))), ("files", ("Braam.wav", _wav(tmp_path)))])
    assert got.status_code == 201
    assert [(s["title"], s["used_for"]) for s in got.json()["sounds"]] == [("Woosh", "icons coming in"), ("Braam", "the big moment, collision, volcano")]
    assert client.post("/sounds", files=[("files", ("x.zip", b"not a zip"))]).status_code == 422


def _story(*lines: str, extras=()) -> list[tuple[str, float]]:
    """Each word takes half a second."""

    timed = [[(w, 0.5 * n) for n, w in enumerate(line.split())] for line in lines]
    return [(m["name"], m["at"]) for m in pop_sounds.moments(timed, [0.5 * len(t) for t in timed], list(extras))]


def test_a_riser_waits_for_the_one_big_moment() -> None:
    dull = "The line at the shop is long and nobody knows who is next today."
    assert _story(dull, dull) == []
    assert _story(dull, "Here's why it never moves at all for you.") == [("build", 8.0)]
    # It turns to what it was all for, and only near the end.
    assert _story(dull, dull, "So pick the one with fewer things in it.") == [("build", 14.0)]
    assert _story("So this happened.", dull, dull, dull) == []
    # Only one of them, the biggest first, and a hit where a word or a number is big on screen.
    card = _pop("card", "HOWEVER", "card", 7.0, 7.6)
    assert _story(dull, "However, here's why it never moves at all for you.", extras=[card]) == [("build", 7.0), ("hit", 7.0)]


def test_a_number_has_to_be_striking_to_be_built_up_to() -> None:
    dull = "The line at the shop is long and nobody knows who is next today."
    for number, kinds in (("100", []), ("95%", ["build", "hit"]), ("3 million", ["build", "hit"]), ("£60", ["build"])):
        assert [m for m, _ in _story(dull, dull, extras=[_pop("number", number, "count", 6.0, 7.5)])] == kinds


def test_nothing_swells_up_under_the_prophets_name_and_other_moments_are_few() -> None:
    dull = "The line at the shop is long and nobody knows who is next today."
    name = _pop("name", "muhammad", "slam", 5.5, 7.0)
    assert _story(dull, "Here's why it never moves at all for you.", extras=[name]) == []
    many = [m for m, _ in _story("Years ago I got a job in a town far away from here.", "Months later he walked out on all of us.", dull + " Hold on.")]
    assert len(many) == 2


def test_story_sounds_are_only_heard_once_somebody_added_them(factory, tmp_path: Path) -> None:
    story = [{"kind": "story", "name": "build", "move": "!build", "at": 5.0, "until": 5.1}]
    assert pop_sounds.choose(story, factory.bank, reel_id="R") == []
    pop_sounds.add(factory.bank, [("Drum Roll.wav", _wav(tmp_path))], tmp_path)
    assert [s["lands"] for s in pop_sounds.choose(story, factory.bank, reel_id="R")] == ["end"]
    assert pop_sounds.choose(story, factory.bank, reel_id="R", faith=True) == []


def test_the_same_icon_does_not_always_sound_the_same(factory) -> None:
    clock = [_pop("icon", "hourglass-not-done", "turn"), _pop("icon", "trophy", "grow", 6, 7.5), _pop("icon", "envelope", "rise", 10, 11.5)]
    ways = {tuple(s["asset_id"] for s in pop_sounds.choose(clock, factory.bank, reel_id=f"R{n}")) for n in range(12)}
    assert len(ways) > 6


def test_what_the_pages_last_reels_used_is_picked_less(factory) -> None:
    book = [_pop("icon", "bread", "rise")]

    def count(asset: str, **more) -> int:
        return sum(s["asset_id"] == asset for n in range(150) for s in pop_sounds.choose(book, factory.bank, reel_id=f"R{n}", **more))

    used = pop_sounds.choose(book, factory.bank, reel_id="R0")[0]["asset_id"]
    assert count(used, lately=[used]) < 0.75 * count(used)


def test_it_goes_quiet_right_before_the_big_moment(factory) -> None:
    story = {"kind": "story", "name": "build", "move": "!build", "at": 9.0, "until": 9.1}
    icons = [_pop("icon", "bread", "rise", 2, 3.5), _pop("icon", "clock", "clock", 6, 7.5)]
    for n in range(10):
        assert {s["with"] for s in pop_sounds.choose([*icons, story], factory.bank, reel_id=f"R{n}")} == {"bread"}
