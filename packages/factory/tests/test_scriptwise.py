"""What a quick storyboard leaves out is taken from the script it was written from."""

from __future__ import annotations

from typing import Any

import pytest

from content_lab_factory.reels import design as art
from content_lab_factory.reels import places, propmaker, scriptwise, shorthand, staging, storyboard

DIRECTION = {"name": "market", "why": "plants", "palette": ["#f6f1e4", "#4f8f5a", "#e8643c"], "style": {"name": "ink", "look": "ink"}}  # fmt: skip


def board(cast: list[dict[str, Any]], scenes: list[dict[str, Any]]) -> dict[str, Any]:
    raw = {"direction": DIRECTION, "cast": cast, "scenes": [{"beat": i, "place": "market", **s} for i, s in enumerate(scenes)]}  # fmt: skip
    return art.Board.model_validate(raw).model_dump(by_alias=True, exclude_none=True)


def drawn(
    cast: list[dict[str, Any]], scenes: list[dict[str, Any]], script: list[dict[str, Any]], subject: str = ""
) -> list[dict[str, dict[str, Any]]]:  # fmt: skip
    doc = storyboard.compile_board(board(cast, scenes), script=script, subject=subject)
    return [{la["id"]: la for la in sc["layers"]} for sc in doc["scenes"]]


FERN = {"id": "fern", "thing": "droopy fern in clay pot"}


@pytest.mark.parametrize(
    ("said", "name", "feeling"),
    [
        ("founder (happy) @right", "founder", "happy"),
        ("fern (a bit jealous)", "fern", "angry"),
        ("ana (sarcastic) on sofa", "ana", "smug"),
    ],
)
def test_a_mood_in_brackets_is_a_mood(said: str, name: str, feeling: str) -> None:
    got = shorthand.there(said)
    assert got and (got["name"], got["feeling"]) == (name, feeling)


def test_who_carries_it_and_what_it_does_are_not_its_name() -> None:
    assert shorthand.there("plant carried by founder")["where"] == "hand of founder"  # type: ignore[index]
    got = shorthand.there("tulip leaning to fern")
    assert got and got["name"] == "tulip" and got["does"]["target"] == "fern"
    for whole in ("washing machine", "rolling pin @left", "frying pan on cooker"):
        assert "does" not in (shorthand.there(whole) or {}), whole


@pytest.mark.parametrize(
    ("said", "kind"),
    [
        ("droopy fern in a clay pot", "fern"),
        ("sign with an arrow", "sign"),
        ("cactus in a pot", "cactus"),
        ("yellow sticky notes", "note"),
        ("glass of water", "glass"),
    ],
)
def test_where_it_is_is_not_what_it_is(said: str, kind: str) -> None:
    assert staging.thing_name(said) == kind


def test_only_who_does_something_has_a_face() -> None:
    cast = [FERN, {"id": "cactus", "thing": "cactus"}, {"id": "founder", "outfit": "coat"}]
    scene = {"here": ["fern on stall", "cactus on stall", "founder"], "acts": ["0 fern roll-eyes > cactus", "1 founder walk"]}  # fmt: skip
    (got,) = drawn(cast, [scene], [{"action": "The fern rolls its eyes"}])
    assert got["fern"]["being"]
    assert got["cactus"]["kind"] == "object"
    # The one the reel is about is somebody even while nothing happens to it.
    (got,) = drawn(cast, [scene], [{"action": ""}], subject="a cactus on holiday")
    assert got["cactus"]["being"]


def test_the_card_says_what_the_script_has_on_it() -> None:
    script = [
        {"action": "Fern holds up a card with two stars drawn on it", "said": "cactus."},
        {"action": "Fern glares", "said": "orchid. 1 star."},
        {"action": "Fern waves a sign reading 'water me'"},
        {"action": "Fern walks off"},
    ]
    here = [{"here": ["fern", "card in hand of fern"]}, {"here": ["fern", "card in hand of fern"]}, {"here": ["fern", "sign in hand of fern"]}, {"here": ["fern", "card in hand of fern"]}]  # fmt: skip
    got = drawn([FERN], [{**h, "acts": ["0 fern look-around"]} for h in here], script)
    assert [s["card"]["says"] for s in got[:2]] == ["2 stars", "1 star"]
    assert got[2]["sign"]["says"] == "water me"
    assert "card" not in got[3]  # with nothing on it, it only hides the fern


def test_our_own_card_is_used_even_when_a_special_one_was_ordered() -> None:
    assert not propmaker.unknown("card", {"card": "cream card with two gold stars"})
    assert propmaker.unknown("trophy", {"trophy": "a trophy shaped like a potato"})


def test_a_thirsty_plant_hangs_until_it_is_watered() -> None:
    scenes = [
        {"here": ["fern", "founder"], "acts": ["0 fern sigh"]},
        {"here": ["fern", "founder"], "acts": ["1 founder pour > fern"]},
        {"here": ["fern", "founder"], "acts": ["0 fern dance"]},
    ]
    one, two, three = drawn([FERN, {"id": "founder"}], scenes, [{"action": "she walks past", "seconds": 3}] * 3)  # fmt: skip
    assert one["fern"]["sag"] > 0.5 and "perks" not in one["fern"]
    assert two["fern"]["perks"] == pytest.approx(1.7)
    assert "sag" not in three["fern"]


def test_a_carried_plant_still_has_its_say() -> None:
    cast = [FERN, {"id": "plant", "thing": "new plant"}, {"id": "founder"}]
    scene = {"here": ["fern", "plant carried by founder"], "acts": ["0 founder walk to right", "1 plant wave (happy)", "2 fern wink"]}  # fmt: skip
    (got,) = drawn(cast, [scene], [{"action": "a new plant is carried past"}])
    assert got["plant"]["kind"] == "object" and got["plant"]["place"] == "hand of founder"
    assert got["plant"]["acts"][0]["expression"] == "happy"
    final = art._police_object(got["plant"], {"kind": "object"}, 3.0)
    assert final and final["acts"] == [{"at": 1.0, "action": "wave", "expression": "happy"}]


def test_hands_are_free_for_the_next_thing() -> None:
    scenes = [
        {"here": ["founder", "watering can in founder's hand"], "acts": []},
        {"same": True, "here": ["cactus in founder's arms"], "acts": []},
    ]
    _, two = drawn([{"id": "founder"}], scenes, [])
    assert "cactus" in two and "watering-can" not in two


def test_among_plants_a_pot_is_a_flowerpot() -> None:
    script = [{"action": "She stacks pots by the ferns", "setting": "flower market stall"}]
    (got,) = drawn([{"id": "founder"}], [{"here": ["founder", "pots on floor", "stall"]}], script)
    assert got["pots"]["thing"] == "plant-pot" and got["stall"]["thing"] == "flower-stall"
    script = [{"action": "He drains the pasta", "setting": "a kitchen"}]
    (got,) = drawn([{"id": "founder"}], [{"here": ["founder", "pot on floor"]}], script)
    assert staging.thing_name(got["pot"]["thing"]) == "pot"


def test_money_goes_to_the_seller_not_onto_what_is_bought() -> None:
    scene = {"here": ["founder", "cactus on counter"], "acts": ["1 founder pay > cactus"]}
    (got,) = drawn([{"id": "founder"}], [scene], [{"action": "she pays for the cactus"}])
    assert got["founder-cash"]["place"] == "hand of founder"
    assert got["founder"]["actions"][-1].get("target") != "cactus"


def test_a_place_keeps_what_its_details_leave_out() -> None:
    _, court = places.where("courtroom: podium @centre, dark")
    assert court and court["wall"] == "panels" and court["indoor"]
    own, more = places.where("beach: sunset, deckchair @left")
    assert own == "beach" and more == {"undrawn": [{"thing": "deckchair", "at": "left"}]}


def test_a_leaf_that_drops_off_is_not_dropped_by_anybody() -> None:
    assert "drop" not in [n for _, n, _ in staging.events("a brown leaf drops off the fern")]
    assert scriptwise.stars_in("a two-star card") == "2 stars"


@pytest.mark.parametrize("who", ["hacker", "landlord", "tourist", "patient"])
def test_people_by_what_they_are_are_people(who: str) -> None:
    (got,) = drawn([], [{"here": [f"{who} @left"], "acts": []}], [])
    assert got[who]["kind"] == "character" and got[who]["hair"]


@pytest.mark.parametrize("said", ["a card with 2/5 stars", "a card with two out of five stars"])
def test_two_out_of_five_is_not_five(said: str) -> None:
    assert scriptwise.stars_in(said) == "2 out of 5 stars"


def test_a_tool_survives_a_name_of_two_words() -> None:
    (told,) = shorthand.act("1 old woman pour > mug using teapot")
    got = shorthand.by_name(told, ["old-woman", "mug"])
    assert (got["who"], got["do"], got["target"], got["using"]) == ("old-woman", "pour", "mug", "teapot")  # fmt: skip
