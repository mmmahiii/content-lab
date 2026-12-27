"""Ordinary life as a director writes it down: everything the lines say is there, in its place,
and done by whoever does it."""

from __future__ import annotations

from typing import Any

import pytest
from test_shorthand import board, final, layer

from content_lab_factory.reels import shorthand, staging


def scene(place: str, here: list[str], acts: list[str], **more: Any) -> dict[str, Any]:
    return final([{"beat": 0, "place": place, "here": here, "acts": acts, **more}])[0]


def does(sc: dict[str, Any], who: str) -> list[tuple[str, str | None]]:
    return [(a["action"], a.get("target")) for a in layer(sc, who)["actions"]]


def test_a_thing_on_a_thing_on_a_table_brings_all_of_it() -> None:
    sc = scene("kitchen", ["nan @left", "garlic on chopping board on table @centre"], ["0 nan smash > garlic"])  # fmt: skip
    assert layer(sc, "garlic")["place"] == "chopping-board"
    assert layer(sc, "chopping-board")["place"] == "table"
    assert layer(sc, "table")["place"] == "floor"


@pytest.mark.parametrize(
    ("said", "done"),
    [
        ("ice > cake", "decorate"),
        ("butter > toast", "spread"),
        ("carve > turkey", "chop"),
        ("simmer > soup", "stir"),
        ("pick > flower", "pick-up"),
        ("snuggle > dad", "cuddle"),
        ("smooch > dad", "kiss"),
    ],
)
def test_everyday_words_for_what_people_do(said: str, done: str) -> None:
    assert staging.action_name(said.split(" ")[0]) == done


def test_a_tomato_is_picked_from_its_plant() -> None:
    sc = scene("garden", ["nan @left", "tomato plant @right"], ["0 nan pick > tomato"])
    plant, fruit = layer(sc, "tomato-plant"), layer(sc, "tomato")
    assert abs(plant["x"] - fruit["x"]) < 120
    assert fruit["place"] == "air"
    assert does(sc, "nan") == [("pick-up", "tomato")]


def test_money_is_handed_over_across_the_counter() -> None:
    sc = scene("shop", ["sam behind counter @right", "nan @left", "cake on counter"], ["0 nan pay > sam"])  # fmt: skip
    assert does(sc, "nan") == [("give", "sam")]
    assert layer(sc, "nan-cash")["place"] == "hand-of-nan"
    assert layer(sc, "counter")["place"] == "ahead"  # in front of the shopkeeper, not behind


def test_somebody_under_a_car_is_under_it() -> None:
    sc = scene("garage", ["dev lying under car", "spanner in hand of dev"], ["0 dev fix > car"])
    assert layer(sc, "dev")["place"] == "under-car"
    assert layer(sc, "spanner")["place"] == "hand-of-dev"


def test_an_egg_is_cracked_into_the_bowl() -> None:
    sc = scene("kitchen", ["dev @right", "egg in hand of dev", "bowl on table @centre"], ["0 dev crack > bowl"])  # fmt: skip
    assert does(sc, "dev") == [("drop", "bowl")]


def test_leaning_on_somebody_beside_you_is_a_cuddle() -> None:
    cast = [{"id": "sam"}, {"id": "dev"}]
    sc = board([{"beat": 0, "place": "living-room", "here": ["sam on sofa @left", "dev on sofa @right"], "acts": ["0 sam lean > dev", "2 both smile"]}], cast)["scenes"][0]  # fmt: skip
    assert does(sc, "sam")[:2] == [("sit", "sofa"), ("cuddle", "dev")]
    assert [a for a, _ in does(sc, "dev")][-1] == does(sc, "sam")[-1][0]


def test_what_is_in_a_lap_or_on_a_ceiling_is_there() -> None:
    sc = scene("living-room", ["nan on armchair", "cat on lap of nan", "lamp on ceiling"], ["1 nan stroke > cat"])  # fmt: skip
    assert layer(sc, "cat")["place"] == "hand-of-nan"
    assert layer(sc, "lamp")["place"] == "air"


def test_a_description_is_somebody_however_it_is_put() -> None:
    sc = scene(
        "park",
        [
            "hero: superhero, red cape, blue suit @left",
            "ana: a tired woman in a red dress @centre",
            "bob: man with a grey beard and glasses holding mug @right",
            "photo of mum on bench",
        ],
        ["0 bob wave"],
    )
    looks = {la["id"]: la for la in sc["layers"] if la["kind"] == "character"}
    assert set(looks) == {"hero", "ana", "bob"}  # a photo of somebody is a photo
    assert (looks["hero"]["outfit"], looks["hero"]["accessory"]) == ("superhero", "cape")
    assert looks["ana"]["outfit"] == "dress"
    assert (looks["bob"]["beard"], looks["bob"]["accessory"], looks["bob"]["prop"]) == ("beard", "glasses", "mug")  # fmt: skip


def test_whoever_kneels_or_gets_a_hug_is_a_person() -> None:
    sc = scene("park", ["dev kneeling @left", "zuri @right"], ["1 dev hug > zuri"])
    assert {la["id"] for la in sc["layers"] if la["kind"] == "character"} == {"dev", "zuri"}
    assert does(sc, "dev")[0][0] == "kneel"


def test_clothes_for_one_scene_are_for_that_scene() -> None:
    told = [
        {"beat": 0, "place": "bedroom", "here": ["sam in blue pyjamas @left"], "acts": ["0 sam yawn"]},
        {"beat": 1, "place": "office", "here": ["sam @left"], "acts": ["0 sam wave"]},
    ]  # fmt: skip
    night, day = (layer(sc, "sam") for sc in final(told))
    assert night["outfit"] == "pyjamas" != day["outfit"]
    assert (night["hair"], night["skin"]) == (day["hair"], day["skin"])


def test_in_something_is_a_place_unless_it_is_worn() -> None:
    assert shorthand.there("sock in shoe")["where"] == "in shoe"
    assert shorthand.there("letter in coat")["where"] == "in coat"
    both = shorthand.there("sam in pyjamas in bed")
    assert (both["wears"], both["where"], both["name"]) == ("pyjamas", "in bed", "sam")


def test_a_fish_with_something_to_do_is_an_animal_and_one_on_a_plate_is_dinner() -> None:
    def kinds(here: list[str], acts: list[str]) -> dict[str, str]:
        scene = final([{"beat": 0, "place": "garden", "here": here, "acts": acts}])[0]
        return {la["id"]: la["kind"] for la in scene["layers"] if la.get("id")}

    assert kinds(["fish @right", "sam @left"], ["1 fish laugh"])["fish"] == "animal"
    assert kinds(["robot @right", "sam @left"], ["1 robot wave"])["robot"] == "animal"
    assert kinds(["fish on plate on table", "sam @left"], ["1 sam eat > fish"])["fish"] == "object"
