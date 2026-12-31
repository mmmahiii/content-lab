"""Glowing lines (reels/neon.py): the words as they are said, over line drawings that carry on."""

from __future__ import annotations

import shutil
from typing import ClassVar

import pytest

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
    # A scene whose drawings were all unusable isn't empty: the last one has been there long enough, so it is what the line names.
    [kept] = _made([COFFEE, {"beat": 1, "figures": [{"from_words": "", "kind": "ring", "items": []}]}])[1]["figures"]  # fmt: skip
    assert kept["items"][0]["icon"] and not kept.get("held")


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


def test_the_opening_claim_is_large_and_there_from_the_first_frame():
    said = "An onion is a booby trap, and you set it off every time you chop one."
    timed = [(w, 0.15 + n * 0.28) for n, w in enumerate(said.split())]
    form = neon.Neon.model_validate(
        {"direction": {"name": "x"}, "scenes": [{"beat": 0, "marks": [{"words": "booby trap", "look": "serif", "red": True}],
         "figures": [{"from_words": "", "kind": "icons", "items": [{"icon": "onion"}, {"icon": "knife", "from_words": "chop one"}]}]}]}
    ).model_dump()  # fmt: skip
    spec = {"said": said, "timed": timed, "seconds": 4.6}
    layer = neon.to_document(form, [spec], {k: neon._bare(k) for k in ("onion", "knife") if k in neon._lines()})["scenes"][0]["layers"][0]
    first, later = layer["pages"][0], layer["pages"][1]
    assert first["hook"] and first["scale"] > 1.3 and "hook" not in later
    assert all(w["at"] < 0 for line in first["lines"] for w in line["words"])  # "An onion is a booby trap"
    assert all(w["at"] > 0 for line in later["lines"] for w in line["words"])


def test_an_opening_with_nothing_marked_gets_a_word_that_stands_out():
    timed = [(w, 0.15 + n * 0.28) for n, w in enumerate(["your", "sleep", "tracker", "is", "lying", "to", "you."])]
    marks = neon._hook_marks(timed, [])
    page = neon.pages(timed, marks, 3, last=True)[0]
    assert any(w["look"] == "big" for line in page["lines"] for w in line["words"])


def test_the_narrator_hardly_pauses_and_the_rules_say_so():
    from types import SimpleNamespace

    from content_lab_factory.providers import voice
    from content_lab_factory.reels import delivery, talk

    plan = SimpleNamespace(beats=[SimpleNamespace(say=s, shot=None) for s in ("One. [1.5s]", "Two.", "Three. [2s]")], voices=[])
    assert talk.rests(plan, quick=True) == [0.0, 0.0, 0.45]
    assert voice.QUICK_PACE in delivery.direct("dry", ["One."], {"sound": "hushed"}, quick=True)[0]
    story = telling.words(telling.STORY, {"kind": "animation", "telling": "neon"})
    assert "THE OPENING" in story and "Never calm" in story and "Pick a voice_style" not in story
    assert "THE OPENING" not in telling.words(telling.STORY, {"kind": "animation", "telling": "informative"})


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_quick_take_loses_its_silences():
    import numpy as np

    from content_lab_factory.providers import voice

    rate = voice.SAMPLE_RATE
    tone = (np.sin(np.arange(rate) * 0.06) * 9000).astype("<i2")
    wav = voice._wav(np.concatenate([tone, np.zeros(rate, "<i2"), tone]).tobytes(), rate)
    said = "one two three four five six seven eight nine ten"
    assert voice.wav_seconds(voice.tighten(wav, said, quick=True)) < 3.2
    assert voice.wav_seconds(voice.tighten(wav, said)) > 2.8


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
@pytest.mark.parametrize("words", [7, 13])  # too slow, too fast
def test_a_quick_take_is_brought_to_one_speed(words):
    import numpy as np

    from content_lab_factory.providers import voice

    rate = voice.SAMPLE_RATE
    wav = voice._wav((np.sin(np.arange(rate * 3) * 0.06) * 9000).astype("<i2").tobytes(), rate)
    said = " ".join(["word"] * words)
    assert words / voice.wav_seconds(voice.tighten(wav, said, quick=True)) == pytest.approx(voice.QUICK_WPS, rel=0.06)
    # A style copied from a reel keeps its own pace.
    assert words / voice.wav_seconds(voice.tighten(wav, said, quick=True, pace=words / 3)) == pytest.approx(words / 3, rel=0.06)


def test_something_is_drawn_until_a_late_thing_comes():
    said = ["The phone gets charged.", "The other one gets charged in the middle, roughly 20 to 80."]
    layers = _made(
        [
            {"beat": 0, "figures": [{"from_words": "", "kind": "icons", "items": [{"icon": "phone", "from_words": "charged"}]}]},
            {"beat": 1, "figures": [{"from_words": "", "kind": "icons", "items": [{"icon": "battery", "from_words": "20 to 80"}]}]},
        ],
        said,
    )
    assert layers[0]["figures"][0]["items"][0]["at"] < 0.2  # the first scene has nothing to wait with
    waiting, new = layers[1]["figures"]
    assert waiting["held"] and waiting["at"] == 0 and waiting["out"] == new["at"] > 1.5
    assert new["items"][0]["at"] - new["at"] < 0.2


def test_two_that_are_compared_do_not_fall_alike():
    said = ["This phone dropped steeply. The other phone has hardly moved."]
    [layer] = _made(
        [{"beat": 0, "figures": [{"from_words": "", "kind": "chart", "shape": "falls", "other": "slides", "other_words": "The other phone", "items": []}]}],
        said,
    )
    [chart] = layer["figures"]
    assert chart["other"] == "flat" and chart["other_at"] > 1


def test_a_copied_style_is_not_told_to_hurry():
    brief = {"kind": "animation", "telling": "neon", "reel_style": "copy-1"}
    story, guide = telling.words(telling.STORY, brief), telling.words(telling.GUIDE, brief)
    assert "THE OPENING" in story and "Pick a voice_style" in story and "Never calm" not in story
    assert "two and a half words a second" in guide


def test_no_nearly_empty_boxes():
    said = ["A reel has one second.", "Most people spend it on a slow logo.", "Open on the best part."]
    layers = _made(
        [
            {"beat": 0, "figures": [{"from_words": "", "kind": "icons", "items": [{"icon": "phone"}]}]},
            {"beat": 1, "figures": [{"from_words": "", "kind": "card", "title": "1 second", "items": [{"text": "Logo", "from_words": "slow logo"}]}]},
            {"beat": 2, "figures": [{"from_words": "", "kind": "timeline", "items": [{"icon": "star", "label": "best part", "text": "0s"}]}]},
        ],
        said,
    )
    waiting, card = layers[1]["figures"]
    assert waiting["held"] and card["kind"] == "card" and card["items"][0]["at"] - card["at"] < 0.2
    [alone] = layers[2]["figures"]
    assert alone["kind"] == "icons" and alone["items"][0]["label"] == "best part" and "text" not in alone["items"][0]


def test_the_reviewer_turns_down_a_riddle_for_an_opening():
    from content_lab_factory.reels import writing

    critic = telling.critic(writing.CRITIC)
    assert neon.OPENS in telling.words(critic, {"kind": "animation", "telling": "neon"})
    assert neon.OPENS not in telling.words(critic, {"kind": "animation", "telling": "informative"})


def test_a_drawing_does_not_stand_still_over_scenes():
    """REEL_0089: a ring that said "day 1" stood there for 11 seconds, and the bars after it were never drawn."""
    said = [
        "Your memory files all of it as one day.",
        "That is my theory for why two weeks feel over so fast, with barely anything left to count.",
        "A new thing, I'd bet, makes a new memory every single time. A boat, a bad bus.",
    ]
    layers = _made(
        [
            {"beat": 0, "figures": [{"from_words": "", "kind": "icons", "items": [{"icon": "dot", "label": "day 1"}]}]},
            {"beat": 1, "figures": [{"from_words": "", "kind": "bars", "items": [
                {"label": "what you remember", "text": "tiny", "amount": 1}, {"label": "the trip", "text": "14 days", "amount": 14}, {"label": "made up", "text": "33 days", "amount": 33}]}]},
            {"beat": 2, "figures": [{"from_words": "A boat", "kind": "icons", "items": [{"icon": "boat", "label": "boat"}, {"icon": "bus", "label": "bad bus"}, {"icon": "mountain"}]}]},
        ],
        said,
    )
    [bars] = layers[1]["figures"]
    assert bars["kind"] == "bars" and [it.get("text") for it in bars["items"]] == ["tiny", "14 days", ""]
    assert bars["items"][1]["at"] > 1  # one after the other, not all at once and then nothing
    figs = layers[2]["figures"]
    assert not any(f.get("held") for f in figs)  # the bars have been there long enough
    boat, bus, mountain = figs[-1]["items"]
    assert bus["at"] > boat["at"] + 0.3 and mountain["label"] == "mountain"


def test_a_bare_shape_becomes_the_thing_it_stands_for():
    day = neon.Figure.model_validate({"from_words": "", "kind": "icons", "items": [{"icon": "circle-dot", "label": "14 days"}]})
    assert day.items[0].icon == "calendar"
    crowd = neon.Figure.model_validate({"from_words": "", "kind": "many", "items": [{"icon": "circle", "amount": 14}]})
    assert crowd.items[0].icon == "circle"
    assert neon.find("wave") == "big-wave" and neon.find("pin") == "map-pin"


def test_everything_in_a_drawing_comes_before_the_next_one():
    said = ["Your coffee is lying.", "There are far more things in one kitchen than anybody could ever count in a single long and busy day of cooking."]
    icons = [{"icon": n} for n in ("clock", "bed", "car", "key", "book", "lock")]
    layers = _made(
        [COFFEE, {"beat": 1, "figures": [{"from_words": "", "kind": "icons", "items": icons}, {"from_words": "", "kind": "icons", "items": [{"icon": "star"}]}]}],
        said,
    )
    many, star = layers[1]["figures"]
    assert len(many["items"]) == 6 and max(it["at"] for it in many["items"]) < star["at"] - 0.4


def test_a_ticked_line_is_the_line_already_there() -> None:
    """REEL_0091 wrote "find the folder" and, under it, "find the folder ✓"."""

    said = ["Find the tax folder first.", "It gets ticked the same evening."]
    card = {"from_words": "", "kind": "card", "items": [{"text": "taxes"}, {"text": "find the folder"}]}
    done = {"from_words": "", "kind": "card", "stays": True, "items": [{"text": "find the folder ✓", "from_words": "ticked"}]}  # fmt: skip
    layers = _made([{"beat": 0, "figures": [card]}, {"beat": 1, "figures": [done]}], said)
    items = layers[1]["figures"][0]["items"]
    assert [it["text"] for it in items] == ["taxes", "find the folder"]
    assert items[1]["ticked"] > 0 and "ticked" not in items[0]
    fig = {"at": 0.0, "out": 6.0, "held": True, "still": 4.0, "items": [{"at": -9.0, "ticked": 4.9}]}
    assert neon._still_for(fig) == 1.1  # a tick is news: the card may carry on


def test_an_icon_that_is_there_is_not_paid_for_again() -> None:
    """REEL_0102 paid 0.3p for a "torii gate", couldn't use it and showed the ready one."""

    assert neon.find("torii gate") == "torii" and neon.find("coffee shop") != "coffee"
    assert neon.find("gate") == "door-open"


def test_a_drawing_given_as_one_path_is_used() -> None:
    one = neon.LineDrawing(name="arch", paths=["M4 4h16 M6 4v16 M18 4v16"])
    assert neon._sound(one)["d"] == ["M4 4h16", "M6 4v16", "M18 4v16"]
    assert neon._sound(neon.LineDrawing(name="arch", paths=["M4 4h16"])) is None
