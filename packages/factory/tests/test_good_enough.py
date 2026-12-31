"""Everyday things come ready drawn, and a reel that isn't good enough says so."""

from __future__ import annotations

from typing import Any

import pytest

from content_lab_factory.reels import explain, good_enough, propmaker, sheet, stock


def _thing(name: str, at: float = 0.0, **more: Any) -> dict[str, Any]:
    return {"is": "thing", "name": name, "thing": name, "at": at, "markup": f"<g {sheet.MARK}/>", **more}


def _reel(*pictures: dict[str, Any], seconds: float = 6.0) -> dict[str, Any]:
    return {"scenes": [{"seconds": seconds, "layers": [{"kind": "explain", "pictures": list(pictures)}, {"kind": "captions"}]}]}


def _one(name: str, at: float = 0.0, **more: Any) -> dict[str, Any]:
    return {"at": at, "how": "one", "items": [_thing(name, at, **more)]}


GOT_IT = {"intention_check": {"lands": 2, "missing": "", "misdrawn": []}}


def test_a_reel_that_was_understood_and_moves_on_is_good_enough() -> None:
    assert good_enough.faults(_reel(_one("tub"), _one("sign", 3.0)), GOT_IT) == []
    assert good_enough.warning([]) == ""


@pytest.mark.parametrize(
    ("design", "seen", "why"),
    [
        (_reel(_one("tub")), {"lands": 1, "missing": "Show the hand. And a sign."}, "only half got it. What was missing: Show the hand."),
        (_reel(_one("tub")), {"lands": None}, "Nobody could check"),
        (_reel(_one("tub")), {"lands": 2, "misdrawn": [3]}, "1 of its drawings was taken for something else"),
        (_reel(_one("offer-sign"), seconds=7.1), {"lands": 2}, "stays up for 7 seconds"),
        (_reel(*(_one("dial-2", at) for at in (0.0, 1.0, 2.0, 3.0))), {"lands": 2}, "picture of the dial comes back 4 times"),
        (_reel(*(_one(n, i, markup="<g/>") for i, n in enumerate(("toast", "dial", "hob")))), {"lands": 2}, "drawn by the weakest AI: dial, hob, toast"),
        (_reel(_one("flux-widget", markup="")), {"lands": 2}, "No drawing for: flux widget"),
    ],
)  # fmt: skip
def test_what_anybody_would_see_holds_it_back(design: dict[str, Any], seen: dict[str, Any], why: str) -> None:
    said = good_enough.warning(good_enough.faults(design, {"intention_check": seen}))
    assert said.startswith("Not good enough to post yet.")
    assert why in said


def test_something_that_happens_halfway_is_something_new() -> None:
    held = _one("kettle", does=[{"at": 3.5, "do": "on"}])
    assert good_enough.faults(_reel(held, seconds=7.1), GOT_IT) == []


def test_the_redesign_is_what_counts() -> None:
    record = {"intention_check": {"lands": 1, "missing": "x"}, "intention_redesign": {"lands": 2}}
    assert good_enough.faults(_reel(_one("tub")), record) == []


def test_everyday_things_are_ready_drawn_under_their_plain_names() -> None:
    for name in ("lemon", "toilet roll", "shopping trolley", "calendar", "purse"):
        art = stock.drawing(name)
        assert art and stock.MARK in art["markup"], name
    assert stock.drawing("hulkbuster helmet") is None


def test_a_plain_thing_costs_nothing_and_one_written_on_is_painted_for_this_reel(factory: Any) -> None:
    class Never:
        def __getattr__(self, name: str) -> Any:
            raise AssertionError(f"asked for {name}")

    plain = {"is": "thing", "name": "lemon", "thing": "lemon", "at": 0.0}
    document = {"scenes": [{"layers": [{"kind": "explain", "pictures": [{"at": 0.0, "how": "one", "items": [plain]}]}]}]}
    explain.furnish(document, looks={}, shelf=propmaker.Shelf(factory.db), writer=Never(), reel_id="REEL_1", look="")
    assert stock.MARK in plain["markup"]
    assert explain._only_ours({"says": "50% OFF"})
    assert not explain._only_ours({"does": [{"do": "shake"}]})


def test_a_salon_cape_is_not_a_heros() -> None:
    assert explain._SALON.sub("apron", "woman sitting in a salon cape") == "woman sitting in a apron"
    assert explain._SALON.sub("apron", "man in a red cape") == "man in a red cape"


TIMED = [(w, 0.4 * i) for i, w in enumerate(["every", "step", "is", "a", "chance", "to", "sell", "you", "something", "you", "did", "not", "come", "in", "for"])]


def test_a_sign_that_stands_too_long_is_seen_from_nearer_by() -> None:
    sign = {"at": 0.0, "how": "one", "items": [_thing("sign", label="offer")]}
    whole, near = explain._go_closer([sign], 7.1, TIMED)
    assert whole["items"][0]["label"] == "offer"
    assert near["zoom"] > 1 and "label" not in near["items"][0]
    assert 1.5 < near["at"] < 5.9


def test_of_two_side_by_side_the_one_being_talked_about_is_left() -> None:
    timed = [(w, 0.4 * i) for i, w in enumerate(["the", "dated", "tub", "is", "safe", "and", "nobody", "will", "touch", "the", "undated", "tub", "ever", "again"])]
    both = {"at": 0.0, "how": "side-by-side", "items": [_thing("a", label="dated"), _thing("b", label="undated")]}
    out = explain._go_closer([both], 6.6, timed)
    assert [it["label"] for it in out[1]["items"]] == ["undated"]


def test_a_door_that_opened_is_still_open_from_nearer_by() -> None:
    door = {"at": 0.0, "how": "one", "items": [_thing("door", does=[{"at": 0.55, "do": "open"}])]}
    near = explain._go_closer([door], 7.1, TIMED)[1]
    assert near["items"][0]["does"] == [{"at": 0.55, "do": "open"}]


def test_what_has_gone_does_not_come_back_from_nearer_by() -> None:
    dust = {"at": 0.0, "how": "one", "items": [_thing("statue", does=[{"at": 0.55, "do": "crumble"}])]}
    assert len(explain._go_closer([dust], 7.1, TIMED)) == 1
