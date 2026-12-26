"""An animation reel is planned as a storyboard: a cast, and who does what to which thing."""

from __future__ import annotations

from typing import Any

from content_lab_factory.reels import ambience, staging, storyboard
from content_lab_factory.reels import design as art

DIRECTION = {
    "name": "x",
    "palette": ["#f4efe6", "#ff8a5b", "#23395b", "#59c3c3", "#ffd166", "#ef476f"],
}


def beat(action: str, setting: str = "", said: str = "", seconds: float = 4.0) -> dict[str, Any]:
    return {
        "role": "scene",
        "seconds": seconds,
        "lines": [],
        "said": said,
        "action": action,
        "setting": setting,
        "picture": action,
        "media": 0,
        "has_media": False,
    }


def film(
    cast: list[dict[str, Any]], scenes: list[dict[str, Any]], beats: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[str]]:
    board = art.Board.model_validate({"direction": DIRECTION, "cast": cast, "scenes": scenes})
    doc = storyboard.compile_board(board.model_dump(by_alias=True, exclude_none=True))
    looks = {"home": None, "chosen": None, "others": []}
    design, notes = art.police_design(
        doc, beats, media_count=0, kind="animation", subject="", looks=looks
    )
    return design["scenes"], notes


def layers(scene: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [la for la in scene["layers"] if la["kind"] == kind]


def test_the_note_carries_its_words_and_is_what_gets_pressed() -> None:
    scenes, _ = film(
        [{"id": "ada", "hair": "ponytail", "top_color": "#ff8a5b"}],
        [
            {
                "beat": 0,
                "place": "office",
                "time": "night",
                "people": [{"id": "ada", "at": "left"}],
                "things": [
                    {"id": "note", "thing": "sticky-note", "where": "wall", "at": "centre",
                     "size": 2, "says": "DOG WALKER APP"},
                    {"id": "rest", "thing": "sticky-note", "where": "wall", "many": 46},
                ],
                "acts": [{"at": 1, "who": "ada", "do": "press", "target": "note"}],
            }
        ],
        [beat("presses the note back on", "her office at night")],
    )  # fmt: skip
    note, rest = layers(scenes[0], "object")[:2]
    assert note["says"] == "DOG WALKER APP" and rest["many"] == 46
    press = next(a for a in layers(scenes[0], "character")[0]["actions"] if a["action"] == "press")
    assert press["target"] == "note"


def test_someone_looks_the_same_in_every_scene() -> None:
    ada = {"id": "ada", "hair": "afro", "skin": "#6b4226", "top_color": "#59c3c3", "outfit": "suit"}
    scenes, _ = film(
        [ada],
        [{"beat": i, "place": p, "people": [{"id": "ada"}]} for i, p in enumerate(["cafe", "bus"])],
        [beat("waits", "a cafe"), beat("waits", "a bus")],
    )
    first, second = (layers(s, "character")[0] for s in scenes)
    for part in ("hair", "skin", "top_color", "bottom_color", "outfit"):
        assert first[part] == second[part]
    assert first["hair"] == "afro" and first["outfit"] == "suit"


def test_animals_in_the_cast_keep_their_species_and_act_on_things() -> None:
    scenes, notes = film(
        [{"id": "rex", "species": "corgi"}],
        [
            {
                "beat": 0,
                "place": "park",
                "people": [{"id": "rex", "at": "left"}],
                "things": [{"id": "ball", "thing": "ball", "at": "right"}],
                "acts": [{"at": 0.5, "who": "rex", "do": "fetch", "target": "ball"}],
            }
        ],
        [beat("the corgi fetches a ball", "the park")],
    )
    pets = layers(scenes[0], "animal")
    assert [p["species"] for p in pets] == ["corgi"]
    assert any(a.get("target") == "ball" for a in pets[0]["actions"])
    assert not layers(scenes[0], "character"), notes


def test_an_animal_the_script_names_is_drawn_even_when_the_board_forgets() -> None:
    scenes, _ = film(
        [{"id": "sam"}],
        [{"beat": 0, "place": "park", "people": [{"id": "sam"}]}],
        [beat("Sam meets a goose by the pond", "the park")],
    )
    assert "goose" in [p["species"] for p in layers(scenes[0], "animal")]


def test_what_is_broken_is_drawn_broken() -> None:
    scenes, _ = film(
        [{"id": "sam"}],
        [
            {
                "beat": 0,
                "place": "kitchen",
                "people": [{"id": "sam"}],
                "things": [{"id": "m", "thing": "broken-mug", "where": "floor"}],
            }
        ],
        [beat("Sam stares at the broken mug", "kitchen")],
    )
    assert [o["thing"] for o in layers(scenes[0], "object")] == ["broken-mug"]


def test_a_thing_nobody_has_drawn_before_is_still_shown_by_name() -> None:
    scenes, _ = film(
        [{"id": "sam"}],
        [
            {
                "beat": 0,
                "place": "kitchen",
                "people": [{"id": "sam"}],
                "things": [{"id": "z", "thing": "flux capacitor", "at": "right"}],
            }
        ],
        [beat("Sam unwraps a flux capacitor", "kitchen")],
    )
    names = [str(o.get("thing")) + str(o.get("says") or "") for o in layers(scenes[0], "object")]
    assert any("flux" in n for n in names)


def test_costumes_and_everyday_words_for_them() -> None:
    scenes, _ = film(
        [
            {"id": "a", "outfit": "spacesuit", "accessory": "helmet"},
            {"id": "b", "outfit": "superhero", "accessory": "cape"},
        ],
        [{"beat": 0, "place": "space", "people": [{"id": "a"}, {"id": "b"}]}],
        [beat("two heroes meet on the moon", "the moon")],
    )
    one, two = layers(scenes[0], "character")
    assert (one["outfit"], one["accessory"]) == ("spacesuit", "helmet")
    assert (two["outfit"], two["accessory"]) == ("superhero", "cape")


def test_the_catalogue_offers_what_can_really_be_drawn() -> None:
    text = art.design_prompt(
        script={"returning": "RETURNING: Nova"},
        scenes=[beat("waves")],
        kind="animation",
        seed={"movement": "", "layout": "", "motion": ""},
        recent_looks=[],
        page=None,
    )
    for word in ("goose", "spacesuit", "note", "underwater", "facepalm", "RETURNING: Nova"):
        assert word in text


def test_what_the_scene_says_is_drawn() -> None:
    scenes, _ = film(
        [{"id": "ada"}],
        [
            {
                "beat": 0,
                "place": "office",
                "people": [{"id": "ada", "at": "left"}],
                "things": [
                    {"id": "note", "thing": "sticky-note", "where": "wall", "says": "DOG APP"},
                    {"id": "rest", "thing": "sticky-note", "where": "wall", "many": 12},
                ],
                "acts": [{"at": 0, "who": "ada", "do": "peel", "target": "note", "feeling": "sad"}],
            }
        ],
        [beat("peels the note", "office")],
    )
    seen = scenes[0]["layers"]
    ada = next(la for la in seen if la["kind"] == "character")
    assert any(a["action"] == "peel" and a["expression"] == "sad" for a in ada["actions"])
    assert any(la.get("says") == "DOG APP" for la in seen)


def test_a_move_by_any_other_name_is_still_made() -> None:
    names = {"grab": "pick-up", "grabbing": "pick-up", "punches": "punch", "shoves": "push", "kiss": "kiss",
             "stare": "look-down", "smiles": "laugh", "run-away": "run", "wave": "wave"}  # fmt: skip
    for said, does in names.items():
        assert staging.action_name(said) == does
    assert staging.action_name("retrieve", animal=True) == "fetch"
    assert staging.action_name("race", animal=True) == "run"
    assert staging.action_name("barks", animal=True) == "speak"
    assert staging.action_name("photosynthesise") is None
    # Every stand-in is something that can really be drawn.
    assert set(staging._ALSO_DOES.values()) <= set(staging.ACTIONS)
    assert set(staging._BEAST_ALSO_DOES.values()) <= set(staging.CREATURE_ACTIONS)


def test_animals_people_and_furniture_are_not_mistaken_for_each_other() -> None:
    assert [c for *_, c in staging.creatures_in("a computer mouse on the desk")] == []
    assert "dog" in [c for *_, c in staging.creatures_in("her dog barks")]
    assert staging.creature_name("goose") == "goose"
    assert staging.thing_name("post-it") == staging.thing_name("sticky-note")


def test_every_place_that_makes_a_sound_has_one() -> None:
    silent = {
        p for p in staging.PLACES if p not in ambience.WORLD_AIR and p not in ambience._ROOM_AIR
    }
    # Nothing to hear in space, and rooms that could be anywhere stay quiet.
    # (somewhere = a place put together, which sounds like what it is made of: test_places.py).
    assert silent <= {"space", "studio", "boardroom", "bathroom", "hospital", "workshop", "garage", "somewhere"}  # fmt: skip


def test_somebody_can_talk_straight_to_whoever_is_watching() -> None:
    scenes, _ = film(
        [{"id": "ada", "hair": "bob"}],
        [
            {
                "beat": 0,
                "place": "kitchen",
                "people": [{"id": "ada", "at": "centre"}],
                "acts": [{"at": 0, "who": "ada", "do": "talk", "target": "the viewer"}],
            }
        ],
        [beat("tells us what went wrong", "her kitchen", "I burned it. Twice.")],
    )
    said = layers(scenes[0], "character")[0]["actions"][0]
    assert (said["action"], said["target"]) == ("talk", "camera")
    assert not layers(scenes[0], "object") or all(
        o["thing"] != "camera" for o in layers(scenes[0], "object")
    )


def test_an_animal_is_handed_things_carries_them_and_puts_them_down() -> None:
    cast = [{"id": "rex", "species": "dog"}, {"id": "ana"}]
    scenes, _ = film(
        cast,
        [
            {
                "beat": 0,
                "place": "living-room",
                "people": [{"id": "ana", "at": "left"}],
                "animals": [{"id": "rex", "at": "right", "holding": "tennis ball"}],
                "acts": [{"at": 0.4, "who": "rex", "do": "bring", "target": "ana"}],
            }
        ],
        [beat("The dog brings the woman a tennis ball.", "living room, day")],
    )
    rex = next(la for la in scenes[0]["layers"] if la["kind"] == "animal")
    assert rex["prop"] == "tennis-ball"
    assert [a["action"] for a in rex["actions"]] == ["carry"]
    # In its mouth already: not drawn a second time on a table.
    assert not [la for la in scenes[0]["layers"] if la["kind"] == "object"]


def test_a_fish_is_dinner_unless_it_is_swimming() -> None:
    assert not staging.creatures_in("a cat walks along carrying a fish")[1:]
    assert staging.creature_events("the cat steals the fish") == {"cat": [("take", "fish")]}
    assert [c for *_, c in staging.creatures_in("a fish swims past")] == ["fish"]
    assert [c for *_, c in staging.creatures_in("deep under the sea, a fish")] == ["fish"]

    def kinds(place: str, **more: Any) -> list[str]:
        board = {"scenes": [{"beat": 0, "place": place, "things": [{"thing": "fish", **more}]}]}
        return [la["kind"] for la in storyboard.compile_board(board)["scenes"][0]["layers"]]

    # The table it lies on comes with it.
    assert kinds("kitchen", where="table") == ["object", "object"]
    assert kinds("underwater") == ["animal"]


def _opening(acts: list[dict[str, Any]], shots: list[dict[str, Any]] | None, **more: Any) -> Any:
    ada = {"id": "ada", "hair": "afro", "top_color": "#59c3c3"}
    scene = {"beat": 0, "place": "kitchen", "people": [{"id": "ada", "at": "left"}],
             "things": [{"id": "toast", "thing": "toast", "where": "table", "at": "right"},
                        {"id": "table", "thing": "table", "where": "floor", "at": "right"}],
             "acts": acts, "shots": shots or [], **more}  # fmt: skip
    after = {**scene, "beat": 1}
    scenes, _ = film(
        [ada], [scene, after], [beat("looks at the toast", "kitchen")] * 2
    )  # fmt: skip
    return scenes


def test_a_reel_opens_close_and_moves_on_quickly() -> None:
    acts = [{"at": 0, "who": "ada", "do": "read", "target": "toast"}]
    first, second = _opening(acts, [{"at": 0, "size": "wide", "on": "ada"}, {"at": 2.6, "size": "close", "on": "ada"}])  # fmt: skip
    assert first["opening"] and "opening" not in second
    assert first["shots"][0]["size"] == "medium" and first["shots"][1]["at"] <= 1.6
    assert first["cuts"] == [q["at"] for q in first["shots"][1:]]
    # Only the opening: later scenes may take their time to show the place.
    assert second["shots"][0]["size"] == "wide" and second["shots"][1]["at"] == 2.6


def test_an_opening_that_needs_the_whole_body_keeps_it() -> None:
    first, _ = _opening([{"at": 0, "who": "ada", "do": "dance"}], [{"at": 0, "size": "full", "on": "ada"}])  # fmt: skip
    assert first["shots"][0]["size"] == "full"


def test_an_opening_starts_with_the_doing_not_the_waiting() -> None:
    idle = {"at": 0, "who": "ada", "do": "idle"}
    first, second = _opening([idle, {"at": 1, "who": "ada", "do": "pick-up", "target": "toast"}], None)  # fmt: skip
    starts = [layers(s, "character")[0]["actions"][0] for s in (first, second)]
    assert (starts[0]["action"], starts[0]["at"]) == ("pick-up", 0)
    assert starts[1]["action"] == "idle"
    # A reaction still waits for the words that cause it.
    first, _ = _opening([idle, {"at": 1, "who": "ada", "do": "shock"}], None)
    assert layers(first, "character")[0]["actions"][0]["action"] == "idle"


def _reel_58(told: str = "ada presses the button on the laptop", **scene):
    """The kind of board that made REEL_0058 impossible to follow."""

    board = art.Board.model_validate(
        {
            "direction": DIRECTION,
            "cast": [{"id": "ada"}, {"id": "ben"}, {"id": "dee"}],
            "scenes": [{"beat": 0, "place": "office", **scene}],
        }
    )
    script = [beat(told, "office")]
    doc = storyboard.compile_board(board.model_dump(by_alias=True, exclude_none=True), script=script)
    return doc["scenes"][0]["layers"]


def _named(layers):
    return {la.get("id") or la.get("thing") for la in layers}


def test_people_with_nothing_to_do_are_not_left_standing_about() -> None:
    here = [{"id": n} for n in ("ada", "ben", "dee")] + [{"id": "laptop", "name": "laptop"}]
    press = [{"at": 0, "who": "ada", "do": "press", "target": "laptop"}]
    seen = _named(_reel_58(here=here, acts=press))
    assert {"ada", "laptop"} <= seen and len({"ben", "dee"} & seen) == 1
    # Said to be there, so they are there.
    assert {"ada", "ben", "dee"} <= _named(_reel_58(here=here, acts=press, told="the crew watch ada"))


def test_the_ground_is_not_a_thing() -> None:
    here = [{"id": "ada"}, {"name": "wet sand"}, {"name": "low sea far left"}, {"name": "laptop"}]
    seen = " ".join(str(la.get("thing")) for la in _reel_58(here=here))
    assert "sand" not in seen and "sea" not in seen and "laptop" in seen


def test_a_button_that_is_knocked_about_has_no_face() -> None:
    here = [{"id": "ada"}, {"id": "red-button", "name": "red-button"}]
    acts = [{"at": 0, "who": "red-button", "do": "swing", "feeling": "surprised"}]
    button = next(la for la in _reel_58(here=here, acts=acts) if la.get("id") == "red-button")
    assert button["kind"] == "object"
    acts = [{"at": 0, "who": "red-button", "do": "talk"}]
    button = next(la for la in _reel_58(here=here, acts=acts) if la.get("id") == "red-button")
    assert button["kind"] == "character"


def test_a_glowing_screen_is_not_a_girl() -> None:
    here = [{"id": "ada"}, {"id": "screen-glowing", "pose": "stand"}]
    assert not any(
        la.get("id") == "screen-glowing" and la["kind"] == "character" for la in _reel_58(here=here)
    )


def test_a_homemade_bridge_stands_on_the_ground() -> None:
    from content_lab_factory.reels import propmaker

    art = {"svg": "<svg/>", "w": 10, "h": 10, "sits": "float"}
    assert "sits" not in propmaker._drawn(art, "rope bridge")
    assert propmaker._drawn(art, "paper kite")["sits"] == "float"
