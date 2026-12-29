"""Pictures for a narrator (reels/explain.py): what we see is up when it is said."""

from __future__ import annotations

from typing import Any

from content_lab_factory.reels import captions, design, explain, frame_check, propmaker

PALETTE = ["#fff3cf", "#ffffff", "#101010", "#d8262c", "#1f5fbf", "#f2c230"]


def item(kind: str, name: str, **more: Any) -> dict[str, Any]:
    return {"kind": kind, "name": name, **more}


def picture(how: str, *items: dict[str, Any], words: str = "") -> dict[str, Any]:
    return {"from_words": words, "how": how, "items": list(items)}


def filled(*scenes: list[dict[str, Any]], **more: Any) -> dict[str, Any]:
    answer = {
        "direction": {"name": "Bold", "palette": PALETTE},
        "cast": more.pop("cast", []),
        "title": more.pop("title", "Why?"),
        "scenes": [
            {"beat": i, "place": "", "time": "day", "pictures": p} | more
            for i, p in enumerate(scenes)
        ],
    }
    return explain.Explained.model_validate(answer).model_dump()


def specs(*said: str, seconds: float = 6.0) -> list[dict[str, Any]]:
    return [
        {"seconds": seconds, "said": s, "timed": captions.spoken_words(s, seconds - 0.5)}
        for s in said
    ]


def pictures(doc: dict[str, Any], scene: int = 0) -> list[dict[str, Any]]:
    return doc["scenes"][scene]["layers"][0]["pictures"]


def test_a_picture_comes_in_on_its_words() -> None:
    script = specs("the water boils away and then the rice dries onto the metal")
    form = filled(
        [
            picture("one", item("thing", "kettle")),
            picture("one", item("thing", "mug"), words="and then the rice"),
        ]
    )
    first, second = pictures(explain.to_document(form, script))
    said = dict(reversed(script[0]["timed"]))["and"]
    assert first["at"] == 0 and abs(second["at"] - said) < 0.2


def test_the_same_thing_in_another_state_is_another_drawing() -> None:
    form = filled(
        [
            picture("one", item("thing", "pan", looks="cut open, water bubbling inside")),
            picture(
                "one",
                item("thing", "pan", looks="cut open, empty, the base glowing red"),
                words="is gone",
            ),
            picture(
                "one",
                item("thing", "pan", looks="cut open, with water bubbling inside"),
                words="comes back",
            ),
        ]
    )
    made = explain.settle_looks(form)
    assert list(explain.special(made)) == ["pan", "pan-2"]
    now = pictures(
        explain.to_document(
            made, specs("the water in here is gone and later on it all comes back again")
        )
    )
    assert [p["items"][0]["thing"] for p in now] == ["pan", "pan-2", "pan"]
    assert now[1]["same"] and now[1]["tone"] == now[0]["tone"]  # it changes on the spot


class _Painter:
    model = "claude-sonnet-5-5"

    def __init__(self, *fails: str) -> None:
        self.fails, self.asked = fails, []

    def structured(self, *, prompt: str, output: type, **_: Any) -> Any:
        names = [ln[2:].split(":")[0] for ln in prompt.splitlines() if ln.startswith("- ")]
        self.asked.append(names)
        svg = (
            "<svg viewBox='0 0 400 300'>"
            + "".join(
                f'<rect x="{i}" y="0" width="300" height="300" fill="#aa3311"/>' for i in range(6)
            )
            + "</svg>"
        )
        return output(
            drawings=[
                {"name": n, "w": 400, "h": 300, "svg": svg} for n in names if n not in self.fails
            ]
        )


def test_what_is_never_drawn_is_left_out_rather_than_spelled_out(factory: Any) -> None:
    form = filled(
        [
            picture("one", item("thing", "pan", looks="full of rice")),
            picture(
                "one", item("thing", "starch goo", looks="sticky and pale"), words="and then goo"
            ),
        ]
    )
    made = explain.settle_looks(form)
    doc = explain.to_document(
        made, specs("rice goes in the pan first and then goo sticks to everything")
    )
    writer = _Painter("starch-goo")
    explain.furnish(
        doc,
        looks=explain.special(made),
        shelf=propmaker.Shelf(factory.db),
        writer=writer,
        reel_id="r",
        look="",
    )
    assert len(writer.asked) == 2 and writer.asked[1] == ["starch-goo"]  # asked once more, alone
    assert [p["items"][0]["name"] for p in pictures(doc)] == ["pan"]


def test_a_known_face_is_an_actor_and_work_is_painted() -> None:
    cast = [{"name": "Ana", "look": "short black hair, yellow coat"}]
    form = filled(
        [
            picture("one", item("person", "Ana", looks="black hair and a yellow coat")),
            picture(
                "one",
                item("person", "Ana", looks="lowering a glass lid onto a pan"),
                words="puts the lid",
            ),
        ],
        cast=cast,
    )
    a, b = pictures(
        explain.to_document(form, specs("Ana waits for a bit and then puts the lid on"))
    )
    assert a["items"][0]["is"] == "person" and b["items"][0]["is"] == "thing"


def test_every_scene_has_something_to_look_at_and_captions_have_their_band() -> None:
    script = specs("nothing was planned for this one", "only one number here")
    form = filled([], [picture("bars", item("thing", "coffee", amount=80))])
    doc = explain.to_document(form, script)
    assert pictures(doc)[0]["items"] and pictures(doc, 1)[0]["how"] == "one"
    done, _ = design.police_design(doc, script, media_count=0, kind="animation", looks={})
    layers = done["scenes"][0]["layers"]
    assert design.staged(done["scenes"][0]) and not design.still_scenes(done)
    line = captions.layer_for(script[0]["said"], 5.0, layers, PALETTE, staged=True)
    assert line and line["y"] == captions.EXPLAINED_Y
    assert done["direction"]["style"]["colours"] == "natural"


def test_nothing_unsafe_is_drawn() -> None:
    script = specs("look at this")
    doc = explain.to_document(filled([picture("one", item("thing", "jar"))]), script)
    pictures(doc)[0]["items"][0]["markup"] = (
        "<svg viewBox='0 0 9 9'><script>alert(1)</script></svg>"
    )
    done, _ = design.police_design(doc, script, media_count=0, kind="animation", looks={})
    assert "script" not in str(done["scenes"][0]["layers"])


def test_every_state_of_a_thing_is_drawn_by_the_same_hand(factory: Any) -> None:
    names = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    others = [
        picture("one", item("thing", f"gadget {w}", looks=f"a {w} gadget"), words=w) for w in names
    ]
    before = picture("one", item("thing", "pan", looks="cut open, water bubbling inside"))
    after = picture("one", item("thing", "pan", looks="empty, the base glowing red"), words="ten")
    made = explain.settle_looks(filled([before, *others[:5]], [*others[5:], after]))
    doc = explain.to_document(
        made, specs("the one two three four five", "six seven eight nine ten", seconds=30)
    )
    writer = _Painter()
    explain.furnish(
        doc,
        looks=explain.special(made),
        shelf=propmaker.Shelf(factory.db),
        writer=writer,
        reel_id="r",
        look="",
    )
    assert any({"pan", "pan-2"} <= set(names) for names in writer.asked)


def test_the_titles_and_labels_are_not_taken_for_mistakes() -> None:
    form = filled([picture("one", item("thing", "jar", label="honey"))], title="Does it go off?")
    doc = explain.to_document(form, specs("honey keeps for years"))
    assert frame_check.drawn_words(doc) == ["DOES IT GO OFF?", "honey"]


def test_a_hero_only_has_a_cape_if_they_have_one() -> None:
    cast = [
        {
            "name": "Wolverine",
            "look": "black hair in two points, yellow suit",
            "outfit": "superhero",
        },
        {"name": "Magneto", "look": "red helmet, long purple cape", "outfit": "superhero"},
    ]
    form = filled(
        [picture("side-by-side", item("person", "Wolverine"), item("person", "Magneto"))], cast=cast
    )
    doc = explain.to_document(form, specs("wolverine has claws"))
    done, _ = design.police_design(
        doc, specs("wolverine has claws"), media_count=0, kind="animation", looks={}
    )
    one, other = pictures(done)[0]["items"]
    assert one["who"]["cape"] is False and "cape" not in other["who"]


def test_a_thing_the_library_has_is_asked_for_by_its_own_name(factory: Any) -> None:
    held = item("person", "Ana", act="lift", holding="bare bone skeleton with claws")
    doc = explain.to_document(filled([picture("one", held)]), specs("look at this"))
    explain.furnish(
        doc, looks={}, shelf=propmaker.Shelf(factory.db), writer=_Painter(), reel_id="r", look=""
    )
    assert pictures(doc)[0]["items"][0]["holds"]["thing"] == "skeleton"


def test_somebody_new_has_their_name_up_once() -> None:
    cast = [
        {
            "name": "Magneto",
            "look": "man, red helmet, cape",
            "outfit": "superhero",
            "top_color": "dark red",
        }
    ]
    form = filled(
        [
            picture("one", item("person", "Magneto")),
            picture("one", item("person", "Magneto", act="lift"), words="ripped it"),
        ],
        cast=cast,
    )
    one, two = pictures(
        explain.to_document(form, specs("in 1993 the villain magneto ripped it all out"))
    )
    assert one["items"][0]["label"] == "Magneto" and not two["items"][0].get("label")
    who = one["items"][0]["who"]
    assert who["lashes"] is False and who["top_color"].startswith("#")


def test_the_ordinary_thing_is_not_drawn_as_what_becomes_of_it() -> None:
    burnt = item("thing", "pan", looks="burnt black with smoke")
    made = explain.settle_looks(
        filled([picture("one", item("thing", "pan")), picture("one", burnt, words="burns")])
    )
    assert list(explain.special(made)) == ["pan-2"]
    first, second = pictures(
        explain.to_document(made, specs("a pan is fine and then it burns badly"))
    )
    assert (first["items"][0]["thing"], second["items"][0]["thing"]) == ("pan", "pan-2")


def test_what_somebody_holds_up_can_be_read_and_is_what_was_said() -> None:
    def held(holding: str) -> tuple[dict[str, Any], dict[str, str]]:
        form = filled([picture("one", item("person", "sam", holding=holding))])
        doc = explain.to_document(form, specs("sam does it"))
        return pictures(doc)[0]["items"][0]["holds"], explain.special(form)

    sign, painted = held("sign reading 60%")
    assert (sign["thing"], sign["says"]) == ("sign", "60%") and not painted
    armour, _ = held("armour plates flying toward Pepper")
    assert "pepper" not in armour["thing"]
    assert held("dripping bin bag")[1]  # not a pink shopping bag
    assert not held("microphone")[1]


def test_what_is_painted_falling_is_not_tipped_over_as_well() -> None:
    form = filled(
        [
            picture("one", item("thing", "cliff house", looks="sliding into the sea", does="fall")),
            picture("one", item("thing", "mug", does="fall"), words="then the mug"),
        ]
    )
    house, mug = pictures(explain.to_document(form, specs("the house goes and then the mug goes")))
    assert "does" not in house["items"][0] and mug["items"][0]["does"]


def member(name: str, look: str, **more: Any) -> dict[str, Any]:
    return {"name": name, "look": look, **more}


IRON = member("iron man", "man, red and gold armour, closed helmet, glowing eyes", outfit="armour", top_color="#d8262c")  # fmt: skip
HULK = member("hulk", "giant, green skin, muscled, torn purple trousers, shirtless", skin="#4caf50")


def test_a_giant_is_built_like_one_and_a_small_person_is_not_a_doll() -> None:
    form = filled([picture("together", item("person", "iron man", size="small"), item("person", "hulk", size="giant"))], cast=[IRON, HULK])  # fmt: skip
    small, giant = pictures(explain.to_document(form, specs("one hulk punch")))[0]["items"]
    assert giant["who"]["build"] == "mighty" and giant["who"]["outfit"] == "shorts"
    assert small["who"].get("build") != "mighty" and small["who"]["accessory"] == "closed-helmet"
    assert 0.5 <= small["scale"] / giant.get("scale", 1) < 0.7


def test_a_helmet_somebody_wears_is_seen_on_them_until_it_is_broken() -> None:
    red = "red and gold helmet faceplate"
    form = filled([picture("one", item("thing", "faceplate", looks=red + ", a crack down the middle")),
                   picture("one", item("thing", "faceplate", looks=red + ", crushed and split in two"), words="one punch")], cast=[IRON])  # fmt: skip
    worn, wreck = pictures(explain.to_document(form, specs("this faceplate meets one punch and it's scrap")))  # fmt: skip
    assert worn["items"][0]["is"] == "person" and worn["items"][0]["close"]
    assert wreck["items"][0]["is"] != "person"


def test_the_tin_is_the_one_already_described() -> None:
    form = filled([picture("one", item("thing", "biscuit tin", looks="round open biscuit tin with one crumb")),
                   picture("together", item("person", "sam", holding="tin"), item("thing", "tin"), words="it stays")],
                  cast=[member("sam", "man, red shirt")])  # fmt: skip
    first, second = pictures(explain.to_document(form, specs("there is a crumb and it stays there")))
    assert second["items"][1]["thing"] == first["items"][0]["thing"] == "biscuit-tin"
    assert second["items"][0]["holds"]["thing"] == "biscuit-tin"
    assert set(explain.special(form)) == {"biscuit-tin"}


def test_a_masked_hero_is_not_an_office_worker_in_a_cape() -> None:
    look = "man, muscled, black cowl with pointed ears, black cape, grey suit, yellow bat emblem"
    form = filled([picture("one", item("person", "hero"))], cast=[member("hero", look)])
    who = pictures(explain.to_document(form, specs("he plans")))[0]["items"][0]["who"]
    assert who["outfit"] == "superhero" and who["accessory"] == "cowl" and who["cape"]
    assert who["accent"] != who["top_color"]
    form = filled([picture("one", item("person", "boss"))], cast=[member("boss", "man, grey suit")])
    who = pictures(explain.to_document(form, specs("he plans")))[0]["items"][0]["who"]
    assert who["outfit"] == "suit" and who.get("accessory") != "cowl"


def test_the_hat_of_a_job_does_not_hide_a_womans_hair() -> None:
    form = filled([picture("one", item("person", "baker"))], cast=[member("baker", "woman, apron", hair="bun")])  # fmt: skip
    who = pictures(explain.to_document(form, specs("she bakes")))[0]["items"][0]["who"]
    assert who.get("accessory") != "chef-hat" and who["hair"] == "bun" and who["lashes"]


def test_a_red_apple_and_a_green_one_are_two_colours() -> None:
    form = filled([picture("side-by-side", item("thing", "apple", looks="red apple"), item("thing", "apple", looks="green apple"))])  # fmt: skip
    red, green = pictures(explain.to_document(form, specs("one or the other")))[0]["items"]
    assert red["thing"] == green["thing"] == "apple" and red["colors"] != green["colors"]


def test_a_pan_is_not_empty_before_it_has_been_emptied() -> None:
    form = filled([picture("one", item("thing", "pan")),
                   picture("one", item("thing", "frying pan", looks="empty frying pan"), words="it has gone")])  # fmt: skip
    first, _ = pictures(explain.to_document(form, specs("dinner is on and then it has gone")))
    assert first["items"][0]["thing"] == "pan"
