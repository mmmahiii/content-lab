"""The storyboard in short lines: what the director writes, and what it turns into."""

from __future__ import annotations

from typing import Any

from content_lab_factory.providers.llm import WriterUnavailable
from content_lab_factory.reels import casting, propmaker, shorthand, staging, storyboard
from content_lab_factory.reels import design as art

LOOK = {"name": "riso", "palette": ["#f4ead2", "#e0743c", "#1d2233", "#2f6fa8"]}


def board(scenes: list[dict[str, Any]], cast: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    raw = {"direction": LOOK, "cast": cast or [], "scenes": scenes}
    return storyboard.compile_board(
        art.Board.model_validate(raw).model_dump(by_alias=True, exclude_none=True)
    )


def layer(scene: dict[str, Any], name: str) -> dict[str, Any]:
    return next(la for la in scene["layers"] if la.get("id") == name)


def test_a_line_says_what_is_there_where_and_what_is_written_on_it() -> None:
    tin = shorthand.there("tin: a paint tin on the shelf @left says 'DON'T TOUCH' #8b8f98 x1.4")
    assert tin == {"id": "tin", "name": "paint tin", "where": "shelf", "at": "left",
                   "says": "DON'T TOUCH", "colors": ["#8b8f98"], "size": 1.4}  # fmt: skip
    notes = shorthand.there('note on wall *40 says "one | two"')
    assert (notes["many"], notes["says"], notes["where"]) == (40, "one | two", "wall")
    assert shorthand.there("kitten in box")["where"] == "in box"
    assert shorthand.there("mum @right holding a mug")["holding"] == "mug"
    assert shorthand.there("robot on the left") == {"id": "robot", "name": "robot", "at": "left"}


def test_a_line_says_who_does_what_to_what_and_when() -> None:
    assert shorthand.act("1.6 shelf shock > paint (surprised)") == [
        {"at": 1.6, "who": "shelf", "do": "shock", "target": "paint", "feeling": "surprised"}
    ]
    assert shorthand.act("1 ravi walk to right")[0]["to"] == "right"
    # Written the way people talk, it still means the same.
    assert shorthand.act("0.5s: mum picks up the mug")[0]["target"] == "mug"
    pair = shorthand.act("2 ada+ben high-five")
    assert [(a["who"], a["target"]) for a in pair] == [("ada", "ben"), ("ben", "ada")]


def test_a_shot_is_read_in_any_order() -> None:
    read = lambda t: shorthand.shot(
        t, storyboard.SHOT_SIZES, storyboard.SHOT_MOVES, storyboard.SHOT_ENTERS
    )
    assert read("1.4 close shelf push") == {"at": 1.4, "size": "close", "on": "shelf", "move": "push"}  # fmt: skip
    assert read("2 mum extreme snap") == {"at": 2.0, "size": "extreme", "on": "mum", "enter": "snap"}  # fmt: skip


def test_the_same_place_a_moment_later_is_how_the_last_scene_left_it() -> None:
    first = {
        "beat": 0, "place": "garage", "time": "night",
        "here": ["shelf on wall @centre", "tin on shelf", "spider on shelf", "sam @right", "mug on table"],
        "acts": ["1 tin fall", "1.5 sam pick-up > mug", "2 sam walk to left"],
    }  # fmt: skip
    scenes = board([first, {"beat": 1, "same": True, "here": ["cat @right"], "gone": ["spider"]}])[
        "scenes"
    ]
    names = {la["id"] for la in scenes[1]["layers"]}
    assert "shelf" in names and "cat" in names and "sam" in names
    assert not {"tin", "spider"} & names, "it fell, and it was said to be gone"
    assert layer(scenes[1], "mug")["place"] == "hand of sam"
    assert layer(scenes[1], "sam")["x"] + 210 == storyboard.SPOTS["left"]
    assert (scenes[1]["background"]["world"], scenes[1]["background"]["time"]) == (
        "garage",
        "night",
    )


def test_whoever_arrives_was_not_there_before() -> None:
    sc = board(
        [{"beat": 0, "place": "kitchen", "here": ["cup: mug on table", "mum @left", "spider on table"],
          "acts": ["1 mum arrive (happy)", "2 spider arrive", "2.5 cup land", "3 mum leave"]}]
    )["scenes"][0]  # fmt: skip
    mum = layer(sc, "mum")
    assert mum["x"] + 210 < 0
    assert [a["action"] for a in mum["actions"]] == ["idle", "walk", "walk"]
    assert mum["actions"][1]["to"] == storyboard.SPOTS["left"] and mum["actions"][2]["to"] < 0
    assert layer(sc, "spider")["comes"] == 2.0
    assert layer(sc, "cup")["moves"] == [{"at": 2.5, "do": "land"}]


def test_what_something_stands_on_is_there_too() -> None:
    sc = board([{"beat": 0, "place": "kitchen", "here": ["kettle on counter @left"]}])["scenes"][0]
    assert layer(sc, "counter")["x"] == layer(sc, "kettle")["x"] == storyboard.SPOTS["left"]


class Artist:
    model = "claude-haiku-5-5"

    def __init__(self, fail: bool = False) -> None:
        self.asked: list[str] = []
        self.fail = fail

    def structured(self, **kw: Any) -> propmaker.Drawings:
        self.asked.append(kw["prompt"])
        if self.fail:
            raise WriterUnavailable("no")
        svg = '<svg viewBox="0 0 300 300"><rect x="0" y="0" width="300" height="300" fill="#8a4b2a" stroke="ink"/><circle cx="90" cy="90" r="40" fill="#fff"/><circle cx="200" cy="90" r="40" fill="#fff"/></svg>'
        names = ["theremin", "potato-trophy"]
        return propmaker.Drawings.model_validate(
            {
                "drawings": [
                    {"name": n, "w": 300, "h": 300, "svg": svg, "face": [150, 200, 90]}
                    for n in names
                ]
            }
        )


class Settings:
    def __init__(self) -> None:
        self.kept: dict[str, Any] = {}

    def get_setting(self, key: str) -> Any:
        return self.kept.get(key)

    def set_setting(self, key: str, value: Any) -> None:
        self.kept[key] = value


def test_a_thing_nobody_has_drawn_is_drawn_once_and_kept() -> None:
    scene = {"beat": 0, "place": "stage", "here": ["theremin @left", "mug on table", "sam holding potato trophy"]}  # fmt: skip
    special = propmaker.described(["potato trophy: a gold cup shaped like a potato"])
    db, artist = Settings(), Artist()
    first = board([scene])
    drawn = propmaker.furnish(first, special=special, shelf=propmaker.Shelf(db), writer=artist)
    assert sorted(drawn) == ["potato-trophy", "theremin"]
    assert "gold cup" in artist.asked[0] and "mug" not in artist.asked[0]
    sc = first["scenes"][0]
    assert layer(sc, "theremin")["markup"].startswith("<svg")
    assert "markup" not in layer(sc, "mug")
    assert layer(sc, "potato-trophy")["place"] == "hand of sam"
    # The next reel gets them for nothing.
    again = board([scene])
    assert not propmaker.furnish(again, special=special, shelf=propmaker.Shelf(db), writer=artist)
    assert len(artist.asked) == 1
    assert layer(again["scenes"][0], "theremin")["markup"]


def test_a_reel_goes_on_when_nothing_could_be_drawn() -> None:
    doc = board([{"beat": 0, "place": "stage", "here": ["theremin @left"]}])
    assert propmaker.furnish(doc, special={}, shelf=propmaker.Shelf(), writer=Artist(True)) == []
    assert layer(doc["scenes"][0], "theremin")["thing"] == "theremin"


class Priced:
    model = "claude-haiku-5-5"

    def estimate_gbp(self, *, input_tokens: int, output_tokens: int, model: str) -> float:
        rate = 1.0 if model == art.BOARD_DESIGNER else 0.05
        return rate * (input_tokens * 1.5e-6 + output_tokens * 7.5e-6)


def test_the_strong_director_is_used_when_the_reel_can_pay_for_it() -> None:
    assert art.board_designer(Priced(), 0.08, "p" * 16000)[0] == art.BOARD_DESIGNER
    assert art.board_designer(Priced(), 0.03, "p" * 16000)[0] == art.CHEAP_DESIGNER
    # A script with its ideas compared and one line sharpened, the voice and the cuts: 5p gone.
    assert art.board_designer(Priced(), 0.05, "p" * 16000)[0] == art.BOARD_DESIGNER


def test_people_look_the_way_they_were_described() -> None:
    nan = casting.dress({"id": "nan", "look": "old, long grey hair, mustard cardigan, glasses"})
    assert (nan["age"], nan["hair"], nan["outfit"], nan["accessory"]) == ("old", "long", "sweater", "glasses")  # fmt: skip
    assert nan["hair_color"] == casting._HAIR_COLOURS["grey"]
    assert nan["top_color"] == casting.COLOURS["mustard"] and "look" not in nan
    dad = casting.dress({"id": "dad", "look": "tall with a ginger beard", "hair": "bald"})
    assert (dad["build"], dad["beard"], dad["hair"]) == ("slim", "beard", "bald")
    assert casting.dress({"id": "x"}, "chef")["accessory"] == "chef-hat"


def test_somebody_nobody_described_is_still_somebody() -> None:
    names = ("sam", "priya", "ben", "ada", "mum", "postman")
    looks = [casting.dress({"id": n}) for n in names]
    assert len({(p["hair"], p["hair_color"], p["skin"], p["top_color"]) for p in looks}) == 6
    assert looks == [casting.dress({"id": n}) for n in names]
    assert casting.dress({"id": "grandad"})["age"] == "old"
    assert casting.dress({"id": "kettle", "thing": "kettle"}) == {"id": "kettle", "thing": "kettle"}
    for p in looks:
        assert p["hair"] in art.CHAR_HAIR and p["outfit"] in art.CHAR_OUTFITS
    for words in (casting._HAIR, casting._WORN, casting._ON, casting._BUILDS):
        known = {*art.CHAR_HAIR, *art.CHAR_OUTFITS, *art.CHAR_ACCESSORIES, *art.CHAR_BUILDS}
        assert set(words.values()) <= known
    for outfit, extra in casting._JOBS.values():
        assert outfit in art.CHAR_OUTFITS and (extra is None or extra in art.CHAR_ACCESSORIES)


def test_an_animal_or_a_thing_with_a_name_is_not_a_person() -> None:
    sc = board(
        [{"beat": 0, "place": "living room", "here": ["fluffy: cat on sofa", "bert: kettle on table", "ben @right"],
          "acts": ["1 fluffy jump", "2 bert talk"]}]
    )["scenes"][0]  # fmt: skip
    assert layer(sc, "fluffy")["kind"] == "animal" and layer(sc, "fluffy")["species"] == "cat"
    assert layer(sc, "bert")["being"] == "kettle"
    # Somebody who only stands there is a person all the same.
    assert layer(sc, "ben")["kind"] == "character" and "being" not in layer(sc, "ben")


def test_whoever_arrives_waits_out_of_the_picture_until_then() -> None:
    doc = board([{"beat": 0, "place": "kitchen", "here": ["mum @left", "ben @right"], "acts": ["2 mum arrive"]}])  # fmt: skip
    spec = {"role": "beat", "seconds": 4, "lines": [], "said": "", "action": "", "setting": "", "picture": "", "media": 0, "has_media": False}  # fmt: skip
    final, _ = art.police_design(doc, [spec], media_count=0, kind="animation")
    mum = layer(final["scenes"][0], "mum")
    assert mum["x"] + mum["w"] < 0
    assert [(a["at"], a["action"]) for a in mum["actions"]] == [(0, "idle"), (2, "walk")]


def final(scenes: list[dict[str, Any]], seconds: float = 4) -> list[dict[str, Any]]:
    spec = {"role": "beat", "seconds": seconds, "lines": [], "said": "", "action": "", "setting": "", "picture": "", "media": 0, "has_media": False}  # fmt: skip
    doc, _ = art.police_design(board(scenes), [dict(spec) for _ in scenes], media_count=0, kind="animation")  # fmt: skip
    return doc["scenes"]


def test_two_people_meet_only_once_both_are_there() -> None:
    [sc] = final([{"beat": 0, "place": "park", "here": ["sara @left", "dad @right"], "acts": ["1.6 dad arrive", "3 dad hug > sara"]}])  # fmt: skip
    dad, sara = layer(sc, "dad"), layer(sc, "sara")
    assert dad["x"] > 1300  # out of even the widest picture
    assert [a["action"] for a in dad["actions"]] == ["idle", "walk", "hug"]
    assert 0 <= sara["x"] <= 1080
    assert "walk" not in [a["action"] for a in sara["actions"]]
    assert [(a["at"], a["target"]) for a in sara["actions"] if a["action"] == "hug"] == [(3, "dad")]


def test_whoever_acts_is_there_even_if_nobody_listed_them() -> None:
    first, second = final(
        [
            {"beat": 0, "place": "kitchen", "here": ["fluffy: cat on table"], "acts": ["1 dog arrive", "2 cat jump"]},
            {"beat": 1, "same": True, "acts": ["2 dog leave"]},
        ]
    )  # fmt: skip
    dog = layer(first, "dog")
    assert dog["x"] > 1080 or dog["x"] + dog["w"] < 0
    animals = [la["id"] for la in first["layers"] if la["kind"] == "animal"]
    assert sorted(animals) == ["dog", "fluffy"]  # "cat" is Fluffy, not a second cat
    assert not -300 < layer(second, "dog")["actions"][-1]["to"] < 1380


def test_a_grey_beard_is_grey() -> None:
    assert casting.dress({"id": "dad", "look": "bald, grey beard"})["hair_color"] == casting._HAIR_COLOURS["grey"]  # fmt: skip


def test_what_was_thrown_away_stays_gone() -> None:
    scenes = board(
        [
            {"beat": 0, "place": "kitchen", "here": ["sam @left", "mug on table", "bin @right"], "acts": ["1 sam pick-up > mug"]},
            {"beat": 1, "same": True, "acts": ["1 sam throw > bin"]},
            {"beat": 2, "same": True, "acts": ["1 sam shrug"]},
        ]
    )["scenes"]  # fmt: skip
    assert layer(scenes[1], "mug")["place"] == "hand of sam"
    assert "mug" not in {la.get("id") for la in scenes[2]["layers"]}


_BROKEN_OFF = (
    '<svg viewBox="0 0 620 440"><path d="M70 20L550 20L550 330Z" fill="#b8bcc4"/>'
    '<path d="M100 50L520 50L520 300Z" fill="#3a4a5c"/>'
    '<path d="M260 80L290 130L270 170" fill="none" stroke="#c0392b"/><rect x='
)


def test_a_drawing_that_breaks_off_is_kept_as_far_as_it_goes() -> None:
    whole = propmaker.mended(_BROKEN_OFF)
    assert whole.endswith("</svg>") and "#c0392b" in whole and "<rect" not in whole
    assert art.sanitize_svg(whole)
    assert propmaker.mended('<svg viewBox="0 0 9 9"><rect x=') == ""
    fine = "<svg viewBox='0 0 9 9'><rect x='1'/></svg>"
    assert propmaker.mended(fine) == fine
    # One that was kept broken by an earlier reel is mended when it is used again.
    db = Settings()
    db.set_setting("drawn_prop:laptop", {"svg": _BROKEN_OFF, "w": 620, "h": 440})
    assert propmaker.Shelf(db).get("laptop")["svg"] == whole


def test_the_button_the_director_described_is_not_the_red_buzzer() -> None:
    scene = {
        "beat": 0,
        "place": "shop",
        "here": ["sam @left", "laptop @centre on table", "button on laptop screen"],
        "acts": ["0.0 sam sew > laptop", "1.5 button wink"],
    }
    shelf = propmaker.Shelf()
    special = propmaker.described(["button: big round brown button with two holes"])
    name = propmaker._shelf_name("button", special)
    shelf.put(name, {"svg": propmaker.mended(_BROKEN_OFF), "w": 120, "h": 120})
    raw = art.Board.model_validate({"direction": LOOK, "scenes": [scene]})
    doc = storyboard.compile_board(
        raw.model_dump(by_alias=True, exclude_none=True),
        script=[{"text": "He sews a button on.", "say": "he sewed a button on it."}],
    )
    propmaker.furnish(doc, special=special, shelf=shelf)
    button = layer(doc["scenes"][0], "button")
    assert button["kind"] == "object" and button["markup"].startswith("<svg")


def test_a_special_laptop_is_as_big_as_a_laptop() -> None:
    assert propmaker._life_size("laptop", 620, 440)[0] <= 1.4 * 250
    assert propmaker._life_size("cracked-laptop", 620, 440)[0] <= 1.4 * 250
    assert propmaker._life_size("theremin", 620, 440) == (620, 440)


def test_sewing_is_done_with_a_needle() -> None:
    assert staging.action_name("sew") == "sew" == staging.action_name("stitch")
    assert staging.thing_name("needle") == "sewing-needle"


def test_a_described_thing_nobody_could_draw_stays_what_it_was() -> None:
    for writer in (None, Artist(True)):
        doc = {"scenes": [{"layers": [{"kind": "object", "id": "workpiece", "thing": "laptop"}]}]}
        special = {"workpiece": "a laptop with a cracked screen"}
        propmaker.furnish(doc, special=special, shelf=propmaker.Shelf(), writer=writer)
        assert doc["scenes"][0]["layers"][0]["thing"] == "laptop"
