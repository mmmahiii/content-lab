"""A drawn style's set: rooms, a figure that comes back, paper and borders (reels/sets.py)."""

from __future__ import annotations

import pytest

from content_lab_factory.reels import design as art
from content_lab_factory.reels import explain, sets, styles
from content_lab_factory.studio import copycat

HOST = {"kind": "creature", "who": "", "color": "#f2764a", "shape": "block", "pixels": True, "eyes": "bars", "limbs": "stubs", "top": "none", "hats": True}  # fmt: skip
SET = {"back": "room", "walls": ["#e0b64a", "#1f56a8", "#7a1f33"], "floor": "#7a4f34", "edge": "thick", "edge_color": "#fffaf0", "words": "torn", "paper": "#f5ecd8", "print": "#241a18", "lit": "#c8283a", "swap": "tear", "host": HOST}  # fmt: skip
LOOK = {"line": "none", "ink": "#2a1c18", "fill": "paper", "colours": "limited", "light": "flat", "body": "chunky", "face": "dots", "corners": "sharp", "steps": "twos", "palette": ["#533726", "#fa854e", "#194887", "#f3d7b5", "#c8283a", "#30405a"]}  # fmt: skip


def _arounds(look):
    return [
        next(la for la in sc["layers"] if la["kind"] == "explain").get("around")
        for sc in copycat.shown(look)["scenes"]
    ]


def test_every_scene_has_its_room_and_the_same_figure() -> None:
    look = copycat.clean_look("informative", LOOK | {"set": SET})
    assert look["colours"] == "natural"  # printed in six pots the bright rooms came out brown
    first, second, third = _arounds(look)
    assert [a["wall"] for a in (first, second, third)] == ["shelves", "drawers", "hills"]
    assert third["tone"] == "#1f56a8"  # no maroon sky
    assert "before" not in first and second["before"]["tone"] == first["tone"]
    assert ("heading" not in first, second["number"], third["number"]) == (True, 1, 2)
    assert [a["act"] for a in first["acts"]] == ["point", "shocked"]
    assert (first["hat"], third["hat"]) == ("chef", "cowboy")


@pytest.mark.parametrize("kind", ["person", "animal"])
def test_the_figure_can_be_somebody(kind) -> None:
    host = HOST | {"kind": kind, "who": "woman, short black hair" if kind == "person" else "cat"}
    look = copycat.clean_look("informative", LOOK | {"set": SET | {"host": host}})
    around = _arounds(look)
    assert {a["figure"]["is"] for a in around} == {kind}
    if kind == "person":
        assert [a["figure"]["who"].get("accessory") for a in around] == ["chef-hat", "glasses", "cowboy-hat"]
    else:
        assert not look["set"]["host"]["hats"]


def test_a_style_without_a_set_is_as_it_was() -> None:
    plain = SET | {"back": "plain", "edge": "none", "words": "outlined", "swap": "slide", "host": HOST | {"kind": "none"}}
    assert sets.clean(plain) is None and sets.clean(None) is None
    look = copycat.clean_look("informative", LOOK | {"set": plain})
    assert "set" not in look and look["colours"] == "limited"
    assert _arounds(look) == [None, None, None]
    assert "host" not in str(explain.Explained.model_json_schema())


def test_characters_who_talk_keep_only_paper_and_borders() -> None:
    look = copycat.clean_look("acted", LOOK | {"set": SET})
    assert (look["set"]["back"], look["set"]["host"], look["set"]["words"]) == ("plain", None, "torn")


def test_nonsense_in_a_set_can_still_be_drawn() -> None:
    found = sets.clean({"back": "castle", "walls": ["red", "#zzzzzz"], "edge": "thick", "paper": "#ffffff", "print": "#fafafa", "host": "x"})  # fmt: skip
    assert sets.clean(SET | {"walls": ["#7a1", "#abc"]})["walls"] == ["#77aa11", "#aabbcc"]
    assert found and found["back"] == "plain" and found["host"] is None and found["print"] == "#1b1b1b"


def test_a_saved_style_keeps_its_set_and_the_planner_hears_of_it(factory) -> None:
    kept = styles.save(factory.db, {**LOOK, "name": "Paper", "set": SET})
    chosen = styles.get(factory.db, kept["id"])
    assert styles.settle({"name": "x"}, chosen=chosen)["set"]["host"]["shape"] == "block"
    found = sets.of({"chosen": chosen})
    assert "figure of its own" in sets.told(found) and sets.told(None) == ""
    other = styles.save(factory.db, {**LOOK, "name": "Paper", "set": SET | {"words": "box"}})
    assert other["id"] != kept["id"]


def test_a_reel_in_the_style_is_planned_with_its_figure() -> None:
    asked = {}

    class Writer:
        enabled, model = True, "claude-sonnet"

        def estimate_gbp(self, **kw):
            return 0.0

        def structured(self, *, prompt, output, **kw):
            asked.setdefault("prompt", prompt)
            asked.setdefault("output", output)
            return output.model_validate(copycat._SHOWN)

    scenes = [{"seconds": 2.8, "said": s, "lines": [], "action": "", "picture": "", "media": 0, "timed": [], "role": "story"} for s in copycat._SHOWN_SAID]  # fmt: skip
    chosen = {"home": None, "chosen": styles.clean(LOOK | {"set": SET}), "others": [], "recent": []}
    raw, designer, _ = art.design_reel(writer=Writer(), script={"explains": True, "subject": "coffee", "story": "", "subject_visuals": []}, scenes=scenes, kind="animation", reel_id="REEL_1", recent_looks=[], page=None, looks=chosen)  # fmt: skip
    assert designer == "claude" and asked["output"] is sets.HostExplained and "figure of its own" in asked["prompt"]
    made, _ = art.police_design(raw, scenes, media_count=0, kind="animation", looks=chosen)
    assert made["direction"]["style"]["set"]["host"]["shape"] == "block"
    around = made["scenes"][0]["layers"][0]["around"]
    assert [a["act"] for a in around["acts"]] == ["point", "shocked"]


def test_a_fast_cartoon_style_hardly_pauses(factory, monkeypatch) -> None:
    """REEL_0096 was silent for 11 of its 44 seconds beside an original that never stops."""

    from content_lab_factory.reels import telling
    from content_lab_factory.reels.line import hardly_pauses

    told = telling.settled({"kind": "animation"})
    assert hardly_pauses(told, 3.4) and not hardly_pauses(told, 2.4) and not hardly_pauses(told, None)
    glowing = telling.settled({"kind": "animation", "telling": "neon"})
    assert hardly_pauses(glowing, None) and not hardly_pauses(glowing, 2.4)
    assert not hardly_pauses(telling.settled({"kind": "animation", "telling": "acted"}), 3.4)
    assert not hardly_pauses({"kind": "text"}, 3.4)
