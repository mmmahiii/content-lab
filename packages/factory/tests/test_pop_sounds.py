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
    icons = {icon for icon, _move, _marks in pops.library().values()}
    moves = {"~" + move for _icon, move, _marks in pops.library().values()} | {"~type", "~card", "~slam", "~count"}
    for k in pop_sounds.kinds():
        assert k.lands in ("peak", "start") and k.names
        assert all((PACK_DIR / f"{s}.ogg").exists() for s in k.stored), k
        assert not set(k.goes_with) - icons - moves - {"~plus"}, k
    heard = {x for k in pop_sounds.kinds() if k.stored and "worldly" not in k.marks for x in k.goes_with}
    assert not moves - heard, "a move that makes no sound"


@pytest.mark.parametrize(
    ("name", "what"),
    [("Woosh", "whoosh"), ("Swoosh Down", "down"), ("Swoosh Up", "whoosh"), ("Keyboard Typing", "typing"), ("Typewriter Ding", "later"),
     ("Camera Shutter", "camera"), ("Sub Boom", "boom"), ("Error Buzz", "wrong"), ("Phone Vibrate", "buzz"), ("whoosh_3", "whoosh"),
     ("Dog bark", "dog"), ("Cat Meow", "cat"), ("Tick Tock", "tick"), ("Heartbeat", "heart"), ("Snare Roll", "later"),
     ("Thud - when the alarm stops", "slam")],
)  # fmt: skip
def test_a_sound_is_known_by_its_name(name: str, what: str) -> None:
    assert pop_sounds.goes_with(name) == (what,)


def test_a_name_that_says_nothing_is_kept_but_not_used() -> None:
    assert pop_sounds.goes_with("Final v2 export") == () and pop_sounds.used_for("Braam") == ""


def test_the_apps_own_sounds_do_until_others_are_added(factory, tmp_path: Path) -> None:
    extras = [_pop("icon", "clock", "clock"), _pop("typed", "Sahih Muslim 782", "type", 6, 8), _pop("name", "muhammad", "slam", 10, 12)]
    before = pop_sounds.choose(extras, factory.bank, reel_id="R1")
    assert [s["what"] for s in before] == ["whoosh", "tick", "typing", "slam"]
    assert before == pop_sounds.choose(extras, factory.bank, reel_id="R1")
    pop_sounds.add(factory.bank, [("Tick Tock.wav", _wav(tmp_path))], tmp_path)
    after = pop_sounds.choose(extras, factory.bank, reel_id="R1")
    assert [s["title"] for s in after if s["what"] == "tick"] == ["Tick Tock"]
    assert after[2]["until"] < 7  # the keys stop when the last letter is there


def test_an_added_sound_named_after_a_thing_goes_with_it(factory, tmp_path: Path) -> None:
    dog = [_pop("icon", "dog", "rise")]
    assert [s["what"] for s in pop_sounds.choose(dog, factory.bank, reel_id="R")] == ["whoosh"]
    pop_sounds.add(factory.bank, [("Dog bark.wav", _wav(tmp_path))], tmp_path)
    assert [s["what"] for s in pop_sounds.choose(dog, factory.bank, reel_id="R")] == ["whoosh", "dog"]


def test_silly_sounds_stay_off_an_islam_page_and_one_boom_is_enough(factory, tmp_path: Path) -> None:
    pop_sounds.add(factory.bank, [("Record Scratch.wav", _wav(tmp_path))], tmp_path)
    card = [_pop("card", "HOWEVER", "card")]
    assert pop_sounds.choose(card, factory.bank, reel_id="R")[0]["what"] == "scratch"
    assert pop_sounds.choose(card, factory.bank, reel_id="R", faith=True)[0]["what"] == "slam"
    twice = [_pop("icon", "collision", "grow"), _pop("icon", "volcano", "shake", 6, 8)]
    assert [s["what"] for s in pop_sounds.choose(twice, factory.bank, reel_id="R")].count("boom") == 1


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
    assert [(s["title"], s["used_for"]) for s in got.json()["sounds"]] == [("Woosh", "icons coming in"), ("Braam", "")]
    assert client.post("/sounds", files=[("files", ("x.zip", b"not a zip"))]).status_code == 422
