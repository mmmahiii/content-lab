"""Whoever is in the car goes with it, however the plan words it (journeys.py)."""

from __future__ import annotations

from typing import Any

import pytest

from content_lab_factory.reels import form, journeys, places, propmaker, staging, storyboard

ROAD = "country road: outdoors, road, hills beyond"


def board(scenes: list[dict[str, Any]], script: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    filled = form.Form.model_validate(
        {
            "direction": {"name": "x", "palette": ["#f6e7cf", "#e8743b", "#2f6f73", "#f2b84b", "#7a4a2e", "#d94f4f"]},
            "cast": [{"name": "ada", "look": "woman, yellow jumper"}, {"name": "sam", "look": "man, green jumper"}],
            "scenes": [{"beat": i, "place": ROAD, **s} for i, s in enumerate(scenes)],
        }
    )  # fmt: skip
    return form.to_board(filled.model_dump(), script)


def compiled(*scenes: dict[str, Any], script: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    return storyboard.compile_board(board(list(scenes), script), script=script, exact=True)["scenes"]


def who(scene: dict[str, Any], name: str) -> dict[str, Any]:
    return next(la for la in scene["layers"] if la.get("id") == name)


def in_car(name: str = "ada", on: str = "car") -> dict[str, Any]:
    return {"name": name, "pose": "sitting", "on": on}


@pytest.mark.parametrize(
    "act", [{"who": "ada", "does": "drive"}, {"who": "car", "does": "drive"}, {"who": "car", "does": "roll"}]
)
def test_she_and_the_car_go_together(act: dict[str, Any]) -> None:
    [sc] = compiled({"people": [in_car()], "things": [{"name": "car"}], "acts": [act]})
    assert [(a["action"], a.get("target")) for a in who(sc, "ada")["actions"]] == [("ride", "car")]
    assert not who(sc, "car").get("moves")


def test_two_in_one_car_and_the_drivers_seat() -> None:
    [sc] = compiled(
        {"people": [in_car(on="driver's seat"), in_car("sam", "passenger seat")], "things": [{"name": "car"}], "acts": [{"who": "ada", "does": "drive"}]}
    )  # fmt: skip
    assert all(who(sc, n)["actions"][0]["action"] == "ride" for n in ("ada", "sam"))
    assert [la["id"] for la in sc["layers"] if la["kind"] == "object"] == ["car"]


def test_parked_stays_parked_and_a_journey_goes_on() -> None:
    parked = {"place": "car park", "people": [in_car()], "things": [{"name": "car"}]}
    [sc] = compiled(parked)
    assert who(sc, "ada")["actions"][0]["action"] == "sit"
    drives = {"people": [in_car()], "things": [{"name": "car"}], "acts": [{"who": "ada", "does": "drive"}]}
    looks = {"people": [in_car()], "things": [{"name": "car"}], "acts": [{"at": 1, "who": "ada", "does": "look-up"}]}
    _, second = compiled(drives, looks)
    assert who(second, "ada")["actions"][0]["action"] == "ride"


def test_nobody_stands_outside_the_bus_they_are_on() -> None:
    [sc] = compiled({"people": [in_car(on="bus")], "things": [{"name": "bus"}], "acts": [{"who": "ada", "does": "drive"}]})
    assert [la["kind"] for la in sc["layers"]] == ["object"]
    assert who(sc, "bus")["moves"][0]["do"] == "drive"


def test_the_car_keeps_its_colour_and_loses_its_wheels() -> None:
    first = {"people": [in_car()], "things": [{"name": "car", "looks": "small round teal car"}], "acts": [{"who": "car", "does": "drive"}]}  # fmt: skip
    then = {**first, "things": [{"name": "car", "looks": "teal car body with no wheels, scraping along"}]}
    one, two = compiled(first, then)
    cars = [next(la for la in sc["layers"] if la["kind"] == "object") for sc in (one, two)]
    assert [c["thing"] for c in cars] == ["convertible", "bare-car"]
    assert cars[0]["colors"] == ["#2f9e8f"]
    assert {c["thing"] for c in cars} <= journeys.OPEN_TOP
    # Nobody is asked for a drawing that no one could sit in.
    special = propmaker.described(board([first, then])["draw"])
    document = {"scenes": [one, two]}
    propmaker.furnish(document, special=special, shelf=propmaker.Shelf())
    assert [c["thing"] for c in cars] == ["convertible", "bare-car"]


def test_a_rocket_is_bigger_than_its_crew_unless_it_is_a_toy() -> None:
    moon = {"place": "moon", "people": [{"name": "ada", "spot": "left"}], "things": [{"name": "rocket", "spot": "left"}]}
    [real] = compiled(moon)
    assert who(real, "rocket")["size"] > 1.3
    [toy] = compiled({**moon, "things": [{"name": "toy rocket"}]})
    assert (next(la for la in toy["layers"] if la["kind"] == "object").get("size") or 1) <= 1


def test_what_is_underfoot_is_ground_and_not_a_slab() -> None:
    _, road = places.where("country road: outdoors, grey tarmac between grassy fields, a hedge")
    assert road and road["ground"] == "road" and not road["indoor"] and "undrawn" not in road
    _, gate = places.where("cottage gate: low stone wall, grass verge, sunny blue sky")
    assert gate and gate["ground"] == "grass" and not gate["indoor"] and "wall" not in gate
    _, hall = places.where("courtroom: indoors, panelled walls, wooden floor")
    assert hall and hall["indoor"]


def test_a_car_door_is_not_a_front_door() -> None:
    assert staging.thing_name("car door") is None
    assert staging.thing_name("door") == "door"


@pytest.mark.parametrize(("driver", "action"), [("ada", "Ada drives, Sam points"), ("car", "Ada drives, Sam points"), ("ada", "Ada and Sam in the car")])  # fmt: skip
def test_a_scene_from_inside_the_car_is_left_to_the_inside_of_the_car(driver: str, action: str) -> None:
    [sc] = compiled(
        {"place": "car", "people": [in_car(on="driver's seat"), in_car("sam", "passenger seat")], "things": [{"name": "car"}], "acts": [{"who": driver, "does": "drive"}]},
        script=[{"setting": "in the car", "action": action}],
    )  # fmt: skip
    assert sc["background"]["world"] == "moving-car"
    assert not [la for la in sc["layers"] if la["kind"] == "object"]
    assert not any(a["action"] == "ride" for n in ("ada", "sam") for a in who(sc, n).get("actions") or [])


def test_a_car_seen_from_inside_that_is_stuck_stays_put() -> None:
    [sc] = compiled(
        {"place": "car", "people": [in_car(on="driver's seat")], "acts": [{"who": "ada", "does": "drive"}]},
        script=[{"setting": "in the car", "action": "The car won't start"}],
    )
    assert sc["background"]["world"] == "car"
    assert not any(a["action"] == "ride" for a in who(sc, "ada").get("actions") or [])
