"""A page's drawn characters can come back looking the same. No provider calls."""

from __future__ import annotations

from typing import Any

import pytest

from content_lab_factory.reels import design as art
from content_lab_factory.reels import ensemble, storyboard

MUM = {"id": "mum", "look": "old, silver bun, green cardigan, glasses"}
SOCK = {"id": "sock", "thing": "sock", "colors": ["#e4572e"]}
HERO = {"id": "hero", "look": "superhero with a red cape"}
REX = {"id": "rex", "species": "dog", "color": "#222222", "accent": "#eeeeee"}


def drawn(cast: list[dict[str, Any]], known: dict[str, Any], reel_id: str = "R") -> dict[str, Any]:
    """A storyboard all the way to the design that is rendered."""

    doc = {
        "direction": {"name": "x", "why": "y", "palette": ["#f3e6d3", "#d9744a", "#2b2f55", "#6fa3a0"]},
        "cast": cast,
        "scenes": [{"beat": 0, "place": "kitchen", "here": [f"{p['id']} @left" for p in cast],
                    "acts": [f"0.5 {p['id']} jump" for p in cast]}],
    }  # fmt: skip
    board = art.Board.model_validate(doc).model_dump(by_alias=True, exclude_none=True)
    ensemble.bring_back(board, known)
    spec = {"role": "beat", "seconds": 4, "lines": [], "said": "", "action": "", "setting": "", "picture": "", "media": 0, "has_media": False}  # fmt: skip
    made = storyboard.compile_board(board, reel_id=reel_id)
    return art.police_design(made, [spec], media_count=0, kind="animation")[0]


def looks(design: dict[str, Any]) -> dict[str, dict[str, Any]]:
    layers = [la for sc in design["scenes"] for la in sc["layers"]]
    return {la["id"]: ensemble.look_of(la) for la in layers if ensemble.look_of(la)}


@pytest.fixture()
def page(factory):
    def reel(reel_id: str, status: str = "ready") -> None:
        now = "2026-12-24T00:00:00Z"
        factory.db.execute(
            "INSERT INTO reels (id, status, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (reel_id, status, now, now),
        )

    return factory.db, reel


def test_they_come_back_exactly_as_they_were(page) -> None:
    db, reel = page
    reel("R1")
    first = drawn([MUM, SOCK, REX, HERO], {}, "R1")
    assert sorted(ensemble.remember(db, "P", "R1", first)) == ["hero", "mum", "rex", "sock"]
    known = ensemble.known(db, "P")
    again = drawn([{"id": n, "back": n} for n in ("mum", "sock", "rex", "hero")], known, "R2")
    assert looks(again) == looks(first)
    assert looks(again)["hero"]["accent"] == looks(first)["hero"]["accent"]  # the cape stays red
    assert looks(again)["mum"]["hair"] == "bun" and looks(again)["sock"]["thing"] == "sock"


def test_new_clothes_do_not_make_someone_else_of_them(page) -> None:
    db, reel = page
    reel("R1")
    ensemble.remember(db, "P", "R1", drawn([MUM], {}, "R1"))
    known = ensemble.known(db, "P")
    before = known["mum"]["look"]
    coat = {"id": "gran", "back": "mum", "outfit": "coat", "hair": "afro", "skin": "#000000"}
    after = looks(drawn([coat], known, "R2"))["gran"]
    assert after["outfit"] == "coat"
    assert {k: after[k] for k in ("hair", "skin", "hair_color")} == {k: before[k] for k in ("hair", "skin", "hair_color")}  # fmt: skip


def test_nobody_has_to_come_back(page) -> None:
    db, reel = page
    assert ensemble.brief(ensemble.known(db, "P")) == ""
    reel("R1")
    ensemble.remember(db, "P", "R1", drawn([MUM], {}, "R1"))
    known = ensemble.known(db, "P")
    other = {"id": "mum", "look": "ginger afro, red hoodie"}
    new = drawn([other], known, "R2")
    assert looks(new)["mum"]["hair"] == "afro"
    reel("R2")
    # A different mum is kept as well, under a name of her own.
    assert ensemble.remember(db, "P", "R2", new) == ["mum-2"]
    assert set(ensemble.known(db, "P")) == {"mum", "mum-2"}
    assert ensemble.known(db, "another page") == {}
    assert ensemble.bring_back({"cast": [{"id": "x", "back": "nobody"}]}, known) == []


def test_only_what_viewers_saw_is_offered(page) -> None:
    db, reel = page
    reel("R1", "killed")
    ensemble.remember(db, "P", "R1", drawn([MUM], {}, "R1"))
    assert ensemble.known(db, "P") == {}
    # Drawn twice: the first version was thrown away, so only the second is remembered.
    reel("R2")
    ensemble.remember(db, "P", "R2", drawn([SOCK], {}, "R2"))
    ensemble.remember(db, "P", "R2", drawn([REX], {}, "R2"))
    assert list(ensemble.known(db, "P")) == ["rex"]


def test_the_list_puts_a_storylines_character_first(page) -> None:
    db, reel = page
    for n in ("R1", "R2", "R3"):
        reel(n)
    ensemble.remember(db, "P", "R1", drawn([MUM], {}, "R1"))
    ensemble.remember(db, "P", "R2", drawn([SOCK], {}, "R2"))
    ensemble.remember(db, "P", "R3", drawn([SOCK], {}, "R3"))
    assert list(ensemble.known(db, "P")) == ["sock", "mum"]
    text = ensemble.brief(ensemble.known(db, "P", ["R1"]))
    assert text.index("- mum: old, bun hair") < text.index("- sock: a living sock (2 reels")
    assert text.count("RETURNS in this storyline") == 1


def test_somebody_undescribed_looks_new_in_every_reel() -> None:
    seen = [looks(drawn([{"id": "mum"}], {}, r))["mum"] for r in ("R1", "R1", "R2", "R3", "R4")]
    assert seen[0] == seen[1]
    assert len({str(s) for s in seen}) > 2
