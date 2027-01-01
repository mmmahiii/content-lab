"""What pops up over real clips: the right thing, on its word, and nothing where it would be wrong."""

from __future__ import annotations

import itertools
from pathlib import Path

import pytest
from PIL import Image

from content_lab_factory.reels import footage, pops

MUSLIM = {"status": "confirmed", "source": "Sahih Muslim 782", "line": "That's in Sahih Muslim."}


def _timed(line: str, each: float = 0.35, start: float = 2.0):
    return [[(w, round(start + n * each, 3)) for n, w in enumerate(line.split())]]


def _choose(line: str, seen: str = "", **more):
    timed = _timed(line, more.pop("each", 0.35))
    total = timed[0][-1][1] + 3
    return pops.choose(timed, [total], [{"at": 0.0, "seconds": total, "seen": seen}], lines=[line], **more)


def _names(line: str, **more) -> list[str]:
    return [p["name"] for p in _choose(line, **more)]


def test_every_icon_named_is_stored_with_the_app_and_every_move_is_known():
    drawn = {"clock", "calendar", "clockwise-arrows"}
    for icon, _, _ in pops.library().values():
        assert icon in drawn or (pops.FOLDER / f"{icon}.webp").is_file(), icon
    for name in ("muhammad", "battery", "low-battery", "paper-0", "paper-1", "paper-2"):
        assert (pops.FOLDER / f"{name}.webp").is_file()
    rows = [r for r in (pops.FOLDER / "words.txt").read_text(encoding="utf-8").splitlines() if r and r[0] != "#"]
    assert {r.split(" ")[0] for r in rows} == {icon for icon, _, _ in pops.library().values()}


def test_it_lands_on_its_word_and_goes_with_the_clip():
    line = "You should drink more water when it is hot outside today."
    (p,) = _choose(line)
    at = dict(_timed(line)[0])["water"]
    assert p["name"] == "droplet" and p["good"] and at - 0.3 < p["at"] <= at
    assert pops.SHORTEST <= p["until"] - p["at"] <= pops.LONGEST + 0.4


def test_what_the_clip_shows_isnt_shown_twice_but_a_feeling_is():
    assert _names("Then you pour the milk in.", seen="milk poured into a glass") == []
    assert _names("Then you pour the milk in.", seen="a street at night") == ["glass-of-milk"]
    assert _names("By then you are tired.", seen="tired man on steps") == ["low-battery"]


@pytest.mark.parametrize("line", ["You will never get tired of it.", "It isn't dangerous at all.", "She can't win this one."])
def test_a_word_that_is_denied_gets_no_sign(line):
    assert _names(line) == []


def test_no_sign_for_what_allah_does_and_nothing_unfitting_on_a_page_about_islam():
    assert _names("That is the deed Allah loved.", faith=True) == []
    assert _names("He loved that drink.", faith=True) == ["red-heart"]
    assert _names("They had bacon there.", faith=True) == []
    assert _names("They had bacon there.") == ["bacon"]


def test_the_prophets_name_only_where_he_is_meant():
    assert _names("Someone asked the Prophet, peace be upon him.", faith=True) == ["muhammad"]
    assert _names("The Prophet Musa came. Then the Prophet, peace be upon him, spoke.", faith=True) == []
    assert _names("Musa and the Prophet Muhammad both said so.", faith=True) == ["muhammad"]
    assert _names("Muhammad Ali was the Prophet of boxing.") == []


def test_the_source_is_typed_only_as_the_check_found_it():
    line = "He said so. That's in Sahih Muslim."
    assert [(p["kind"], p["name"]) for p in _choose(line, faith=True, facts=[MUSLIM])] == [("typed", "Sahih Muslim 782")]
    assert _names(line, faith=True, facts=[MUSLIM | {"status": "unsure"}]) == []
    assert _names("He was a Muslim man. " + line, faith=True, facts=[MUSLIM]) == ["Sahih Muslim 782"]


def test_numbers_as_they_are_written_but_not_years_or_references():
    assert _names("It costs 100 pounds now.") == ["£100"]
    assert _names("She lost 100 pounds since then.") == ["100"]  # a weight
    assert _names("About 20 thousand of them came.") == ["20,000"]
    assert _names("About 2.5 thousand of them came.") == []
    assert _names("About 40 percent forget it.") == ["40%"]
    assert _names("Some 3 million people came.") == ["3 million"]
    assert _names("Chapter 1925 is long.") == []


def test_a_day_a_month_or_a_year_is_a_calendar_that_flips_to_it() -> None:
    assert _names("It was built in 1925 by them.") == ["1925"]
    assert _names("You may march on.") == []
    assert _names("It opens every May and closes in August.")[:1] == ["MAY"]
    (p,) = _choose("Allah guided us to Friday.")  # the day is no sign for Him
    assert (p["kind"], p["name"]) == ("day", "FRIDAY")
    assert [pops._before("SUNDAY", n) for n in (1, 6)] == ["SATURDAY", "MONDAY"] and pops._before("JANUARY", 1) == "DECEMBER"


def test_a_small_number_is_shown_with_what_it_counts() -> None:
    assert _names("They were gone for eight months.") == ["8 months"]
    assert _names("It was two or three weeks.") == ["calendar"] and _names("I saw two of them.") == []
    for part in ("twenty five", "ninety nine", "seventy two", "a hundred and six", "a hundred six"):
        assert not any(c.isdigit() for name in _names(f"They waited {part} years.") for c in name), part


def test_money_that_is_not_spent_is_not_shown() -> None:
    assert _names("And it cost you nothing.") == []


def test_a_turn_fills_the_screen_only_when_there_is_time_to_read_it():
    (p,) = _choose("It was fine. However, they left.", each=0.5)
    assert (p["kind"], p["name"]) == ("card", "HOWEVER") and p["until"] - p["at"] == pytest.approx(0.5)
    assert _names("It was fine. But they left.", each=0.2) == []


def test_there_is_room_between_them_and_the_opening_may_have_one():
    line = "coffee milk honey bread egg cheese butter salt garlic onion potato tomato carrot banana lemon rice pizza"
    timed = [[(w, n * 0.6) for n, w in enumerate(line.split())]]
    got = pops.choose(timed, [12.0], [{"at": 0.0, "seconds": 12.0}])
    assert 3 <= len(got) <= 4 and got[0]["at"] < 1.5
    assert all(b["at"] - a["until"] >= pops.BETWEEN - 0.001 for a, b in itertools.pairwise(got))


@pytest.mark.parametrize(
    ("kind", "name", "move"),
    [("name", "muhammad", "slam"), ("typed", "Sahih Muslim 782", "type"), ("card", "HOWEVER", "card"), ("number", "2,500", "count")]
    + [("icon", i, m) for m, i in sorted({m: i for i, m, _ in pops.library().values()}.items())],
)
def test_every_one_can_be_drawn_from_its_first_picture_to_its_last(kind, name, move):
    p = {"kind": kind, "name": name, "move": move, "at": 2.0, "until": 3.5, "good": True}
    for t in (0.0, 0.1, 0.6, 1.45):
        shown = pops.frame(p, t)
        assert shown.size == (pops.WIDTH, pops.HEIGHT)
    words = shown.crop((0, footage.CAPTION_TOP + 60, pops.WIDTH, 1540))
    assert kind == "card" or words.getbbox() is None  # the words being said stay free


def test_the_list_of_pictures_is_as_long_as_the_reel(tmp_path: Path):
    p = {"kind": "icon", "name": "droplet", "move": "rise", "at": 0.5, "until": 0.7}
    listed = pops.draw([p], 2.0, tmp_path)
    lasts = [float(x.split()[1]) for x in listed.read_text().splitlines() if x.startswith("duration")]
    assert sum(lasts) == pytest.approx(2.0, abs=0.001) and len(lasts) == 8
    with Image.open(tmp_path / "pop-0-3.png") as drawn:
        assert drawn.getbbox()
    assert pops.draw([], 2.0, tmp_path) is None
    assert pops.softened([p]).count("gblur") == 3
