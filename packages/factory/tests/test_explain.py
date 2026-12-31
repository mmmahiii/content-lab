"""Pictures for a narrator (reels/explain.py): what we see is up when it is said."""

from __future__ import annotations

from typing import Any

import pytest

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
    assert one["who"]["cape"] is False and other["who"].get("cape", True)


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
    first, second = pictures(
        explain.to_document(form, specs("there is a crumb and it stays there"))
    )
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


def test_a_famous_character_wears_their_own_costume() -> None:
    script = specs("spider-man fires a web at gwen stacy as she falls")
    assert "spider-man, gwen stacy" in explain.ready([{"said": script[0]["said"]}])
    form = filled(
        [picture("together", item("person", "Spider-Man", act="pull"), item("person", "Gwen Stacy", act="float"),
                 item("thing", "web line", looks="thin white web wrapped round her ankles"))],
        cast=[member("Spider-Man", "man, teal suit"), member("Gwen Stacy", "woman, blonde")],
    )  # fmt: skip
    shown = pictures(explain.to_document(form, script))[0]
    spidey, gwen = (it["who"] for it in shown["items"])
    assert spidey["accessory"] == "web-mask" and spidey["top_color"] != spidey["tights"]
    assert gwen["lashes"] and gwen["hair"] == "long"
    # The web goes from one to the other instead of standing beside them.
    assert shown["line"] | {"at": 0} == {"at": 0, "from": 0, "to": 1, "on": "feet", "what": "web"}


def test_a_robin_next_door_is_not_a_sidekick() -> None:
    form = filled(
        [picture("one", item("person", "Robin"))], cast=[member("Robin", "woman, red jumper")]
    )
    who = pictures(explain.to_document(form, specs("robin never washes up")))[0]["items"][0]["who"]
    assert who["outfit"] != "superhero"


def test_nobody_lying_down_is_shown_as_an_empty_close_up() -> None:
    form = filled(
        [picture("one", item("person", "sam", act="collapse", close=True))],
        cast=[member("sam", "man")],
    )
    it = pictures(explain.to_document(form, specs("and he is gone")))[0]["items"][0]
    assert "close" not in it and it["who"]["perch"] == {"ground": True}


def test_a_crowd_is_different_people() -> None:
    form = filled([picture("many", item("person", "passenger", act="clap", amount=10))], cast=[member("passenger", "man, grey jumper")])  # fmt: skip
    crowd = pictures(explain.to_document(form, specs("we all clap")))[0]["items"][0]
    assert len({(p["skin"], p["hair"], p["top_color"]) for p in crowd["others"]}) > 3


def test_a_picture_that_stays_too_long_goes_closer() -> None:
    form = filled([picture("together", item("person", "sam", act="clap", feeling="happy"), item("thing", "door"))], cast=[member("sam", "man")])  # fmt: skip
    _, face = pictures(explain.to_document(form, specs("we clap for somebody we never see and we do it anyway", seconds=7)))  # fmt: skip
    assert face["items"][0]["close"] and 1.5 < face["at"] < 5.5


def _svg(colour: str) -> str:
    return f"<svg viewBox='0 0 400 400'>{''.join(f'<circle cx={chr(39)}{x}{chr(39)} cy={chr(39)}200{chr(39)} r={chr(39)}40{chr(39)} fill={chr(39)}{colour}{chr(39)}/>' for x in (60, 160, 260, 340))}</svg>"  # fmt: skip


def test_what_nobody_recognised_is_painted_again_by_the_better_painter() -> None:
    form = filled(
        [
            picture(
                "one", item("thing", "rubber bands", looks="drawer with a tangle of rubber bands")
            )
        ]
    )
    script = specs("that tangle in your drawer")
    doc = explain.to_document(explain.settle_looks(form), script)
    painted = explain.special(form)
    shelf = propmaker.Shelf()
    shelf.put(
        propmaker._shelf_name("rubber-bands", painted), {"svg": _svg("#ffffff"), "w": 400, "h": 400}
    )
    explain.furnish(doc, looks=painted, shelf=shelf, writer=None, reel_id="r", look="")
    done, _ = design.police_design(doc, script, media_count=0, kind="animation", looks={})
    # The words on screen are a layer without pictures: they stopped the whole check on 73 to 75.
    done["scenes"][0]["layers"].append({"kind": "captions"})
    assert explain.painted_at(done, painted, [2.0]) == {1: ["rubber-bands"]}
    asked: list[dict[str, Any]] = []

    class Painter:
        def estimate_gbp(self, *, input_tokens: int, output_tokens: int, model: str) -> float:
            return output_tokens * 8e-6

        def structured(self, **kw: Any) -> Any:
            asked.append(kw)
            return propmaker.Drawings(drawings=[propmaker.Drawing(name="rubber-bands", w=400, h=400, svg=_svg("#123456"))])  # fmt: skip

    rest = {"shelf": shelf, "writer": Painter(), "model": "strong", "reel_id": "r", "look": ""}
    wrong = {"rubber-bands": "a fried egg on a tray"}
    assert explain.repaint(done, painted, wrong, budget=0.005, **rest) == [] and not asked
    assert explain.repaint(done, painted, wrong, budget=0.03, **rest) == ["rubber-bands"]
    assert explain.repaint(done, painted, wrong, budget=0.005, cheap="cheap", **rest) == [
        "rubber-bands"
    ]
    assert [kw["model"] for kw in asked] == ["strong", "cheap"]
    assert "fried egg" in asked[0]["prompt"] and asked[0]["model"] == "strong"
    assert "#123456" in pictures(done)[0]["items"][0]["markup"]


def test_a_drawing_that_was_recognised_is_used_again(tmp_path: Any) -> None:
    from content_lab_factory.db import Database

    shelf = propmaker.Shelf(Database(tmp_path / "f.db"))
    was = {"rubber-bands": "open drawer with a knotted tangle of pale rubber bands"}
    key = propmaker._shelf_name("rubber-bands", was)
    shelf.put(key, {"svg": _svg("#ffffff"), "w": 400, "h": 400})
    again = "an open drawer with a knotted tangle of rubber bands"
    assert shelf.like("rubber-bands", again) is None  # nobody has said it is any good
    shelf.judged(key, True)
    assert shelf.like("rubber-bands", again)
    assert shelf.like("rubber-bands", "one thin rubber band snapping in two") is None
    shelf.judged(key, False)
    assert shelf.get(key)  # once known, one tired viewer doesn't bin it


def test_a_repaint_is_looked_at_again_and_never_costs_the_reel(
    monkeypatch: Any, tmp_path: Any
) -> None:
    from types import SimpleNamespace

    from content_lab_factory.db import Database
    from content_lab_factory.reels import line

    db = Database(tmp_path / "f.db")
    me = SimpleNamespace(
        db=db,
        writer=SimpleNamespace(model="claude-x"),
        maker=SimpleNamespace(spend=SimpleNamespace(reel_left_gbp=lambda _r: 0.02)),
        log=None,
        _shelf=lambda _r: propmaker.Shelf(db),
    )
    timer = SimpleNamespace(run=lambda _step, do, *a, **kw: do(*a, **kw))
    monkeypatch.setattr(
        explain, "repaint", lambda design, *_a, **_kw: design.update(new=True) or ["band"]
    )

    def go(lands: int) -> tuple[dict[str, Any], Any]:
        made = {"design": {"direction": {}}, "painted": {"band": "a band"}, "misdrawn": {"band": "an egg"},
                "record": {}, "watched": {"lands": 1}}  # fmt: skip

        def preview(m: dict[str, Any]) -> str:
            m["watched"] = {"lands": lands}
            return "seen again"

        return line.ReelLine._repainted(me, made, "seen", "r", timer, lambda *_a: None, preview)  # type: ignore[arg-type]

    better, seen = go(2)
    assert better["design"]["new"] and seen == "seen again"
    assert better["record"]["repaint_check"]["lands"] == 2 and better["record"]["repainted"] == [
        "band"
    ]
    worse, seen = go(0)
    assert "new" not in worse["design"] and seen == "seen" and "repainted" not in worse["record"]
    monkeypatch.setattr(explain, "repaint", lambda *_a, **_kw: 1 / 0)
    assert go(2)[1] == "seen"


def test_going_closer_never_hides_what_is_still_to_come() -> None:
    said = specs(
        "we clap for somebody we never see behind the big heavy door and we do it anyway", seconds=9
    )
    door = {**item("thing", "door"), "from_words": "door"}
    form = filled([picture("together", item("person", "sam", act="clap", feeling="happy"), door)], cast=[member("sam", "man")])  # fmt: skip
    shown = pictures(explain.to_document(form, said))
    both = next(i for i, p in enumerate(shown) if len(p["items"]) == 2)
    assert all(p["at"] > shown[both]["items"][1]["at"] + 1 for p in shown[both + 1 :])
    form = filled([picture("one", item("person", "sam", act="swim"))], cast=[member("sam", "man")])
    assert len(pictures(explain.to_document(form, said))) == 1


def test_two_queues_are_as_long_as_the_plan_says() -> None:
    two = {**item("person", "shopper"), "amount": 2, "label": "short line"}
    six = {**item("person", "shopper"), "amount": 6, "label": "long line"}
    form = filled(
        [picture("side-by-side", two, six)], cast=[member("shopper", "woman, purple hoodie")]
    )
    short, long = pictures(explain.to_document(form, specs("the short line isn't short")))[0][
        "items"
    ]
    assert (short["row"], long["row"]) == (2, 6)
    assert len({(p["skin"], p["hair"]) for p in long["others"]}) > 3
    # A bar's amount is how tall it is, not how many of it there are.
    bars = [
        {**item("thing", "door"), "amount": 5, "label": "a"},
        {**item("thing", "door"), "amount": 9, "label": "b"},
    ]
    assert not any("row" in it for it in pictures(explain.to_document(filled([picture("bars", *bars)]), specs("five and nine")))[0]["items"])  # fmt: skip


def test_the_only_thing_in_a_picture_leaves_as_the_picture_does() -> None:
    gone = {**item("thing", "door"), "does": "vanish"}
    form = filled([picture("one", gone)])
    said = specs("he has the biggest grudge of all and he never holds it", seconds=6)
    assert pictures(explain.to_document(form, said))[0]["items"][0]["does"][0]["at"] >= 5.2
    kept = pictures(
        explain.to_document(filled([picture("together", gone, item("person", "sam"))]), said)
    )
    assert kept[0]["items"][0]["does"][0]["at"] < 2


def test_a_hero_without_a_badge_keeps_it_that_way() -> None:
    form = filled(
        [picture("one", item("person", "Loki"))], cast=[member("Loki", "man, green and gold")]
    )
    script = specs("we always forgive loki")
    done, _ = design.police_design(explain.to_document(form, script), script, media_count=0, kind="animation", looks={})  # fmt: skip
    who = next(la for la in done["scenes"][0]["layers"] if la.get("pictures"))["pictures"][0][
        "items"
    ][0]["who"]
    assert who["accessory"] == "horned-helmet" and who["badge"] is False


def test_no_question_mark_beside_what_we_are_asked_about() -> None:
    script = specs(
        "it says this is mine and I am coming back for it and I know its age", seconds=8.0
    )
    tubs = [item("thing", "door", label="dated"), item("thing", "chair", label="undated")]
    plan = filled([picture("side-by-side", *tubs, item("thing", "question-mark"))])
    assert len(pictures(explain.to_document(explain.settle_looks(plan), script))[0]["items"]) == 2


def test_somebody_waits_alone_and_carries_off_what_it_has_become() -> None:
    tub = "clear tub of curry with a red note"
    dated = "the lid is yellow now, wrapped in blue ribbon and stamped"
    plan = filled(
        [
            picture("one", item("thing", "lunch tub", looks=tub)),
            picture("one", item("thing", "lunch tub", looks=dated), words="then a date"),
        ],
        [
            picture(
                "together",
                item("person", "worker"),
                item("thing", "door", from_words="walk out the"),
            ),
            picture("one", item("person", "worker", holding="lunch tub"), words="and take it"),
        ],
        cast=[{"name": "worker", "look": "woman"}],
    )
    script = specs(
        "here is your lunch and then a date goes on it",
        "you wait a little longer here before you walk out the door and take it home",
    )
    doc = explain.to_document(explain.settle_looks(plan), script)
    alone, both, last = pictures(doc, 1)
    assert [len(p["items"]) for p in (alone, both)] == [1, 2]
    assert alone["how"] == "one" and both["at"] >= alone["at"] + explain.ALONE
    assert last["items"][0]["holds"]["thing"] == "lunch-tub-2"


def test_what_comes_in_late_never_holds_up_the_next_picture() -> None:
    late = picture(
        "together", item("person", "worker"), item("thing", "door", from_words="walk out the")
    )
    clock = picture("one", item("thing", "clock"), words="a little longer")
    script = specs(
        "you wait a little longer here before you walk out the door and take it home", seconds=8.0
    )
    plan = filled([late, clock], cast=[{"name": "worker", "look": "woman"}])
    shown = pictures(explain.to_document(explain.settle_looks(plan), script))
    clocks = [p["at"] for p in shown if p["items"][0].get("thing") == "clock"]
    said = explain.moment("a little longer", script[0]["timed"])
    assert said and clocks and clocks[0] <= said[0] + explain.SHORTEST


def test_bars_of_weeks_and_months_are_as_long_as_they_really_are() -> None:
    bars = picture(
        "bars",
        item("thing", "clock", label="6 weeks", amount=6),
        item("thing", "door", label="8 months", amount=8),
    )
    script = specs("six weeks is a finger wide and eight months is a whole hand of it")
    first, second = pictures(explain.to_document(filled([bars]), script))[0]["items"]
    assert 5 < second["amount"] / first["amount"] < 6
    assert "text" not in first and "told" not in second
    # Amounts that can't be told apart by a unit stay as the script gives them.
    bars["items"][0]["label"], bars["items"][1]["label"] = "tea", "8 months"
    first, second = pictures(explain.to_document(filled([bars]), script))[0]["items"]
    assert (first["amount"], second["amount"], first["text"]) == (6, 8, "6")


def test_a_comparison_is_never_half_empty_while_we_wait() -> None:
    two = picture(
        "side-by-side", item("thing", "clock"), item("thing", "door", from_words="walk out the")
    )
    script = specs("you wait a little longer here before you walk out the door and take it home")
    alone, both = pictures(explain.to_document(filled([two]), script))
    assert (alone["how"], len(alone["items"])) == ("one", 1)
    assert both["how"] == "side-by-side" and both["items"][1]["at"] < both["at"] + 0.3


def test_a_sign_says_what_the_plan_says_it_says() -> None:
    # REEL_0087 held up an empty yellow sign for seven seconds.
    plan = filled(
        [picture("one", item("thing", "sign", looks="yellow offer sign reading MULTIPACK OFFER"))]
    )
    settled = explain.settle_looks(plan)
    sign = pictures(explain.to_document(settled, specs("and there is the offer")))[0]["items"][0]
    assert sign["thing"] == "sign" and sign["says"] == "MULTIPACK OFFER"
    assert sign["colors"] and not explain.special(settled)


def test_the_strong_model_plans_the_pictures_of_a_usual_narrated_reel() -> None:
    """Script, checks and voice come to about 4.1p. All but one reel up to 87 were planned by the cheap one."""

    from content_lab_factory.providers.llm import answer_schema, llm_cost_usd
    from content_lab_factory.reels import design

    class Priced:
        model = "claude-haiku-5-5"

        def estimate_gbp(self, *, input_tokens: int, output_tokens: int, model: str) -> float:
            return 0.79 * llm_cost_usd(
                model, input_tokens=input_tokens, output_tokens=output_tokens
            )

    script = {
        "explains": True,
        "subject": "milk",
        "story": "why it is at the back",
        "subject_visuals": ["milk"],
    }
    scenes = specs(*["You walk past the biscuits, the crisps and the offers to get to it."] * 6)
    scenes = [
        {"role": "tell", "lines": [], "action": "a shopper walks past a shelf of biscuits", **s}
        for s in scenes
    ]
    prompt = design.board_prompt(
        script=script, scenes=scenes, seed={"movement": ""}, recent_looks=[], page=None
    )

    def who(spent: float) -> str | None:
        return design.board_designer(
            Priced(), 0.10 - spent, prompt, explain, explain.Explained, drawings=0.027
        )[0]

    assert who(0.041) == design.BOARD_DESIGNER
    assert who(0.06) == design.CHEAP_DESIGNER  # the drawings' money is never taken for it
    # A long list of names is words, not a schema, and reads the same.
    acts = answer_schema(explain.Explained, "design_reel")["$defs"]["Item"]["properties"]["act"]
    assert "enum" not in acts and "hands-on-hips" in acts["description"]


def _pair(kind: str = "", acts: tuple[str, str] = ("", ""), words: str = "") -> dict[str, Any]:
    two = (item("person", "Ana", act=acts[0]), item("person", "Ben", act=acts[1]))
    return picture("together", *two, words=words) | {"contact": kind}


def test_what_one_does_to_the_other_is_drawn_as_it_is_said() -> None:
    script = specs("Ben talks and talks until Ana slams him left and right into the floor")
    only, *after = pictures(explain.to_document(filled([_pair("slam")]), script))
    said = dict(script[0]["timed"])["slams"]
    assert {k: only["contact"][k] for k in ("from", "to", "what")} == {"from": 0, "to": 1, "what": "slam"}  # fmt: skip
    assert abs(only["contact"]["at"] - said) < 0.3
    assert all(p["at"] - only["contact"]["at"] > 2 for p in after)  # never cut away from halfway


def test_a_plan_that_forgets_the_contact_still_shows_it() -> None:
    line = "Ben talks and talks until Ana grabs him by the leg and the whole room goes quiet"
    only = pictures(explain.to_document(filled([_pair()]), specs(line)))[0]
    assert (only["contact"]["what"], only["contact"]["from"]) == ("grab-by-leg", 0)


@pytest.mark.parametrize(
    "line",
    [
        "Ana throws him a party in the kitchen on the very first day of summer",
        "Ana never hits him at all even when he is being a real nuisance",
        "Ana and Ben sit in the kitchen and talk about the weather all day",
    ],
)
def test_nobody_is_hurt_who_was_not(line: str) -> None:
    for p in pictures(explain.to_document(filled([_pair()]), specs(line))):
        assert "contact" not in p


def test_whoever_laughs_it_off_stays_standing() -> None:
    line = "Ana punches Ben as hard as she can and nothing at all happens to Ben"
    only = pictures(explain.to_document(filled([_pair("hit", ("", "laugh"))]), specs(line)))[0]
    assert only["contact"]["stays"] is True


def test_the_dent_in_the_floor_is_the_two_of_them_instead() -> None:
    line = "Ana looks at Ben for a long while and then slams him right into the floor there"
    form = filled([_pair(), picture("one", item("thing", "cracked floor"), words="and then slams")])
    last = pictures(explain.to_document(form, specs(line)))[-1]
    assert [i["is"] for i in last["items"]] == ["person", "person"]
    assert last["contact"]["what"] == "slam"


def test_no_stars_over_somebodys_face_but_a_star_can_be_the_subject() -> None:
    dazed = picture("together", item("person", "Ben", act="lie"), item("thing", "stars"))
    line = "Ben lies there and wonders what on earth just happened"
    assert len(pictures(explain.to_document(filled([dazed]), specs(line)))[0]["items"]) == 1
    sky = picture("one", item("thing", "star"))
    assert pictures(explain.to_document(filled([sky]), specs(line)))[0]["items"]


def test_a_famous_place_we_cannot_draw_is_left_plain() -> None:
    line = "Ben lies there and wonders what on earth just happened"
    for place, there in (("penthouse: Stark Tower, sofa", False), ("kitchen: a table, a window", True)):  # fmt: skip
        form = filled([picture("one", item("person", "Ben"))], place=place)
        doc = explain.to_document(form, specs(line))
        assert (doc["scenes"][0]["background"]["kind"] == "world") is there


def test_the_two_from_before_are_not_brought_back_once_somebody_else_is_there() -> None:
    line = "Ana looks at Ben and then here comes Cara and then slams him right into the floor"
    form = filled(
        [
            _pair(),
            picture("one", item("person", "Cara"), words="here comes Cara"),
            picture("one", item("thing", "cracked floor"), words="and then slams"),
        ]
    )
    last = pictures(explain.to_document(form, specs(line)))[-1]
    assert "contact" not in last and [i["is"] for i in last["items"]] == ["thing"]



def test_a_first_name_is_the_hero_the_reel_was_asked_for() -> None:
    """REEL_0097: Steve in plain blue with a wooden shield, Giant-Man an ordinary man in white."""

    form = filled(
        [
            picture("together", item("person", "Tony"), item("person", "Steve")),
            picture("one", item("person", "Giant-Man", size="giant"), words="and Giant-Man"),
        ],
        cast=[
            {"name": "Tony", "look": "man, goatee, red and gold armour", "hair": "short", "beard": "goatee"},
            {"name": "Steve", "look": "man, blond, blue suit with white star"},
        ],
    )
    script = specs("Tony hits Steve at the airport and Giant-Man turns up")
    about = "how Captain America and Iron Man's friendship ended"
    doc = explain.to_document(form, script, about=about)
    tony, steve = pictures(doc)[0]["items"]
    assert tony["who"]["outfit"] == "armour" and tony["who"]["accessory"] == "none"
    assert tony["who"]["beard"] == "goatee" and tony["who"]["hair"] == "short"
    assert steve["who"]["gloves"] == "#d62828" and steve["who"]["accessory"] == "none"
    giant = pictures(doc)[1]["items"][0]["who"]
    assert giant["accessory"] == "closed-helmet" and giant["outfit"] == "superhero"
    # His shield is his own: the sheet's everyday one was made of wood.
    assert steve["holds"]["thing"] == "round-shield"
    assert explain._plain([steve["holds"], {"is": "thing", "thing": "mug"}], {}) == ["mug"]
    explain.furnish(doc, looks={}, shelf=propmaker.Shelf(), writer=None, reel_id="r", look="")
    assert "theirs" not in steve["holds"]

    # Nobody famous was asked for: a Steve is just a Steve.
    plain = pictures(explain.to_document(form, specs("Tony hits Steve"), about="two flatmates"))
    assert plain[0]["items"][1]["who"].get("gloves") != "#d62828"


def test_one_dog_all_through_that_does_what_is_said() -> None:
    form = filled(
        [picture("one", item("animal", "dog", looks="thin sandy stray dog, tongue out"))],
        [picture("one", item("animal", "dog", looks="thin sandy stray dog, mouth open panting"))],
    )
    script = specs("he saw a dog licking mud", "this dog is so thirsty")
    made = explain.to_document(form, script)
    dogs = [pictures(made, n)[0]["items"][0] for n in (0, 1)]
    assert [d["is"] for d in dogs] == ["animal", "animal"]
    assert [d["acts"][0]["action"] for d in dogs] == ["drink", "idle"]
    assert not [k for k in explain.special(explain.settle_looks(form)) if "2" in k]


@pytest.mark.parametrize("said, does", [("the dog could not drink any water", "idle"), ("it hadn't eaten, so it ate mud", "eat"), ("a dog who never gets to drink", "idle")])
def test_an_animal_does_not_do_what_it_is_said_not_to(said: str, does: str) -> None:
    made = explain.to_document(filled([picture("one", item("animal", "dog"))]), specs(said))
    assert pictures(made)[0]["items"][0]["acts"][0]["action"] == does


def test_a_painted_person_is_the_one_we_act_and_a_dog_is_one_dog() -> None:
    man = {"name": "traveller", "look": "man, plain long robe, head cloth", "skin": "#A9714B", "hair": "short", "hair_color": "#2B1B14", "outfit": "robe", "top_color": "#D8C9A5"}
    form = filled(
        [picture("one", item("person", "traveller", looks="climbing out of a stone well"))],
        [picture("together", item("person", "traveller"), item("animal", "dog", looks="thin dog licking wet mud on the ground"))],
        [picture("one", item("animal", "dog", looks="thin dog, tongue out, panting"))],
        cast=[man],
    )
    made = explain.settle_looks(form)
    paint = explain.special(made)
    who = paint["traveller-at-work"]
    assert "#A9714B" in who and "no beard" in who and "head cloth" not in who and who.endswith("climbing out of a stone well")
    assert set(paint) == {"traveller-at-work", "wet-mud"}
    _, dog, mud = made["scenes"][1]["pictures"][0]["items"]
    assert (dog["looks"], dog["act"], mud["kind"]) == ("thin dog", "drink", "thing")
    acted = explain.to_document(form, specs("a", "b", "c"))["scenes"][1]["layers"][0]["pictures"][0]["items"][0]["who"]
    assert acted["accent"] == explain.PLAIN_BELT


def test_what_nobody_said_about_a_person_is_painted_as_this_reel_acts_it() -> None:
    form = filled(
        [picture("one", item("person", "traveller", looks="climbing out of a stone well"))],
        [picture("one", item("person", "traveller"))],
        cast=[{"name": "traveller", "look": "man in a robe", "hair_color": "", "top_color": ""}],
    )
    painted = explain.special(explain.settle_looks(form, reel_id="REEL_0101"))["traveller-at-work"]
    acted = pictures(explain.to_document(form, specs("a", "b"), reel_id="REEL_0101"), 1)[0]["items"][0]["who"]
    assert acted["skin"] in painted and acted["top_color"] in painted and f"{acted['hair']} hair" in painted


@pytest.mark.parametrize(
    "looks, act, kept",
    [("dog lying dead on the ground", "", True), ("thin dog sleeping in the shade", "sleep", False), ("thin dog running in the sand", "run", False)],
)
def test_an_animals_state_is_kept_and_what_it_does_is_acted(looks: str, act: str, kept: bool) -> None:
    made = explain.settle_looks(filled([picture("one", item("animal", "dog", looks=looks))]))
    dog = made["scenes"][0]["pictures"][0]["items"][0]
    assert dog["act"] == act
    assert bool(explain.special(made)) is kept
