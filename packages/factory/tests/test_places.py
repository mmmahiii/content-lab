"""Any place a script names is drawn as that place (reels/places.py)."""

from __future__ import annotations

from typing import Any

import pytest
from test_shorthand import final

from content_lab_factory.reels import ambience, places, staging


def drawn(place: str) -> dict[str, Any]:
    return final([{"beat": 0, "place": place, "here": ["nan @left"], "acts": ["0 nan look-around"]}])[0]  # fmt: skip


def test_every_known_place_is_made_of_things_that_exist() -> None:
    for name in places.MADE_OF:
        put = places.made(name)
        assert put and not put.get("undrawn"), name
        assert places.police(put) == put, name
        # One with its own drawing would never get here.
        assert staging.place_name(name) is None, name
    assert set(places._SAME.values()) <= set(places.MADE_OF)


def test_a_place_can_be_written_out() -> None:
    put = places.made(
        "night court: indoors, panelled #6b4a3a walls, arched windows, marble floor, "
        "podium @centre, scales on wall, 3 benches"
    )
    assert put == {
        "name": "night court", "indoor": True, "wall": "panels", "wall_color": "#6b4a3a", "windows": "arched", "ground": "tiles",
        "set": [{"thing": "podium", "at": "centre"}, {"thing": "scales", "on": "wall"}, {"thing": "bench", "many": 3}],
    }  # fmt: skip
    road = places.made("desert road: outdoors, sand, dunes beyond, cactus @far-left, pink sky")
    assert road and road["ground"] == "sand" and road["beyond"] == ["dunes"] and road["sky"]
    assert road["indoor"] is False


@pytest.mark.parametrize(
    ("said", "own", "ground"),
    [
        ("a courtroom", None, "boards"),
        ("castle kitchen", "kitchen", None),
        ("office of a lighthouse", "office", None),
        ("an old pirate ship at night", None, "deck"),
        ("a car park behind the shop", None, "road"),
        ("the sea", None, "water"),
        ("bottom of the sea", "underwater", None),
        ("Paris", None, None),
    ],
)
def test_a_name_finds_its_place(said: str, own: str | None, ground: str | None) -> None:
    place, put = places.where(said)
    assert place == own
    assert (put or {}).get("ground") == ground


def test_a_scene_keeps_its_place_through_to_the_drawing() -> None:
    back = drawn("courtroom")["background"]
    assert back["world"] == places.NAME
    assert back["made"]["name"] == "courtroom" and back["made"]["wall"] == "panels"


def test_what_nobody_has_drawn_is_still_in_the_place() -> None:
    sc = drawn("cheese moon: outdoors, rock, clouds beyond, fondue pump @right")
    assert any("fondue" in str(la.get("thing")) for la in sc["layers"])


def test_the_script_s_place_beats_a_nearby_one_from_the_list() -> None:
    raw = [{"beat": 0, "background": {"kind": "world", "world": "office"}, "layers": []}]
    notes: list[str] = []
    staging.stage(raw, [{"action": "She waits", "setting": "A courtroom, late", "seconds": 2}], ["#ffffff"], notes)  # fmt: skip
    assert raw[0]["background"]["made"]["name"] == "courtroom"
    # A car park is not a park.
    assert staging.wanted({"action": "He waits", "setting": "a car park"})["place"] is None
    # A place seen in passing is not where the scene is.
    assert staging.wanted({"action": "x", "setting": "A kitchen, a lighthouse outside"})["somewhere"] is None  # fmt: skip


def test_a_made_place_sounds_like_what_it_is_made_of() -> None:
    def air(name: str) -> str | None:
        heard = ambience.scene_air({"background": {"kind": "world", "world": places.NAME, "made": places.made(name)}})  # fmt: skip
        return heard.word if heard else None

    assert air("ship deck") == "waves"
    assert air("football pitch") == "crowd"
    assert air("desert") == "wind"
    assert air("courtroom") is None


def test_a_fridge_is_not_an_ice_cave():
    _, made = places.where("office fridge: indoors, white fridge shelf, strip light")
    assert made["wall"] == "plain" and made["ground"] == "tiles"
