"""An animation reel shows what its script says happens (REEL_0040 did not)."""

from __future__ import annotations

from typing import Any

import pytest

from content_lab_factory.reels import captions, staging
from content_lab_factory.reels.design import design_prompt, police_design

PERSON = {
    "kind": "character", "x": 330, "y": 880, "w": 420, "h": 820, "hair": "short",
    "top_color": "#7fd1c7", "actions": [{"at": 0, "action": "clap"}],
}  # fmt: skip


def beat(action: str, setting: str = "the office", said: str = "", seconds: float = 4.0) -> dict:
    return {
        "role": "scene", "seconds": seconds, "lines": ["one line"], "said": said, "media": 0,
        "picture": action, "action": action, "setting": setting,
    }  # fmt: skip


def scene(i: int, **changes: Any) -> dict[str, Any]:
    return {
        "beat": i,
        "background": {"kind": "world", "world": "office"},
        "layers": [
            {**PERSON},
            {"kind": "text", "text": "one line", "x": 90, "y": 300, "size": 100},
        ],
        **changes,
    }


def police(scenes: list[dict], beats: list[dict]) -> tuple[dict[str, Any], list[str]]:
    return police_design(
        {"direction": {"name": "x", "palette": ["#fff6e0", "#e8d8b0", "#222222", "#e8590c"]},
         "scenes": scenes},
        beats, media_count=0, kind="animation",
    )  # fmt: skip


def people(sc: dict[str, Any]) -> list[dict[str, Any]]:
    return [la for la in sc["layers"] if la["kind"] == "character"]


def acts(layer: dict[str, Any]) -> list[str]:
    return [a["action"] for a in layer["actions"]]


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("founder raising arms at a launch, shaking hands, high five",
         ["cheer", "handshake", "high-five"]),
        ("She types, then falls asleep", ["type", "sleep"]),
        ("nobody claps and he never waves at her", []),
        ("the cat sleeps while the crowd cheers", []),
        ("waves roll in; a tap is running", []),
    ],
)  # fmt: skip
def test_reads_gestures_from_the_written_action(text: str, want: list[str]) -> None:
    assert staging.gestures(text) == want


def test_reads_time_and_place() -> None:
    assert staging.time_of_day("same room, 5am, window turns pale") == "dawn"
    assert staging.time_of_day("cramped room, 2am") == "night"
    assert staging.time_of_day("a desk") is None
    assert staging.named_place("the park at noon") == "park"
    assert staging.named_place("from the kitchen to the street") is None


def test_missing_handshake_and_high_five_are_drawn_by_two_people() -> None:
    design, notes = police([scene(0)], [beat("raising arms at a launch, shaking hands, high five")])
    left, right = people(design["scenes"][0])
    assert acts(left) == acts(right) == ["cheer", "handshake", "high-five"]
    assert [a["at"] for a in left["actions"]] == [a["at"] for a in right["actions"]]
    assert (left["facing"], right["facing"]) == ("right", "left")
    # Side by side; the drawing walks them in to where the hands meet (toon/rehearse.ts).
    assert right["x"] > left["x"]
    assert left["top_color"] != right["top_color"]
    assert any("added the second person" in n for n in notes)


def test_a_scene_that_already_shows_its_action_is_left_alone() -> None:
    mine = {**PERSON, "actions": [{"at": 0, "action": "cheer"}, {"at": 1.7, "action": "laugh"}]}
    design, notes = police([scene(0, layers=[mine])], [beat("cheering at the news")])
    assert people(design["scenes"][0])[0]["actions"][1]["at"] == 1.7
    assert not any("from the script" in n for n in notes)


def test_dawn_reaches_the_window_and_the_colours() -> None:
    design, _ = police([scene(0)], [beat("founder keeps typing", "same room, 5am")])
    bg = design["scenes"][0]["background"]
    assert bg["time"] == "dawn"
    assert bg["front"] == "desk" and bg["front_y"] > 1200


def test_the_script_place_wins() -> None:
    design, _ = police([scene(0)], [beat("walks home", "a wet street at night")])
    assert design["scenes"][0]["background"]["world"] == "street"


def test_captions_stay_off_faces_and_bodies() -> None:
    words = {"kind": "text", "y": 300, "max_h": 300}
    layer = captions.layer_for("you see the high five", 3, [words, PERSON], [])
    assert layer is not None
    # Above the head (which starts about 100 px into the figure), below the words.
    assert 600 <= layer["y"] <= 880 + 100 - captions.ONE_ROW_H


def test_the_designer_is_told_what_must_be_seen() -> None:
    prompt = design_prompt(
        script={}, scenes=[beat("they high five at dawn") | {"who": ["mia", "tom"]}], kind="animation",
        seed={"movement": "", "layout": "", "motion": ""}, recent_looks=[], page=None,
    )  # fmt: skip
    # The script's own words and who is in it; guesses from single words are no longer added.
    assert "they high five at dawn" in prompt and "who is in it: mia, tom" in prompt
    assert "MUST BE SEEN" not in prompt


@pytest.mark.parametrize("facing", ["right", "left"])
def test_someone_who_walks_up_shakes_hands_on_the_same_beat(facing: str) -> None:
    lead = {**PERSON, "facing": facing, "delay": 1.0, "actions": [
        {"at": 0, "action": "walk"}, {"at": 3, "action": "handshake"},
    ]}  # fmt: skip
    design, _ = police([scene(0, layers=[lead])], [beat("walks over and shakes hands")])
    pair = people(design["scenes"][0])
    walker = next(p for p in pair if "walk" in acts(p))
    other = next(p for p in pair if p is not walker)
    assert (walker["x"] < other["x"]) == (facing == "right")
    assert walker["facing"] != other["facing"]
    assert not walker.get("delay") and not other.get("delay")
    shake = [next(a["at"] for a in p["actions"] if a["action"] == "handshake") for p in pair]
    assert shake[0] == shake[1]


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("The dog fetches a shoe.", {"dog": [("fetch", "shoe")]}),
        ("A seagull grabs the chips and flies away.", {"seagull": [("take", "fries"), ("fly", None)]}),
        ("The dog drops a ball at the man's feet.", {"dog": [("drop", "ball")]}),
        # Nothing it could have in its mouth.
        ("The dog takes the bus.", {"dog": []}),
    ],
)  # fmt: skip
def test_what_an_animal_does_with_a_thing(
    text: str, want: dict[str, list[tuple[str, str]]]
) -> None:
    assert staging.creature_events(text) == want


def test_words_that_only_sound_like_things_are_not_drawn() -> None:
    assert (
        staging.things_in("She takes the lead, a fan of the orange dress, and sticks to it") == []
    )


def test_what_is_written_on_a_thing_is_not_drawn() -> None:
    """REEL_0058: a button labelled SHIP put an ocean liner in the scene, a gust that "swings the
    bridge" a playground swing."""

    def things(action: str) -> list[str]:
        return [str(t) for t in staging.wanted({"action": action, "setting": "a desk"})["things"]]

    assert not any("ship" in t for t in things("she presses a button labelled SHIP"))
    assert not any("ship" in t for t in things("she presses the 'ship' button"))
    assert any("ship" in t for t in things("a ship sails past the window"))
    assert not any("swing" in t for t in things("a gust swings the bridge"))
    assert any("swing" in t for t in things("a girl sits on a swing"))


def test_buttons_of_an_app_are_on_its_screen() -> None:
    def things(action: str) -> list[str]:
        return staging.wanted({"action": action, "setting": ""})["things"]

    assert "red-button" not in things("every button in the app is on the left of his phone")
    assert "red-button" in things("she slams the button on the wall")


def test_hugging_a_phone_brings_nobody_else() -> None:
    leo = {"kind": "character", "id": "leo", "x": 120, "actions": [{"at": 0, "action": "hug", "target": "phone"}]}
    maya = {"kind": "character", "id": "maya", "x": 120, "actions": [{"at": 0, "action": "wave"}]}
    phone = {"kind": "object", "id": "phone", "thing": "phone", "place": "hand-of-leo", "x": 540}
    raw = [{"beat": 0, "layers": [maya]}, {"beat": 1, "layers": [phone, leo]}]
    spec = [{"action": "maya waves"}, {"action": "leo hugs his phone"}]
    staging.stage(raw, spec, ["#ffffff"], [])
    assert [la["id"] for la in raw[1]["layers"]] == ["phone", "leo"]
