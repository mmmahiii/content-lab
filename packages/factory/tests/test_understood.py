"""Animation reels a stranger can follow (Mahi 2026-12-27, after REEL_0060): the scene plan is read
the way it was meant, ordinary things look ordinary, and a reel nobody understood isn't finished."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from content_lab_factory.reels import (
    canvas,
    casting,
    intent,
    planner,
    propmaker,
    staging,
    storyboard,
)
from content_lab_factory.reels import design as art
from content_lab_factory.reels import line as reel_line
from content_lab_factory.spend import SCENES_CAP_GBP, SCENES_MODEL, SCENES_PURPOSE, SpendBlocked

LOOK = {"name": "riso", "palette": ["#f4ead2", "#e0743c", "#1d2233", "#2f6fa8"]}


def board(scenes: list[dict[str, Any]], cast: list[dict[str, Any]], **more: Any) -> list[Any]:
    raw = {"direction": LOOK, "cast": cast, "scenes": scenes, **more}
    parsed = art.Board.model_validate(raw).model_dump(by_alias=True, exclude_none=True)
    return storyboard.compile_board(parsed)["scenes"]


def layer(scene: dict[str, Any], name: str) -> dict[str, Any]:
    return next(la for la in scene["layers"] if la.get("id") == name)


# ---- the money ----


def _animation(factory: Any, reel: str = "REEL_0009") -> Any:
    factory.db.set_setting(f"reel_brief:{reel}", {"kind": "animation"})
    return factory.spend


def _scenes(guard: Any, gbp: float, **more: Any) -> int:
    asked = {"provider": "anthropic", "model": SCENES_MODEL, "purpose": SCENES_PURPOSE}
    return guard.authorize(**{**asked, "estimate_gbp": gbp, "subject": "REEL_0009", **more})


def test_the_strong_planner_is_off_and_the_limit_holds(factory):
    guard = _animation(factory)
    guard.record(provider="x", model="m", purpose="a", cost_usd=0.1, subject="REEL_0009")  # 7.9p
    assert not guard.strong_scenes and guard.scenes_left_gbp("REEL_0009") == 0
    with pytest.raises(SpendBlocked) as exc:
        _scenes(guard, 0.05)
    assert exc.value.reason == "reel_cap"


def test_switched_on_it_pays_for_the_scene_plan_and_nothing_else(factory):
    guard = _animation(factory)
    guard.record(provider="x", model="m", purpose="a", cost_usd=0.1, subject="REEL_0009")
    left = guard.reel_left_gbp("REEL_0009")
    guard.set_strong_scenes(True)
    assert guard.scenes_left_gbp("REEL_0009") == pytest.approx(SCENES_CAP_GBP)
    for other in ({"purpose": "write"}, {"model": "claude-haiku-5-5"}, {"subject": "REEL_0010", "estimate_gbp": 0.2}):  # fmt: skip
        with pytest.raises(SpendBlocked):
            _scenes(guard, 0.05, **other)
    hold = _scenes(guard, 0.05)
    # What the plan costs is not taken from the rest of the reel, and the allowance runs out.
    assert guard.reel_left_gbp("REEL_0009") == pytest.approx(left)
    with pytest.raises(SpendBlocked):
        _scenes(guard, 0.05)
    guard.release(hold)
    assert guard.status().as_dict()["strong_scenes"] is True


def test_a_text_reel_gets_no_scene_allowance(factory):
    factory.db.set_setting("reel_brief:REEL_0009", {"kind": "text"})
    factory.spend.set_strong_scenes(True)
    assert factory.spend.scenes_left_gbp("REEL_0009") == 0


# ---- stopping ----


def test_only_a_plain_miss_stops_a_reel():
    def after(lands: int | None) -> dict[str, Any]:
        return {"intention_check": {"lands": lands, "stranger": {"point": "unclear"}}}

    said = intent.verdict(after(0), "a cracked laptop held together by a peg")
    assert "don't make sense" in said and "a cracked laptop" in said and "unclear" in said
    assert "draw the same script again" in said
    assert "try a new idea" in intent.verdict(after(0), "x", again=True)
    assert not intent.verdict(after(1), "x") and not intent.verdict(after(None), "x")
    assert not intent.verdict({}, "x")


def test_a_stopped_reel_keeps_its_pictures(tmp_path):
    folder = tmp_path / "REEL_0009"
    look = folder / "plates" / "look"
    look.mkdir(parents=True)
    (look / "1.png").write_bytes(b"x")
    events: list[Any] = []
    line = SimpleNamespace(db=SimpleNamespace(log_event=lambda *a: events.append(a)))
    made = {"board": {"scenes": []}, "design": {"a": 1}, "plates": folder / "plates", "record": {}}
    reel_line.ReelLine._keep_stopped(line, folder, made, "REEL_0009", "why")
    assert (folder / "stopped" / "1.png").is_file() and not (folder / "plates").exists()
    assert json.loads((folder / "design.json").read_text()) == {"a": 1}
    assert events[0][1] == "not_understood"


# ---- reading the plan ----


def test_somebody_called_her_is_still_drawn_doing_it():
    scenes = board(
        [{"beat": 0, "place": "bedroom", "here": ["her @left", "him @right"], "acts": ["0 her wave > him"]}],
        [{"id": "her"}, {"id": "him"}],
    )  # fmt: skip
    people = [la for la in scenes[0]["layers"] if la["kind"] == "character"]
    assert len(people) == 2
    assert any(a["action"] == "wave" for la in people for a in la.get("actions") or [])


def test_a_towel_is_worn():
    man = casting.today("towel", {"id": "man", "skin": "#c98a62"})
    assert man["outfit"] == "skirt" and man["top_color"] == "#c98a62"
    assert casting.today("towel", {"id": "woman", "skin": "#c98a62"})["outfit"] == "robe"


def test_chips_that_fall_on_a_tray_land_on_it():
    cook = [{"id": "cook"}]
    here = ["cook @left holding bag", "baking-tray on counter @centre"]
    scene = {"beat": 0, "place": "kitchen", "here": here, "acts": ["1 fries fall > baking-tray"]}
    chips = layer(board([scene], cook)[0], "fries")
    assert chips["place"] == "baking-tray" and chips["moves"][0]["do"] == "land"


def test_picking_up_means_the_one_in_the_hand():
    here = [
        "cook @left holding limp-fries",
        "golden fries on baking-tray",
        "baking-tray on counter",
    ]
    scene = {"beat": 0, "place": "kitchen", "here": here, "acts": ["0 cook pick-up > fries"]}
    acts = layer(board([scene], [{"id": "cook"}])[0], "cook")["actions"]
    assert acts[0]["target"] == "limp-fries"


def test_food_without_a_place_goes_on_the_counter_and_a_held_thing_hides_nobody():
    here = ["cook @left", "baking-tray on counter @right", "fries @centre", "carrot in hand of cook x1.8"]  # fmt: skip
    scene = board([{"beat": 0, "place": "kitchen", "here": here}], [{"id": "cook"}])[0]
    assert layer(scene, "fries")["place"] == "counter"
    assert layer(scene, "carrot").get("size", 1) <= 1.25


def test_sliding_a_tray_in_is_not_a_playground():
    assert not [n for _, n in staging.things_in("Hands in oven gloves slide the tray into the oven") if n == "slide"]  # fmt: skip
    assert [n for _, n in staging.things_in("A child sits on the slide") if n == "slide"]


# ---- the drawings ----


def test_a_tray_is_never_the_size_of_an_earring():
    w, _h = propmaker._life_size("heaped-tray", 640, 360, cm=10)
    assert w >= 0.8 * float(staging.THINGS["baking-tray"]["w"])
    small = propmaker._life_size("mystery-earring-hoop", 200, 200, cm=3)
    assert max(small) < 120


def test_blank_paper_round_a_drawing_is_cut_off():
    svg = '<svg viewBox="0 0 400 400"><rect x="100" y="100" width="100" height="50" fill="#fff"/></svg>'
    out = propmaker.trimmed({"svg": svg, "w": 400, "h": 400})
    assert out["w"] < 200 and out["h"] < 150


def test_trimming_keeps_the_label_on_the_thing_and_the_whole_curve():
    svg = '<svg viewBox="0 0 400 400"><path d="M100 200 A100 100 0 0 1 300 200 L300 250 L100 250 Z" fill="#fff"/></svg>'  # fmt: skip
    art = {"svg": svg, "w": 400, "h": 400, "words": [120, 210, 100, 30], "face": [120, 210, 90]}
    out = propmaker.trimmed(art)
    assert out["h"] == pytest.approx(158, abs=3)  # y 100 to 250, not 200 to 250
    assert out["words"] == [120, 210, 100, 30]
    assert out["face"][:2] == pytest.approx([24, 114], abs=3)


def test_only_the_opening_has_words_beside_the_captions():
    plan = planner.draft_plan(canvas.open_canvas(canvas.blank_animation()), planner.PlanContext())
    for b in plan.beats:
        b.say, b.text = "She waits.", "stuck"
    beats = planner._captions_only(plan).beats
    assert beats[0].text == "stuck" and not any(b.text for b in beats[1:])


def test_a_smooth_curve_is_trimmed_to_all_of_its_bulge() -> None:
    from content_lab_factory.reels import propmaker

    points = propmaker._points("M100 100 Q150 0 200 100 T300 100 Z")
    assert points and max(y for _, y in points) == 200
    points = propmaker._points("M0 0 C0 10 10 10 10 0 S20 -30 20 0")
    assert points and (10.0, -10.0) in points
