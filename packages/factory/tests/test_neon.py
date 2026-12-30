"""Glowing lines (reels/neon.py): the words as they are said, over line drawings that carry on."""

from __future__ import annotations

from typing import ClassVar

from content_lab_factory.reels import design as art
from content_lab_factory.reels import frame_check, neon, telling

SAID = ["Your coffee is lying to you.", "You wait and wait. It never gives you energy."]


class _NoCaptions:
    items: ClassVar[list] = []


def _scenes(said: list[str] = SAID) -> list[dict]:
    out = []
    for line in said:
        timed = [(w, round(0.1 + n * 0.35, 2)) for n, w in enumerate(line.split())]
        out.append({"seconds": timed[-1][1] + 0.8, "said": line, "lines": [], "timed": timed, "action": "", "media": 0})  # fmt: skip
    return out


def _made(filled: list[dict], said: list[str] = SAID) -> list[dict]:
    form = neon.Neon.model_validate({"direction": {"name": "x"}, "scenes": filled}).model_dump()
    icons = neon.draw_icons(neon.names(form), db=None, writer=None, model=None, reel_id="x")
    scenes = _scenes(said)
    design, _ = art.police_design(neon.to_document(form, scenes, icons), scenes, media_count=2, kind="animation")  # fmt: skip
    return [sc["layers"][0] for sc in design["scenes"]]


def _words(layer: dict) -> list[dict]:
    return [w for p in layer["pages"] for line in p["lines"] for w in line["words"]]


COFFEE = {"beat": 0, "marks": [{"words": "lying", "look": "serif", "red": True}], "figures": [{"from_words": "", "kind": "icons", "items": [{"icon": "coffee cup"}]}]}  # fmt: skip


def test_the_new_way_is_narrated_and_keeps_its_own_look() -> None:
    brief = telling.settled({"kind": "animation", "style": "noir", "quality": "filmed"}, "neon")
    assert brief == {"kind": "animation", "telling": "neon"}
    assert telling.informs(brief) and telling.glows(brief)
    assert not telling.glows(telling.settled({"kind": "animation"}))


def test_every_word_is_on_screen_as_it_is_said() -> None:
    layers = _made([COFFEE])
    for layer, line in zip(layers, SAID, strict=True):
        shown = " ".join(w["t"] for w in _words(layer))
        assert shown.replace(",", "") == line.replace(".", "").replace(",", "")
        at = [w["at"] for w in _words(layer)]
        assert at == sorted(at)
    assert next(w for w in _words(layers[0]) if w["t"] == "lying")["red"]


def test_frame_one_already_shows_words_and_the_drawing() -> None:
    first = _made([COFFEE])[0]
    assert _words(first)[0]["at"] < 0 and first["figures"][0]["at"] < 0


def test_a_drawing_waits_until_the_next_one_instead_of_an_empty_screen() -> None:
    late = {"beat": 1, "figures": [{"from_words": "gives you energy", "kind": "icons", "items": [{"icon": "battery"}]}]}  # fmt: skip
    waits, battery = _made([COFFEE, late])[1]["figures"]
    assert waits["held"] and waits["at"] == 0 and waits["out"] == battery["at"] > 1
    # A scene whose drawings were all unusable keeps the last one too.
    [kept] = _made([COFFEE, {"beat": 1, "figures": [{"from_words": "", "kind": "ring", "items": []}]}])[1]["figures"]  # fmt: skip
    assert kept["held"]


def test_a_kept_drawing_changes_at_its_word() -> None:
    again = {"beat": 1, "figures": [{"from_words": "", "kind": "icons", "stays": True, "items": [{"icon": "coffee cup", "red": True, "from_words": "gives you energy"}]}]}  # fmt: skip
    [fig] = _made([COFFEE, again])[1]["figures"]
    [cup] = fig["items"]
    assert not cup.get("red") and cup["then"]["red"] and cup["then"]["at"] > 1


def test_a_point_at_the_start_of_a_curve_stays_there() -> None:
    curve = {"beat": 0, "figures": [{"from_words": "", "kind": "chart", "shape": "falls", "items": [{"label": "now", "amount": 0}]}]}  # fmt: skip
    assert _made([curve])[0]["figures"][0]["items"][0]["amount"] == 0


def test_a_number_nobody_says_is_not_drawn() -> None:
    made_up = {"beat": 1, "figures": [{"from_words": "", "kind": "number", "items": [{"text": "87%"}]}]}
    assert not any(f["kind"] == "number" for f in _made([COFFEE, made_up])[1]["figures"])


def test_long_marks_break_where_the_line_is_full() -> None:
    line = "So it is not really a trick at all."
    [layer] = _made([{"beat": 0, "marks": [{"words": "not really a trick"}]}], [line])
    big = [" ".join(w["t"] for w in row["words"] if w["look"] == "big") for p in layer["pages"] for row in p["lines"]]  # fmt: skip
    assert "a" not in big and "really" not in big


def test_things_are_found_by_their_everyday_name() -> None:
    assert neon.find("lift") == "elevator"
    assert neon.find("the big coffee cup") == "coffee"
    assert neon.find("frying pan") == "pan"
    assert all(name in neon._lines() for name in neon._CALLED.values())
    off = neon.Item(icon="eye off")
    assert off.icon == "eye" and off.crossed


def test_nothing_is_drawn_as_a_speck_and_no_label_is_cut_off() -> None:
    assert neon.find("dot") == "circle-dot" and neon.find("drop") == "droplet"
    long = {"beat": 0, "figures": [{"from_words": "", "kind": "icons", "items": [{"icon": "coffee cup", "label": "coffee lies for a reason"}]}]}  # fmt: skip
    assert "label" not in _made([long])[0]["figures"][0]["items"][0]


def test_without_a_planner_it_is_still_this_style() -> None:
    scenes = _scenes()
    design, _ = art.police_design(neon.plain(scenes), scenes, media_count=2, kind="animation")
    assert neon.is_one(design) and all(sc["layers"][0]["pages"] for sc in design["scenes"])
    calm = neon.calm(design)
    marks = frame_check._sample_marks(180, 6.0, _NoCaptions(), calm)
    assert calm and marks == sorted(set(marks)) and len(marks) == 6 and marks[-1] < 180
    assert {round(t * 30) for t in calm} & set(marks[1:])
    assert 0 < neon.cover_at(design) < design["scenes"][0]["seconds"]


def test_with_nothing_plain_to_draw_the_words_stand_alone() -> None:
    assert neon._nearest({"said": "Then it stalls, right at the edge of that circle", "action": "a chart"}) == []
    drawn = neon._nearest({"said": "Your friends see it on their phone"})
    assert [it["icon"] for it in drawn[0]["items"]] == ["users", "device-mobile"]


def _card(title: str, *texts: str, crossed: int = 0, stays: bool = False) -> dict:
    items = [{"text": t, "crossed": n < crossed} for n, t in enumerate(texts)]
    return {"from_words": "", "kind": "card", "stays": stays, "title": title, "items": items}


def test_as_many_lines_are_drawn_and_crossed_out_as_are_said() -> None:
    """REEL_0082 said eight lines and drew four, then said four go and crossed out three."""

    said = [
        "Your first draft has eight lines in it.", "Cross out the intro.",
        "Now there are five. Read each one.", "Four of them, no. All true.",
    ]  # fmt: skip
    filled = [
        {"beat": 0, "figures": [_card("Draft", "Hi, I'm Sam", "Tip one", "Tip two", "My best phrase", crossed=1)]},
        {"beat": 1, "figures": [_card("Draft", "Hi, I'm Sam", "Tip one", crossed=1)]},
        {"beat": 2, "figures": [{"from_words": "", "kind": "bubble", "items": [{"icon": "user", "text": "Would I say this?"}]}]},
        {"beat": 3, "figures": [_card("Left", "Tip one", "Tip two", "Tip three", crossed=3)]},
    ]  # fmt: skip
    cards = [layer["figures"][-1]["items"] for layer in _made(filled, said)]
    assert [len(c) for c in cards] == [8, 8, 1, 5]
    assert [sum("crossed" in it for it in c) for c in cards] == [1, 1, 0, 4]


def test_a_list_nobody_counts_stays_as_written() -> None:
    said = ["Write it down before 3 minutes are gone.", "Two of my friends did."]
    layers = _made([{"beat": 0, "figures": [_card("Note", "Buy milk", "Call mum")]}], said)
    assert len(layers[0]["figures"][0]["items"]) == 2


def test_counted_things_are_drawn_that_often() -> None:
    said = ["You drink three big coffees.", "One in five of us can't sleep."]
    filled = [
        {"beat": 0, "figures": [{"from_words": "", "kind": "icons", "items": [{"icon": "coffee cup", "label": "a day"}]}]},
        {"beat": 1, "figures": [{"from_words": "", "kind": "many", "items": [{"icon": "user", "amount": 10}, {"icon": "user", "amount": 2, "label": "awake"}]}]},
    ]  # fmt: skip
    cups, crowd = (layer["figures"][-1]["items"] for layer in _made(filled, said))
    assert len(cups) == 3 and [it.get("label") for it in cups] == ["a day", None, None]
    assert [it["amount"] for it in crowd] == [5, 1]


def test_a_counted_line_gets_its_name_later() -> None:
    said = ["Write eight lines.", "The second line is the one."]
    filled = [
        {"beat": 0, "figures": [_card("Draft", "First line")]},
        {"beat": 1, "figures": [_card("", "Second line", stays=True)]},
    ]
    before, after = (layer["figures"][-1]["items"] for layer in _made(filled, said))
    assert len(before) == len(after) == 8
    assert [it.get("text") for it in after][:3] == ["First line", "Second line", None]
