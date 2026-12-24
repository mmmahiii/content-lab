"""Visual styles: a home look per page, tailored per reel, and a manual choice."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from content_lab_factory.db import Database
from content_lab_factory.reels import styles
from content_lab_factory.reels.design import design_prompt, police_design
from content_lab_factory.reels.line import ReelLine

KITCHEN = {"id": "PAGE_1", "handle": "@k", "dna": {"niche": "Faceless home cooking"}}
OTHER = {"id": "PAGE_2", "handle": "@o", "dna": {"niche": "Deep sea creatures"}}


@pytest.fixture
def db(tmp_path: Path) -> Database:
    return Database(tmp_path / "t.db")


def test_a_page_gets_one_saved_home_look(db: Database) -> None:
    first = styles.home(db, KITCHEN)
    assert first and first["fill"] == "watercolour"
    assert styles.home(db, KITCHEN) == first
    assert [s["id"] for s in styles.saved(db)] == [first["id"]]


def test_a_page_about_something_new_waits_for_the_designer(db: Database) -> None:
    assert styles.home(db, OTHER) is None
    styles.set_home(db, "PAGE_2", {"name": "deep ink", "line": "brush", "fill": "hatch"})
    kept = styles.home(db, OTHER)
    assert kept and (kept["name"], kept["line"], kept["light"]) == ("deep ink", "brush", "flat")


def test_same_name_different_drawing_is_kept_apart(db: Database) -> None:
    a = styles.save(db, {"name": "night", "line": "bold"})
    assert styles.save(db, {"name": "night", "line": "bold"})["id"] == a["id"]
    assert styles.save(db, {"name": "night", "line": "none"})["id"] != a["id"]


def test_a_reel_tailors_the_home_look_or_leaves_it() -> None:
    home = styles.starter(KITCHEN)
    tailored = styles.settle({"name": "midnight snack", "light": "noir"}, home_look=home)
    assert (tailored["fill"], tailored["light"]) == ("watercolour", "noir")
    gone = styles.settle({"name": "horror", "line": "brush", "leaves_home": True}, home_look=home)
    assert (gone["fill"], gone["line"]) == ("flat", "brush")


def test_a_chosen_style_keeps_its_drawing() -> None:
    chosen = styles.clean({"name": "comic", "line": "bold", "fill": "halftone"})
    got = styles.settle({"name": "x", "line": "none", "leaves_home": True}, chosen=chosen)
    assert (got["name"], got["line"], got["fill"]) == ("comic", "bold", "halftone")


def test_nonsense_choices_fall_back() -> None:
    got = styles.clean({"name": "x", "line": "laser", "ink": "red; }"})
    assert (got["line"], got["ink"]) == ("clean", "#1b1b1b")


def _design(style: dict[str, Any] | None) -> dict[str, Any]:
    person = {"kind": "character", "x": 330, "y": 880, "actions": [{"at": 0, "action": "talk"}]}
    direction = {"name": "n", "palette": ["#fff6e0", "#e8d8b0", "#222222", "#e8590c"]}
    if style:
        direction["style"] = style
    scene = {
        "beat": 0, "background": {"kind": "world", "world": "kitchen"},
        "layers": [person, {"kind": "text", "text": "a line", "x": 90, "y": 300}],
    }  # fmt: skip
    return {"direction": direction, "scenes": [scene]}


BEAT = {"role": "hook", "seconds": 3.0, "lines": ["a line"], "media": 0, "picture": "talks"}


def test_the_style_reaches_the_drawing() -> None:
    design, _ = police_design(
        _design({"name": "inky", "line": "bold", "ink": "#112233"}),
        [BEAT], media_count=0, kind="animation", looks={"home": styles.starter(KITCHEN)},
    )  # fmt: skip
    assert design["direction"]["style"]["line"] == "bold"
    assert design["direction"]["style"]["fill"] == "watercolour"
    person = next(la for la in design["scenes"][0]["layers"] if la["kind"] == "character")
    assert person["line_color"] == "#112233"


def test_the_look_reaches_the_drawing_and_leaves_the_place_alone() -> None:
    noir, _ = police_design(
        _design({"name": "a", "light": "noir"}), [BEAT], media_count=0, kind="animation", looks={}
    )
    plain, _ = police_design(
        _design({"name": "a"}), [BEAT], media_count=0, kind="animation", looks={}
    )
    assert noir["direction"]["style"]["light"] == "noir"
    # The script decides where and when; a page's look never repaints the walls.
    assert noir["scenes"][0]["background"] == plain["scenes"][0]["background"]


def test_text_reels_have_no_drawing_style() -> None:
    design, _ = police_design(_design({"name": "a"}), [BEAT], media_count=1, kind="text")
    assert "style" not in design["direction"]


def test_the_designer_hears_about_the_home_look_or_the_choice() -> None:
    def prompt(looks: dict[str, Any]) -> str:
        return design_prompt(
            script={}, scenes=[BEAT], kind="animation", recent_looks=[], page=None, looks=looks,
            seed={"movement": "", "layout": "", "motion": ""},
        )  # fmt: skip

    home = styles.starter(KITCHEN)
    assert "warm gouache kitchen" in prompt({"home": home})
    assert "no home look yet" in prompt({})
    assert "The person chose this style" in prompt({"home": home, "chosen": home})


def test_new_looks_are_saved_and_tailored_ones_are_not(db: Database) -> None:
    def keep(asked: dict[str, Any], page: dict[str, Any], designer: str = "claude") -> dict:
        looks = {"home": styles.home(db, page), "chosen": None}
        style = styles.settle(asked, home_look=looks["home"])
        return ReelLine._keep_style(SimpleNamespace(db=db), style, asked, looks, page, designer)

    assert keep({"name": "abyss", "light": "glow"}, OTHER)["from"] == "page"
    assert styles.home(db, OTHER)["name"] == "abyss"  # the first reel made the home look
    keep({"name": "abyss at noon", "light": "golden"}, OTHER)
    assert len(styles.saved(db)) == 1
    assert keep({"name": "horror", "leaves_home": True}, OTHER)["from"] == "new"
    assert {s["name"] for s in styles.saved(db)} == {"abyss", "horror"}
    assert styles.home(db, OTHER)["name"] == "abyss"


def test_the_same_look_is_never_drawn_twice_in_a_row() -> None:
    home = styles.starter(KITCHEN)
    assert home
    last = {k: home[k] for k in styles.CHOICES}
    again = styles.settle({"name": "warm again"}, home_look=home, key="a", recent=[last])
    assert again["body"] != last["body"] and again["face"] != last["face"]
    assert again["fill"] == last["fill"]  # the page is still recognisable
    other = {"name": "chalk", "colours": "lines", "face": "simple", "body": "noodle"}
    assert styles.settle(other, home_look=home, key="a", recent=[last])["body"] == "noodle"
    # The person's own choice stays, however often it is used.
    assert styles.settle(None, chosen=home, recent=[last])["body"] == home["body"]


def test_the_designer_hears_how_the_last_reels_were_drawn() -> None:
    home = styles.starter(KITCHEN)
    told = styles.brief(home, None, [], [{"colours": "mono", "body": "noodle", "face": "ovals"}])
    assert "colours mono, body noodle, face ovals" in told
    assert "last reels" not in styles.brief(home, None, [], [])


def test_a_look_saved_before_looks_had_colours_can_still_be_picked(db: Database) -> None:
    old = {"name": "ink", "look": "bold ink", "ink": "#111111", "line": "bold", "fill": "flat", "light": "soft"}  # fmt: skip
    db.set_setting("visual_style:ink", old)
    chosen = styles.get(db, "ink")
    assert chosen and chosen["colours"] == "natural"
    drawn = styles.settle({"line": "fine", "colours": "mono"}, chosen=chosen)
    assert (drawn["line"], drawn["colours"], drawn["steps"]) == ("bold", "natural", "smooth")
    assert [s["colours"] for s in styles.saved(db)] == ["natural"]
