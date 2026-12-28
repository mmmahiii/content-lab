"""A scene plan filled in box by box becomes the storyboard it describes (reels/form.py)."""

from __future__ import annotations

import json
from typing import Any

from content_lab_factory.reels import design, form, intent, propmaker, storyboard

DIRECTION = {"name": "Night In", "palette": ["#20243a", "#efe6d2", "#141414", "#e0533d", "#3f8f7a", "#f2c14e"]}  # fmt: skip


def plan(*scenes: dict[str, Any], cast: list[dict[str, Any]] | None = None, title: str = "") -> dict[str, Any]:  # fmt: skip
    """A whole answer, the way a model gives it."""

    return {
        "direction": DIRECTION,
        "cast": cast
        or [{"name": "her", "look": "woman, long hair"}, {"name": "him", "look": "man"}],
        "title": title,
        "scenes": [
            {"beat": i, "place": "living-room", "time": "night"} | sc for i, sc in enumerate(scenes)
        ],
    }


def to_board(answer: dict[str, Any], script: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return form.to_board(form.Form.model_validate(answer).model_dump(), script)


def drawn(answer: dict[str, Any]) -> list[dict[str, Any]]:
    return storyboard.compile_board(to_board(answer), exact=True)["scenes"]


def one(scene: dict[str, Any], who: str) -> dict[str, Any]:
    return next(la for la in scene["layers"] if la.get("id") == who)


def sofa(*people: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {"people": list(people), "things": [{"name": "sofa"}]} | more


def test_every_box_is_asked_for_and_a_sloppy_answer_is_still_read() -> None:
    schema = form.Form.model_json_schema()
    for box in ("Somebody", "Something", "Deed", "Look", "FormScene"):
        node = schema["$defs"][box]
        assert set(node["required"]) == set(node["properties"])
    assert "facepalm" in json.dumps(schema)
    got = form.Form.model_validate(plan({"people": [{"name": "her", "spot": "middle", "pose": "curled up", "holding": None}]}))  # fmt: skip
    her = got.scenes[0].people[0]
    assert (her.spot, her.pose, her.holding) == ("centre", "lying", "")


def test_somebody_in_a_duvet_wears_it_and_the_bed_they_took_it_from_is_bare() -> None:
    a, b = drawn(
        plan(
            {
                "place": "bedroom",
                "people": [{"name": "her", "on": "bed", "pose": "sitting"}],
                "things": [{"name": "bed"}],
            },
            sofa(
                {
                    "name": "him",
                    "on": "sofa",
                    "pose": "sitting",
                    "wrapped_in": "duvet",
                    "asleep": True,
                }
            ),
        )
    )
    assert one(a, "bed")["thing"] == "bare-bed"
    assert one(b, "him")["wrap"] == form.DUVET
    assert not any(la.get("thing") == "duvet" for la in b["layers"])


def test_two_people_on_one_sofa_sit_whatever_the_plan_calls_it() -> None:
    both = [{"name": n, "on": "sofa", "pose": "lying", "spot": s, "wrapped_in": "duvet"} for n, s in (("her", "left"), ("him", "right"))]  # fmt: skip
    [sc] = drawn(plan(sofa(*both)))
    assert [one(sc, n)["actions"][0]["action"] for n in ("her", "him")] == ["sit", "sit"]


def test_whoever_walks_out_leaves_the_picture_and_nobody_looks_away() -> None:
    answer = plan(
        {
            "people": [{"name": "her", "spot": "left"}, {"name": "him", "spot": "far-right"}],
            "things": [{"name": "stairs", "spot": "far-right"}],
            "acts": [{"at": 0.5, "who": "him", "does": "walk", "to": "stairs"}],
            "shots": [
                {"at": 0, "size": "full", "on": "all"},
                {"at": 1.6, "size": "close", "on": "her"},
            ],
        }
    )
    [sc] = drawn(answer)
    assert one(sc, "him")["actions"][-1]["to"] > 1080
    assert to_board(answer)["scenes"][0]["shots"][1]["at"] == 2.7
    # And the stranger who judges the pictures gets one of him going.
    design = {"scenes": [sc | {"seconds": 5.0, "cuts": [2.7]}]}
    assert 30 in intent.marks(design, 30, 150)


def test_a_thing_that_looks_different_later_is_a_thing_of_its_own() -> None:
    pan = {"name": "pan", "looks": "pan of raw onions"}
    got = to_board(plan({"things": [pan]}, {"things": [pan | {"looks": "pan of burnt onions"}]}, {"things": [{"name": "pan"}]}))  # fmt: skip
    assert [sc["here"][0]["name"] for sc in got["scenes"]] == ["pan", "pan-2", "pan-2"]
    assert got["draw"] == ["pan: pan of raw onions", "pan-2: pan of burnt onions"]


def test_a_thing_that_breaks_later_is_whole_until_then() -> None:
    laptop = {"name": "laptop"}
    got = to_board(plan({"things": [laptop]}, {"things": [laptop | {"looks": "laptop with a cracked screen"}]}, {"things": [laptop]}))  # fmt: skip
    assert [sc["here"][0]["name"] for sc in got["scenes"]] == ["laptop", "laptop-2", "laptop-2"]
    assert got["draw"] == ["laptop-2: laptop with a cracked screen"]


def test_food_in_a_pan_somebody_carries_is_part_of_the_pan() -> None:
    got = to_board(
        plan(
            {
                "people": [{"name": "her", "holding": "frying pan"}],
                "things": [
                    {"name": "black garlic", "on": "frying pan", "looks": "burnt garlic"},
                    {"name": "bin"},
                ],
            }
        )
    )
    assert got["draw"] == ["frying-pan: frying pan with burnt garlic"]
    assert not any("garlic" in it["name"] for it in got["scenes"][0]["here"])


def test_marks_already_written_on_a_thing_do_not_make_it_a_new_drawing() -> None:
    got = to_board(plan({"things": [{"name": "fridge", "says": "IIII", "looks": "white door with four tally marks"}]}))  # fmt: skip
    assert got["draw"] == []
    assert got["scenes"][0]["here"][0]["says"] == "IIII"


def test_the_bath_keeps_whoever_sits_in_it_and_nobody_baths_dressed() -> None:
    in_it = {"name": "him", "on": "bath", "pose": "sitting"}
    a, b = drawn(
        plan(
            {
                "place": "bathroom",
                "people": [in_it],
                "things": [{"name": "bath", "looks": "full of bubbles"}],
            },
            {
                "place": "bathroom",
                "people": [{"name": "her", "spot": "left"}],
                "things": [{"name": "bath"}],
            },
        )
    )
    assert one(a, "bath")["thing"] == "bath"  # still the one there is room in
    assert one(b, "him") and one(a, "him")["outfit"] == "tank"


def test_writing_brings_its_own_pen() -> None:
    [sc] = drawn(
        plan(
            {
                "people": [{"name": "her", "holding": "marker"}],
                "things": [{"name": "fridge", "says": "I"}],
                "acts": [{"at": 0.5, "who": "her", "does": "write", "to": "fridge"}],
            }
        )
    )
    assert not one(sc, "her").get("prop") and not any(la.get("thing") == "marker" for la in sc["layers"])  # fmt: skip


def test_people_the_script_does_not_have_in_a_scene_stay_out_of_it() -> None:
    script = [{"who": ["her"], "action": "She sits alone.", "talk": []}]
    got = to_board(plan({"people": [{"name": "her"}, {"name": "him"}]}), script)
    assert [it["name"] for it in got["scenes"][0]["here"]] == ["her"]


def test_the_same_room_carries_on_with_everybody_said_again() -> None:
    a, b = to_board(plan({"people": [{"name": "her"}]}, {"people": [{"name": "her"}, {"name": "him"}]}))["scenes"]  # fmt: skip
    assert not a.get("same") and b["same"] and b["gone"] == ["her"]
    assert [it["name"] for it in b["here"]] == ["her", "him"]


def test_the_title_is_on_the_first_picture_only() -> None:
    a, b = drawn(plan({"people": [{"name": "her"}]}, {"people": [{"name": "her"}]}, title="Who took the duvet?"))  # fmt: skip
    assert [la["text"] for la in a["layers"] if la["kind"] == "text"] == ["WHO TOOK THE DUVET?"]
    assert not [la for la in b["layers"] if la["kind"] == "text"]


def test_somebody_left_off_the_cast_list_is_still_a_person() -> None:
    [sc] = drawn(plan({"people": [{"name": "nan"}]}))
    assert one(sc, "nan")["kind"] == "character"


def test_inside_a_car_people_sit_in_its_seats_and_whoever_stands_is_at_the_window() -> None:
    [scene] = to_board(
        plan(
            {
                "place": "car",
                "people": [
                    {"name": "her", "spot": "right", "pose": "sitting", "on": "driver seat"},
                    {"name": "him", "spot": "left", "pose": "standing"},
                ],
                "things": [
                    {"name": "driver seat"},
                    {"name": "car door"},
                    {"name": "laptop", "on": "steering wheel"},
                ],
            }
        )
    )["scenes"]
    here = {it["id"]: it for it in scene["here"]}
    assert set(here) == {"her", "him"}  # the car has its own seats and doors
    assert here["her"]["at"] == "left" and here["her"]["holding"] == "laptop"
    assert float(here["him"]["at"]) > 900


def test_a_dog_said_to_be_lying_down_lies_down_and_people_kneel_to_it() -> None:
    cast = [{"name": "him", "look": "man"}, {"name": "rex", "look": "dog", "animal": "dog"}]
    people = [
        {"name": "him", "spot": "right", "pose": "sitting"},
        {"name": "rex", "pose": "lying", "on": "doormat"},
    ]
    [scene] = to_board(plan({"people": people, "things": [{"name": "doormat"}]}, cast=cast))["scenes"]  # fmt: skip
    assert {(a["who"], a["do"]) for a in scene["acts"]} == {("him", "kneel"), ("rex", "lie")}


def test_a_bag_of_something_is_not_a_shopping_bag() -> None:
    board = to_board(
        plan(
            {
                "people": [
                    {"name": "her", "holding": "bin bag"},
                    {"name": "him", "holding": "shopping bag"},
                ]
            }
        )
    )
    assert board["draw"] == ["bin-bag: bin bag"]


def test_nobody_picks_up_what_is_already_in_their_hand() -> None:
    her = {"name": "her", "holding": "phone"}
    [scene] = to_board(plan({"people": [her], "acts": [{"who": "her", "does": "pick-up", "to": "phone"}]}))["scenes"]  # fmt: skip
    assert not scene["acts"]


def test_whoever_speaks_in_a_scene_is_in_it_unless_they_are_somewhere_else() -> None:
    answer = plan({"people": [{"name": "him"}]})
    row = {"who": ["her", "him"], "talk": [{"who": "her", "words": "oi."}, {"who": "boss", "words": "hello?"}]}  # fmt: skip
    [scene] = to_board(answer, [row])["scenes"]
    assert {it["id"] for it in scene["here"]} == {"her", "him"}  # the boss is on the phone
    row["talk"][0]["how"] = "from the shower"
    [scene] = to_board(answer, [row])["scenes"]
    assert {it["id"] for it in scene["here"]} == {"him"}


def test_a_bag_of_dog_food_says_so() -> None:
    [scene] = to_board(plan({"people": [{"name": "her", "holding": "dog food bag"}]}))["scenes"]
    assert [it.get("says") for it in scene["here"] if it["id"] != "her"] == ["DOG FOOD"]


def test_a_car_door_that_opens_is_drawn_open_and_a_car_only_moves_when_driven() -> None:
    def place(**row: str) -> str:
        return to_board(plan({"place": "car", "people": [{"name": "her", "pose": "sitting"}]}), [row])["scenes"][0]["place"]  # fmt: skip

    assert place(action="She sits with the back door open.") == "car-open-door"
    assert place(setting="parked car, front door open behind") == "car"
    assert place(action="She is driving down a motorway.") == "moving-car"


def test_two_people_on_a_chair_have_a_chair_each() -> None:
    def at(name: str, spot: str) -> dict[str, Any]:
        return {"name": name, "pose": "sitting", "on": "chair", "spot": spot}

    for things in ([{"name": "table"}], [{"name": "table"}, {"name": "chair", "spot": "left"}]):
        [sc] = drawn(plan({"place": "cafe", "people": [at("ada", "left"), at("sam", "right")], "things": things}))
        chairs = [la for la in sc["layers"] if str(la.get("thing")).endswith("chair")]
        assert len(chairs) == 2
        ada, sam = (next(la for la in sc["layers"] if la.get("id") == n) for n in ("ada", "sam"))
        assert sam["x"] - ada["x"] > 300 and ada["place"] != sam["place"]


def test_an_animal_the_script_calls_limp_lies_flat_until_it_gets_up() -> None:
    dog = {"name": "dog", "pose": "lying", "feeling": "smug"}
    scenes = [{"beat": n, "people": [dog]} for n in range(3)] + [{"beat": 3, "people": [dog | {"pose": "standing"}]}]
    told = [{"action": a} for a in ("A dog lies on a doormat.", "She strokes the limp dog.", "He stares.", "The dog trots off.")]
    got = to_board(plan(*scenes, cast=[{"name": "dog", "animal": "dog"}]), told)["scenes"]
    assert [[a["do"] for a in sc["acts"]] for sc in got] == [["lie"], ["flop"], ["flop"], []]


def test_the_kind_of_thing_the_script_asks_for_is_the_one_drawn() -> None:
    """REEL_0061: "round vibranium shield" was planned as "shield" and drawn as a knight's."""
    answer = plan({
        "people": [{"name": "thor", "holding": "hammer"}, {"name": "steve", "holding": "shield"}],
        "acts": [{"at": 1, "who": "thor", "does": "throw", "to": "shield"}],
    })  # fmt: skip
    form_ = form.Form.model_validate(answer).model_dump()
    seen = ["round vibranium shield", "Thor's hammer", "broken heart"]
    [scene] = form.to_board(form_, seen=seen)["scenes"]
    assert "round-shield" in str(scene) and "'shield'" not in str(scene)
    assert "round-shield" not in str(form.to_board(form_))
    in_full = plan({"people": [{"name": "steve", "holding": "round vibranium shield"}]})
    form_ = form.Form.model_validate(in_full).model_dump()
    assert "'round-shield'" in str(form.to_board(form_, seen=seen)["scenes"])


def test_whoever_lies_there_says_it_lying_down() -> None:
    thor = {"name": "thor", "pose": "lying"}
    acts = [{"at": 1, "who": "thor", "does": "shout"}, {"at": 2, "who": "thor", "does": "point-up"}]
    [scene] = to_board(plan({"people": [thor], "acts": acts}))["scenes"]
    assert [a["do"] for a in scene["acts"] if a["do"] != "lie"] == ["point-up"]


def test_a_thing_described_again_later_is_still_the_same_thing() -> None:
    held = {"people": [{"name": "steve", "holding": "shield"}]}
    put_down = {"things": [{"name": "shield", "looks": "blue and silver, resting on the roof"}]}
    dented = {"things": [{"name": "shield", "looks": "shield with a big dent"}]}
    got = to_board(plan(held, put_down, dented))
    assert [line.split(":")[0] for line in got["draw"]] == ["shield-2"] and "dent" in got["draw"][0]


def test_the_cape_on_his_back_is_not_a_second_one_on_the_floor() -> None:
    cast = [{"name": "thor", "look": "big, long blond hair, red cape"}, {"name": "ann"}]
    cape = {"name": "red cape", "looks": "pinned under the hammer"}
    got = to_board(plan({"people": [{"name": "thor"}], "things": [cape]}, {"people": [{"name": "ann"}], "things": [cape]}, cast=cast))  # fmt: skip
    assert ["red-cape" in str(scene) for scene in got["scenes"]] == [False, True]
    for cape in ({"name": "spare cape", "looks": "red"}, {"name": "red cape", "looks": "red", "on": "table"}):  # fmt: skip
        things = [{"name": "table", "looks": "wooden"}, cape]
        got = to_board(plan({"people": [{"name": "thor"}], "things": things}, cast=cast))
        assert "cape" in str(got["scenes"][0])


def test_the_director_hears_everything_that_happens_in_a_scene() -> None:
    """REEL_0062: only "Thor drenched beside a burst tank" was passed on, so nobody saw him throw."""
    row = {"role": "throw", "seconds": 4.0, "lines": [], "action": "Thor drenched", "picture": ""}
    told = design._beat_rows([row | {"steps": ["Thor throws the hammer", "Thor soaked"]}], "animation")
    assert "in this order: Thor throws the hammer; Thor soaked" in told
    assert "in this order" not in design._beat_rows([row | {"steps": ["Thor soaked"]}], "animation")


# ---- people of another size (REEL_0063) ----

TITAN = [{"name": "titan", "look": "huge purple man"}, {"name": "scott", "look": "tiny man in red"}]


def titan(**more: Any) -> dict[str, Any]:
    return {"name": "titan", "size": "giant"} | more


def scott(**more: Any) -> dict[str, Any]:
    return {"name": "scott", "size": "tiny", "on": "titan's shoulder"} | more


def test_somebody_tiny_sits_on_a_shoulder_and_stays_there() -> None:
    """He was drawn as an ordinary man on a stool beside the titan, and the joke was gone."""

    [first, second] = drawn(plan({"people": [titan(), scott()]}, {"people": [titan(), scott(on="")]}, cast=TITAN))  # fmt: skip
    for scene in (first, second):
        assert one(scene, "scott")["aboard"] == {"on": "titan", "part": "shoulder"}
        assert one(scene, "scott")["h"] < 0.3 * one(scene, "titan")["h"]
        assert not [la for la in scene["layers"] if la["kind"] == "object"]


def test_somebody_of_ordinary_size_does_not_ride_a_shoulder() -> None:
    [scene] = drawn(plan({"people": [{"name": "him"}, {"name": "her", "on": "his shoulder"}]}))
    assert "aboard" not in one(scene, "her")
    [scene] = drawn(plan({"people": [{"name": "him"}, {"name": "her", "on": "him's shoulder"}]}))
    assert "aboard" not in one(scene, "her")
    assert not [la for la in scene["layers"] if la["kind"] == "object"]


def test_a_gauntlet_is_worn_and_a_label_on_somebody_is_not_left_on_the_floor() -> None:
    glove = {"name": "gold gauntlet"}
    tag = {"name": "name tag", "says": "SCOTT", "on": "titan's shoulder"}
    first, second = drawn(plan(
        {"people": [titan(holding="gold gauntlet"), scott()], "things": [glove, tag]},
        {"people": [titan(), scott()]}, cast=TITAN))  # fmt: skip
    assert one(first, "titan")["glove"] == one(second, "titan")["glove"]
    assert not one(first, "titan").get("prop")
    assert not [la for la in first["layers"] if la["kind"] == "object"]


def test_dust_is_one_heap_and_a_room_does_not_get_another_wall() -> None:
    dust = [{"name": "dust cloud", "looks": f"grey dust {how}"} for how in ("rising", "settling")]
    room = {"place": "stone room: indoors, stone walls, no furniture"}
    wall = {"name": "stone wall", "looks": "bare grey"}
    scenes = drawn(plan(*({"people": [titan()], "things": [d, wall]} | room for d in dust), cast=TITAN))  # fmt: skip
    for scene in scenes:
        assert [la["thing"] for la in scene["layers"] if la["kind"] == "object"] == ["dust-pile"]
        assert "furniture" not in str(scene)


def test_a_drawing_loses_the_sheet_it_was_painted_on() -> None:
    sheet = '<rect x="0" y="0" width="600" height="500" fill="#888888"/>'
    ring = "".join(f'<ellipse cx="300" cy="250" rx="{r}" ry="{r}" fill="#123456" stroke="ink"/>' for r in (200, 150, 90, 40))  # fmt: skip
    art = {"w": 600, "h": 500, "svg": f"<svg viewBox='0 0 600 500'>{sheet}{ring}</svg>"}
    assert sheet not in propmaker.unbacked(art, "tunnel")["svg"]
    assert sheet in propmaker.unbacked(art, "poster")["svg"]


def test_a_name_that_ends_in_s_keeps_it_and_whoever_gets_off_stays_off() -> None:
    cast = [{"name": "thanos", "look": "huge"}, {"name": "scott", "look": "tiny"}]
    big = {"name": "thanos", "size": "giant"}
    up, down, still = drawn(plan(
        {"people": [big, scott(on="thanos' shoulder")]},
        {"people": [big, scott(on="floor")]},
        {"people": [big, scott(on="")]}, cast=cast))  # fmt: skip
    assert one(up, "scott")["aboard"]["on"] == "thanos"
    assert "aboard" not in one(down, "scott") and "aboard" not in one(still, "scott")


# ---- the moment a scene turns on (REEL_0064) ----


def test_what_turns_to_dust_is_seen_whole_first_and_the_camera_stays_on_it() -> None:
    """ "The room turns to dust" was Thanos in front of a wall for four seconds."""

    scene = {
        "people": [titan()], "things": [{"name": "statue", "spot": "right"}],
        "acts": [{"at": 0, "who": "titan", "does": "snap"}, {"at": 0.5, "who": "statue", "does": "turns to dust"}],
        "shots": [{"at": 0, "size": "full", "on": "all"}, {"at": 1.4, "size": "close", "on": "titan"}],
    }  # fmt: skip
    script = [{"seconds": 4.0, "lines": [], "who": ["titan"]}]
    board = to_board(plan(scene, cast=TITAN), script)["scenes"][0]
    assert [(a["do"], a["at"]) for a in board["acts"]] == [("snap", 0.7), ("crumble", 1.2)]
    assert [s["at"] for s in board["shots"]] == [0, 2.1]
    # Too short to wait: as it was told.
    script[0]["seconds"] = 1.5
    board = to_board(plan(scene, cast=TITAN), script)["scenes"][0]
    assert board["acts"][1]["at"] == 0.5


def test_a_viewer_is_shown_what_was_there_and_that_it_went() -> None:
    gone = {"kind": "object", "moves": [{"at": 1.2, "do": "crumble"}, {"at": 1.32, "do": "vanish"}]}
    assert intent.marks({"scenes": [{"seconds": 4, "layers": [gone]}]}, 10, 40) == [10, 17, 28]


def test_a_gauntlet_is_the_colour_said_of_it_not_of_the_skin() -> None:
    gold = form.casting.COLOURS["gold"]
    look = "huge man, purple skin, golden gauntlet, teal armour"
    assert form._glove_colour("gauntlet", look) == gold
    assert form._glove_colour("gold gauntlet", "purple") == gold


def test_a_sign_on_a_wall_has_no_post_and_does_not_hang_behind_the_title() -> None:
    sign = {"name": "name sign", "says": "SCOTT", "on": "wall"}
    scenes = drawn(plan(*[{"people": [titan()], "things": [sign]}] * 2, cast=TITAN, title="the snap"))  # fmt: skip
    kinds = [[la["thing"] for la in s["layers"] if la["kind"] == "object"] for s in scenes]
    assert kinds == [[], ["poster"]]


def test_what_a_tiny_person_holds_does_not_hide_the_giant() -> None:
    scott = {"name": "scott", "size": "tiny", "on": "titan's shoulder", "holding": "tiny sign reading SCOTT"}
    cast = [*TITAN, {"name": "scott"}] if not any(c["name"] == "scott" for c in TITAN) else TITAN
    scene = drawn(plan({"people": [titan(), scott]}, cast=cast))[0]
    assert [la["thing"] for la in scene["layers"] if la["kind"] == "object"] == []


def test_the_opening_waits_for_what_turns_to_dust() -> None:
    """The camera was on the titan's face while two guards went."""

    def man(who: str, **more: Any) -> dict[str, Any]:
        return {"kind": "character", "id": who, "actions": [{"at": 0, "action": "snap"}], **more}

    def cut(**more: Any) -> float:
        shots = [{"at": 0, "size": "full", "on": "all"}, {"at": 3.0, "size": "medium", "on": "titan"}]
        scene = {"seconds": 4.5, "layers": [man("titan"), man("guard", **more)], "shots": shots}
        design._open_strong([scene])
        return scene["shots"][1]["at"]

    assert cut(fx=[{"at": 1.2, "do": "crumble"}]) >= 2.1 > cut()
