"""What goes on in a picture besides people doing things: fires, smoke, crowds, piles, tools."""

from __future__ import annotations

from typing import Any

import pytest

from content_lab_factory.reels import casting, shorthand, staging, storyboard
from content_lab_factory.reels import design as art

LOOK = {"name": "riso", "palette": ["#f4ead2", "#e0743c", "#1d2233", "#2f6fa8"]}
CAST = [
    {"id": "nana", "look": "old woman, white bun, pink cardigan, brown skin"},
    {"id": "toaster", "thing": "toaster"},
]


def board(scenes: list[dict[str, Any]], cast: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    raw = {"direction": LOOK, "cast": cast or CAST, "scenes": scenes}
    return storyboard.compile_board(
        art.Board.model_validate(raw).model_dump(by_alias=True, exclude_none=True)
    )


def drawn(doc: dict[str, Any], *actions: str) -> list[dict[str, Any]]:
    specs = [
        {"role": "beat", "seconds": 3.0, "lines": [], "said": "", "action": a, "setting": "kitchen", "picture": a, "media": 0, "has_media": False}
        for a in actions
    ]  # fmt: skip
    looks = {"home": None, "chosen": None, "others": []}
    final, _ = art.police_design(doc, specs, media_count=0, kind="animation", looks=looks)
    return final["scenes"]


def layer(scene: dict[str, Any], name: str) -> dict[str, Any]:
    return next(la for la in scene["layers"] if la.get("id") == name)


def test_a_fire_burns_on_in_the_next_scene_until_it_is_put_out() -> None:
    doc = board(
        [
            {"beat": 0, "place": "kitchen", "here": ["counter @centre", "toaster on counter", "nana @left"], "acts": ["1 toaster burn"]},
            {"beat": 1, "same": True, "here": ["fire extinguisher @right"], "acts": ["0.8 nana spray > toaster using fire extinguisher"]},
            {"beat": 2, "same": True, "here": [], "acts": ["0 nana sigh"]},
        ]
    )  # fmt: skip
    first, second, third = drawn(doc, "", "", "")
    assert layer(first, "toaster")["fx"] == [{"at": 1.0, "do": "burn"}]
    burning, smoking = layer(second, "toaster")["fx"]
    assert (burning["at"], burning["do"], smoking["do"]) == (-1, "burn", "smoke")
    assert burning["at"] + burning["seconds"] == pytest.approx(1.7)
    assert [f["do"] for f in layer(third, "toaster")["fx"]] == ["smoke"]
    spray = next(a for a in layer(second, "nana")["actions"] if a["action"] == "spray")
    assert (spray["target"], spray["tool"]) == ("toaster", "fire-extinguisher")


def test_an_object_that_burns_does_too() -> None:
    doc = board(
        [
            {"beat": 0, "place": "office", "here": ["bin @right", "nana @left"], "acts": ["0 bin burn"]},
            {"beat": 1, "same": True, "here": [], "acts": ["1 nana pour > bin using mug"]},
        ]
    )  # fmt: skip
    _, second = drawn(doc, "", "")
    assert [m["do"] for m in layer(second, "bin")["moves"]] == ["burn", "smoke"]


def test_somebody_who_explodes_is_shocked_and_steams() -> None:
    doc = board([{"beat": 0, "place": "office", "here": ["nana"], "acts": ["1 nana explode"]}])
    (scene,) = drawn(doc, "")
    nana = layer(scene, "nana")
    assert [f["do"] for f in nana["fx"]] == ["steam"]
    assert any(a["at"] == 1 and a["action"] != "idle" for a in nana["actions"])


def test_steaming_is_a_job_with_something_to_steam_and_a_mood_without() -> None:
    assert staging.happening("steam", thing=False) == "steam"
    assert staging.happening("fumes", thing=False) == "steam"
    doc = board([{"beat": 0, "place": "cafe", "here": ["nana", "jug on table"], "acts": ["0 nana steam > jug"]}])  # fmt: skip
    assert "fx" not in layer(doc["scenes"][0], "nana")


def test_a_crowd_at_the_side_leaves_the_middle_free() -> None:
    doc = board([{"beat": 0, "place": "kitchen", "here": ["three men in hard hats @far-left", "nana @right"], "acts": ["1 men cheer"]}])  # fmt: skip
    men = [la for la in doc["scenes"][0]["layers"] if str(la.get("id")).startswith("man-")]
    assert [m["id"] for m in men] == ["man-1", "man-2", "man-3"]
    middles = [m["x"] + m["w"] / 2 for m in men]
    assert max(middles) < 420
    assert all(any(a["action"] == "cheer" for a in m["actions"]) for m in men)
    assert all(m["accessory"] == "hard-hat" for m in men)


def test_twelve_notes_are_one_pile_and_a_stack_of_books_is_a_stack() -> None:
    papers = shorthand.there("pile of 20 papers on desk")
    assert (papers["many"], papers["where"]) == (20, "desk")
    assert "many" not in shorthand.there("stack of books on desk")


@pytest.mark.parametrize(
    ("text", "things"),
    [
        ("The shelf falls quiet", ["shelf"]),
        ("Light falls on the shelf", ["shelf"]),
        ("She stands by the falls", ["waterfall"]),
        ("He sinks into the sofa", ["sofa"]),
        ("She walks to the sink", ["sink"]),
        ("She grabs it and sprays the toaster", ["toaster"]),
        ("He boxes up the plates", ["plate"]),
        ("Shelves with boxes on them", ["bookshelf", "box"]),
        ("The cat ducks under the desk", ["desk"]),
        ("He holds a hammer and a saw", ["hammer", "saw"]),
    ],
)
def test_what_people_do_is_not_a_thing_in_the_room(text: str, things: list[str]) -> None:
    assert [name for _, name in staging.things_in(text)] == things


def test_what_the_script_says_is_done_by_whoever_it_means() -> None:
    # The toaster leads the reel, but she is the one who picks up the extinguisher.
    doc = board(
        [
            {
                "beat": 0,
                "place": "kitchen",
                "here": ["counter @centre", "toaster on counter", "nana @left"],
                "acts": ["0 toaster cough", "1 toaster cry"],
            }
        ]
    )
    (scene,) = drawn(doc, "The toaster coughs. She grabs the fire extinguisher")
    did = {la["id"]: {a["action"] for a in la["actions"]} for la in scene["layers"] if la["kind"] == "character"}  # fmt: skip
    assert "pick-up" in did["nana"]
    assert "pick-up" not in did["toaster"]


def test_a_directors_grab_is_the_scripts_pick_up() -> None:
    doc = board([{"beat": 0, "place": "kitchen", "here": ["nana @left", "mug on table"], "acts": ["0.8 nana grab > mug", "2 nana cheer"]}])  # fmt: skip
    (scene,) = drawn(doc, "She grabs the mug and cheers")
    grabs = [a for a in layer(scene, "nana")["actions"] if a["action"] in ("pick-up", "take")]
    assert len(grabs) == 1


@pytest.mark.parametrize(
    ("look", "outfit", "accessory"),
    [
        ("a firefighter", "hi-vis", "helmet"),
        ("burglar, short", "stripes", "eye-mask"),
        ("men in lab coats and glasses", "lab-coat", "glasses"),
        ("a woman in a dressing gown", "robe", None),
    ],
)
def test_clothes_come_from_the_words(look: str, outfit: str, accessory: str | None) -> None:
    got = casting.dress({"id": "x", "look": look})
    assert got.get("outfit") == outfit
    assert got.get("accessory") == accessory
