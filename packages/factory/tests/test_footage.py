"""Reels over real clips (reels/footage.py): which clip, which moment, and what happens when none fits."""

from __future__ import annotations

import re
import subprocess
import wave
from itertools import pairwise
from pathlib import Path
from typing import ClassVar

import pytest
from PIL import Image, ImageDraw, ImageFilter
from test_narration import _speaker

from content_lab_factory.providers import voice
from content_lab_factory.providers.llm import WriterUnavailable
from content_lab_factory.reels import (
    faith,
    footage,
    history,
    planner,
    pop_sounds,
    pops,
    redo,
    telling,
)
from content_lab_factory.reels.clips import ClipSource, _other_sizes
from content_lab_factory.reels.line import NotUnderstood, ReelError
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.spend import SpendBlocked

LINES = ["Your first pancake is always rubbish.", "The pan is not hot yet, so the batter just sits there and soaks."]
CLIPS = {"kind": "animation", "telling": "clips"}


def _timed(lines: list[str] = LINES) -> tuple[list, list[float]]:
    timed = [[(w, round(0.15 + n * 0.3, 2)) for n, w in enumerate(line.split())] for line in lines]
    return timed, [round(t[-1][1] + 0.5, 2) for t in timed]


def _shots(*rows: tuple[int, str]) -> footage.Shots:
    return footage.Shots(shots=[footage.Shot(line=n, from_words=w, seen=w, searches=[w]) for n, w in rows])


def _placed(seconds: list[float], clips: dict[int, float]) -> list[dict]:
    """Shots of these lengths; those named have a clip this long, used from its start."""

    out, at = [], 0.0
    for n, s in enumerate(seconds):
        clip = {"duration": clips[n], "key": str(n)} if n in clips else None
        out.append({"n": n + 1, "at": at, "seconds": s, "clip": clip, "from": 0.0, "across": 0.5})
        at += s
    return out


# ---- the choice -------------------------------------------------------------------------------------


def test_it_is_narrated_and_nothing_about_it_is_drawn() -> None:
    brief = telling.settled({"kind": "animation", "style": "noir", "quality": "filmed"}, "clips")
    assert brief == CLIPS and telling.informs(brief) and telling.films(brief) and not telling.glows(brief)
    for text in (telling.STORY, telling.MEDIUM, telling.THINK, telling.PICK, telling.critic(planner.writing.CRITIC)):
        told = telling.words(text, brief)
        assert telling.CAN_SHOW not in told and "simple drawings" not in told and "is drawn:" not in told
    assert "real clips" in telling.words(telling.STORY, brief) and "voice_style" in telling.words(telling.STORY, brief)
    assert telling.CAN_SHOW not in telling.ways(brief).think


def test_other_reels_read_what_they_always_did() -> None:
    assert telling.words(telling.STORY, {"kind": "animation", "telling": "informative"}) == telling.STORY


# ---- the shots --------------------------------------------------------------------------------------


def test_a_shot_comes_in_on_its_words_and_they_cover_the_reel() -> None:
    timed, seconds = _timed()
    shots = footage.plan_shots(_shots((1, "Your first pancake"), (1, "always rubbish"), (2, "The pan"), (2, "the batter just")), LINES, timed, seconds)  # fmt: skip
    assert [round(s["at"], 2) for s in shots] == [0.0, 1.3, seconds[0], round(seconds[0] + 0.15 + 7 * 0.3 - 0.05, 2)]
    assert sum(s["seconds"] for s in shots) == pytest.approx(sum(seconds))
    assert shots[1]["says"] == "always rubbish."


def test_words_nobody_says_and_shots_too_short_to_see_are_left_out() -> None:
    timed, seconds = _timed()
    shots = footage.plan_shots(_shots((1, "Your first"), (1, "first pancake"), (1, "a purple elephant"), (2, "The pan")), LINES, timed, seconds)  # fmt: skip
    assert [s["seen"] for s in shots if "something else" not in s["seen"]] == ["Your first", "The pan"]


# ---- when nothing fits ------------------------------------------------------------------------------


def test_a_shot_without_a_clip_carries_on_with_the_one_before_it() -> None:
    shots = _placed([2, 2, 2], {0: 9, 2: 9})
    footage.fill_gaps(shots)
    assert shots[1]["clip"] is shots[0]["clip"] and shots[1]["from"] == 2 and shots[1]["carries"] == 0
    assert footage.shown(shots) == pytest.approx(2 / 3)


def test_a_clip_with_nothing_left_or_seen_twice_gives_way_to_another() -> None:
    shots = _placed([2, 2, 2], {0: 2.1, 2: 9})
    footage.fill_gaps(shots)
    assert shots[1]["carries"] == 2
    shots = _placed([2, 2, 2, 2], {0: 20, 3: 20})
    footage.fill_gaps(shots)
    assert [shots[1]["carries"], shots[2]["carries"]] == [0, 3]


def test_a_shot_whose_clip_is_already_used_sees_it_again_not_something_else() -> None:
    shots = _placed([2.0, 2.0, 2.0, 2.0], {0: 9.0, 1: 9.0, 2: 9.0})
    shots[3]["wish"] = ("0", 5.0)
    footage.fill_gaps(shots)
    assert shots[3]["carries"] == 0 and shots[3]["from"] == 5.0


@pytest.mark.parametrize("across,colour", [(0.1, "red"), (0.62, "blue"), (1.0, "green")])
def test_the_upright_cut_keeps_the_place_that_matters(tmp_path: Path, across: float, colour: str) -> None:
    wide = Image.new("RGB", (640, 360), "black")
    for name, x in (("red", 64), ("blue", 397), ("green", 576)):
        wide.paste(name, (x - 40, 0, x + 40, 360))
    wide.save(tmp_path / "wide.png")
    ffmpeg = "ffmpeg"
    subprocess.run([ffmpeg, "-y", "-v", "error", "-loop", "1", "-i", tmp_path / "wide.png", "-t", "1", "-pix_fmt", "yuv420p", tmp_path / "wide.mp4"], check=True)  # fmt: skip
    footage.cut_piece(tmp_path / "wide.mp4", tmp_path / "up.mp4", start=0.0, frames=3, length=1.0, across=across, close=1.0, ffmpeg=ffmpeg)  # fmt: skip
    subprocess.run([ffmpeg, "-y", "-v", "error", "-i", tmp_path / "up.mp4", "-frames:v", "1", tmp_path / "up.png"], check=True)
    with Image.open(tmp_path / "up.png") as up:
        want = {"red": 0, "green": 1, "blue": 2}[colour]
        middle = [up.convert("RGB").getpixel((x, up.height // 2)) for x in range(0, up.width, 20)]
    assert any(p[want] > 90 and p[want] == max(p) for p in middle)


def test_a_long_shot_changes_on_screen() -> None:
    shots = _placed([5, 2], {0: 9, 1: 9})
    assert [(p["shot"], p["from"], p["close"] > 1) for p in footage.pieces(shots)] == [(0, 0, False), (0, 2.5, True), (1, 0, False)]


# ---- how it looks -----------------------------------------------------------------------------------


def test_an_out_of_focus_picture_is_told_from_a_sharp_one() -> None:
    sharp = Image.effect_noise((1280, 720), 60).convert("RGB")
    assert footage.sharpness(sharp) > footage.BLURRED > footage.sharpness(sharp.filter(ImageFilter.GaussianBlur(14)))


def test_every_word_is_up_while_it_is_said_and_the_words_fit() -> None:
    timed, seconds = _timed()
    chunks = footage.caption_chunks(timed, seconds)
    states = footage.caption_states(chunks, sum(seconds))
    assert states[0][0] == 0 and states[-1][1] == pytest.approx(sum(seconds))
    assert all(a[1] == pytest.approx(b[0]) for a, b in pairwise(states))
    assert " ".join(w for s in states if s[2] for w in [s[2][s[3]]]) == " ".join(LINES).replace(".", "").replace(",", "").lower()
    left, _, right, _ = footage.draw_caption(["internationally", "extraordinary", "misunderstandings"], 1).getbbox()
    assert left > 20 and right < footage.WIDTH - 20


def test_a_wide_clip_is_fetched_big_enough_to_crop_and_small_to_look_at() -> None:
    sizes = {n: {"url": n, "width": w, "height": h, "thumbnail": n} for n, w, h in (("large", 3840, 2160), ("medium", 1920, 1080), ("small", 1280, 720), ("tiny", 640, 360))}  # fmt: skip
    assert _other_sizes(sizes) == {"large": "medium", "small": "tiny", "thumb": "tiny"}


# ---- the whole job ----------------------------------------------------------------------------------


def _library(folder: Path) -> dict[str, dict]:
    """Four little films with something to see in them, and one out of focus."""

    out = {}
    for n, name in enumerate(("pancake", "bin", "pan", "batter", "blurry")):
        picture = Image.effect_noise((640, 360), 90).convert("RGB")
        ImageDraw.Draw(picture).rectangle((200, 80, 440, 280), fill=(40 * n + 40, 90, 200 - 30 * n))
        if name == "blurry":
            picture = picture.filter(ImageFilter.GaussianBlur(16))
        still = folder / f"{name}.jpg"
        picture.save(still)
        film = folder / f"{name}.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(still), "-t", "6", "-r", "15", "-pix_fmt", "yuv420p", str(film)], check=True)  # fmt: skip
        out[name] = {"id": n, "source": "pixabay", "image": still.as_uri(), "file": film.as_uri(), "duration": 6, "url": name}  # fmt: skip
    return out


class _Writer:
    """Answers the three questions, and remembers what it was asked."""

    def __init__(self, *answers: object) -> None:
        self.answers, self.asked = list(answers), []

    def structured(self, **asked: object) -> object:
        self.asked.append(asked)
        return self.answers.pop(0)


def _editor(tmp_path: Path, writer: _Writer, found: dict[str, list[dict]], **more: object) -> footage.Editor:
    return footage.Editor(writer=writer, search=lambda q: found.get(q, []), reel_id="REEL_1", work=tmp_path, ffmpeg="ffmpeg", left=lambda: 1.0, **more)  # fmt: skip


def _open(*marks: tuple[int, int], best: int = 1, ideas: tuple = ()) -> footage.Openings:
    rows = [footage.Rated(row=n, sees="x", stops=s, fits=f) for n, (s, f) in enumerate(marks, 1)]
    return footage.Openings(rows=rows, best=best, ideas=list(ideas))


def _moment(shot: int, row: int, second: int = 0) -> footage.Moment:
    return footage.Moment(shot=shot, row=row, frame=6, across=20, second_row=second, second_frame=3, second_across=70)


def test_it_finds_looks_again_and_cuts_a_reel_to_the_voice(tmp_path: Path) -> None:
    films = _library(tmp_path)
    timed, seconds = _timed()
    writer = _Writer(
        _shots((1, "Your first pancake"), (1, "always rubbish"), (2, "The pan"), (2, "the batter just")),
        footage.Fits(shots=[footage.Fit(shot=1, clips=[1], searches=[]), footage.Fit(shot=2, clips=[], searches=["throwing away food"]), footage.Fit(shot=3, clips=[2, 3], searches=[])]),
        footage.Fits(shots=[footage.Fit(shot=2, clips=[4], searches=[])]),
        footage.Moments(shots=[_moment(1, 1), _moment(2, 2), _moment(3, 3, 4), _moment(4, 1)]),
        _open((8, 8)),
    )
    editor = _editor(tmp_path, writer, {"your first pancake": [films["pancake"]], "the pan": [films["blurry"], films["pan"]], "throwing away food": [films["bin"]]})  # fmt: skip
    shots = editor.choose(LINES, timed, seconds, "pancakes")
    # The blurred one was never offered; the second search found the bin; one clip isn't two shots.
    assert [s["clip"] and s["clip"]["url"] for s in shots] == ["pancake", "bin", "pan", None]
    # The second choice comes with its own moment and place, not the first one's.
    assert [s.get("across") for s in shots] == [0.2, 0.2, 0.7, None] and shots[2]["from"] > 0
    assert "Rows: 4" in writer.asked[3]["prompt"] and "3" not in writer.asked[3]["prompt"].split("Rows: ")[3][:2]
    assert all(0 <= s["from"] <= 6 - s["seconds"] for s in shots if s["clip"])
    sources = footage.fetch_full(shots, tmp_path)
    footage.fill_gaps(shots)
    out = tmp_path / "reel.mp4"
    footage.build(shots, sources, footage.caption_chunks(timed, seconds), None, sum(seconds), tmp_path, out, "ffmpeg")
    told = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-count_packets", "-show_entries", "stream=width,height,nb_read_packets", "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True).stdout  # fmt: skip
    width, height, frames = map(int, told.strip().split(","))
    assert (width, height) == (1080, 1920) and abs(frames - sum(seconds) * 30) <= 1


def test_clips_the_page_just_used_are_not_offered(tmp_path: Path) -> None:
    films = _library(tmp_path)
    editor = _editor(tmp_path, _Writer(), {"pan": [films["pan"], films["bin"]]}, avoid={"pixabay:2"})
    shot = {"searches": ["pan"]}
    editor.find([shot])
    assert shot["found"] == ["pixabay:1"]


def test_a_page_about_islam_says_so_in_every_question(tmp_path: Path) -> None:
    writer = _Writer(_shots())
    _editor(tmp_path, writer, {}, faith=True).choose(LINES, *_timed(), "patience")
    assert "ISLAM" in writer.asked[0]["system"]


def test_names_keep_their_capitals_and_the_first_word_of_a_sentence_does_not() -> None:
    timed, seconds = _timed(["Patience is hard. Allah is with you, and I know London is far."])
    assert " ".join(w for c in footage.caption_chunks(timed, seconds) for w, _ in c) == "patience is hard Allah is with you and I know London is far"
    timed, seconds = _timed(["Aisha reported it. Aisha's words stayed."])
    assert " ".join(w for c in footage.caption_chunks(timed, seconds) for w, _ in c) == "Aisha reported it Aisha's words stayed"


def test_what_a_clip_is_filed_under_can_keep_it_off_an_islam_page() -> None:
    def clip(tags: str) -> dict:
        return {"tags": tags, "url": "https://pixabay.com/videos/x-1/"}

    assert all(faith.clip_fits(clip(t)) for t in ("rain, window, water", "man, walking, street", "mosque, minaret, sky", "mosque, window, light, temple", "salat, mosque, meditation", "woman, hijab, reading"))
    assert not any(faith.clip_fits(clip(t)) for t in ("church, sky", "buddhist, temple", "wine, glass", "woman, beach", "dancing, people", "cross-necklace, christian"))  # fmt: skip
    assert not faith.clip_fits({"tags": "sky", "url": "https://pixabay.com/videos/church-tower-clouds-12/"})


def test_nobody_is_up_while_a_prophet_or_companion_is_spoken_of() -> None:
    said = ["You", "are", "tired.", "The", "Prophet,", "peace", "be", "upon", "him,", "said", "to", "rest.", "He", "meant", "it.", "So", "sleep."]
    assert [w for w, quiet in zip(said, faith.nobody_during(said), strict=True) if quiet] == said[3:15]
    assert not any(faith.nobody_during(["Allah", "is", "with", "the", "patient.", "The", "Prophet's", "mosque", "is", "in", "Madinah."]))
    assert faith.nobody_during(["He", "smiled."], True) == [True, True]
    assert all(faith.nobody_during(["Aisha", "taught", "the", "people.", "She", "shared", "it."]))


def test_an_islam_page_looks_at_every_shot_and_replaces_what_breaks_a_rule(tmp_path: Path) -> None:
    films = _library(tmp_path)
    lines = ["Rain on the window all night.", "The Prophet, peace be upon him, taught patience.", "So breathe and wait."]
    timed, seconds = _timed(lines)
    man, church = {**films["bin"], "tags": "man, street"}, {**films["batter"], "tags": "church"}
    found = {"rain on": [films["pancake"]], "the prophet": [man, films["pan"]], "so breathe": [church, man]}
    writer = _Writer(
        footage.Shots(shots=[footage.Shot(line=n + 1, from_words=q, seen=q, searches=[q]) for n, q in enumerate(found)]),
        footage.Fits(shots=[footage.Fit(shot=1, clips=[1], searches=[]), footage.Fit(shot=2, clips=[3, 2], searches=[]), footage.Fit(shot=3, clips=[3], searches=[])]),
        footage.Moments(shots=[_moment(1, 1), _moment(2, 2), _moment(3, 3)]),
        _open((8, 8)),
        footage.Looked(rows=[footage.Seen(row=1, person=False, wrong=""), footage.Seen(row=2, person=True, wrong=""), footage.Seen(row=3, person=True, wrong="")]),
        footage.Looked(rows=[footage.Seen(row=2, person=False, wrong="")]),
    )  # fmt: skip
    editor = _editor(tmp_path, writer, found, faith=True)
    shots = editor.choose(lines, timed, seconds, "patience")
    assert [s["nobody"] for s in shots] == [False, True, False]
    # The church was never offered, nor the man for the Prophet's line.
    assert {c["url"] for c in editor.clips.values()} == {"pancake", "pan", "bin"}
    assert [s["clip"]["url"] for s in shots] == ["pancake", "pan", "bin"] and "NOBODY" in writer.asked[1]["prompt"]
    sources = footage.fetch_full(shots, tmp_path)
    # Somebody was in the one for his line after all: another without people stands in, and is looked at too.
    assert "somebody is in it" in editor.check(shots, sources)[0]
    assert [s["clip"]["url"] for s in shots] == ["pancake", "pancake", "bin"] and shots[1]["carries"] == 0
    assert "peace be upon him" in writer.asked[-1]["prompt"] and "Row 1" not in writer.asked[-1]["prompt"]


def test_a_shot_that_was_not_looked_at_is_not_used(tmp_path: Path) -> None:
    films = _library(tmp_path)
    editor = _editor(tmp_path, _Writer(footage.Looked(rows=[]), footage.Looked(rows=[])), {}, faith=True)
    shots = _placed([2.0, 2.0], {0: 6.0, 1: 6.0})
    for s in shots:
        s.update(says="x", clip=s["clip"] | {"url": "pan"})
    editor.check(shots, {k: Path(films["pan"]["file"].removeprefix("file://")) for k in "01"})
    assert [s["clip"] for s in shots] == [None, None]


def test_one_refused_clip_does_not_end_the_reel(tmp_path: Path) -> None:
    """REEL_0103: its replacement broke a rule too, and 7p of script and voice went with it."""

    films = _library(tmp_path)
    ok = [footage.Seen(row=1, person=True, wrong=""), footage.Seen(row=2, person=False, wrong="")]
    bad = footage.Seen(row=3, person=False, wrong="a church")
    editor = _editor(tmp_path, _Writer(footage.Looked(rows=[*ok, bad]), footage.Looked(rows=[bad])), {}, faith=True)
    shots = _placed([2.0, 2.0, 2.0], {0: 6.0, 1: 6.0, 2: 6.0})
    for n, s in enumerate(shots, 1):
        s.update(n=n, says="x", nobody=n == 3, clip=s["clip"] | {"url": "pan"})
    gone = editor.check(shots, {k: Path(films["pan"]["file"].removeprefix("file://")) for k in "012"})
    # A moment that was looked at and passed, and never the one with somebody in it.
    assert len(gone) == 2 and shots[2]["carries"] == 1 and shots[2]["from"] == shots[1]["from"]
    assert footage.shown(shots) == pytest.approx(2 / 3)


def _ideas(*names: str) -> list[footage.Idea]:
    return [footage.Idea(seen=n, searches=[n]) for n in names]


def test_the_strongest_of_several_openings_is_used_on_its_best_moment(tmp_path: Path) -> None:
    """REEL_0104 opened on legs on a road, only because that clip was the one that fitted the words."""

    films = _library(tmp_path)
    found = {"legs": [films["pancake"]], "face": [films["bin"]], "crash": [films["pan"]], "rest": [films["batter"]]}
    writer = _Writer(
        footage.Shots(shots=[footage.Shot(line=1, from_words="Your first", seen="legs", searches=["legs"]), footage.Shot(line=2, from_words="The pan", seen="rest", searches=["rest"])], openings=_ideas("face", "crash")),
        footage.Fits(shots=[footage.Fit(shot=n, clips=[c], searches=[]) for n, c in ((1, 1), (2, 2), (101, 3), (102, 4))]),
        footage.Moments(shots=[_moment(1, 1), _moment(2, 2), _moment(101, 3), _moment(102, 4)]),
        _open((3, 9), (9, 8), (9, 2), best=2),
    )  # fmt: skip
    editor = _editor(tmp_path, writer, found)
    timed, seconds = _timed()
    shots = editor.choose(LINES, timed, seconds, "pancakes")
    assert "Shot 101" in writer.asked[1]["prompt"] and "OPENING" in writer.asked[2]["prompt"]
    assert "Your first pancake" in writer.asked[3]["prompt"] and len(writer.asked[3]["images"]) == 1
    assert shots[0]["clip"]["url"] == "bin" and [p["key"] for p in shots[0]["spare"]] == ["pixabay:0", "pixabay:2"]
    assert len(editor.opening["considered"]) == 3 and editor.opening["stops"] == 9


def test_a_clip_the_opening_leaves_goes_to_the_shot_that_asked_for_it(tmp_path: Path) -> None:
    """Nan's potatoes "already collapsing" were a cabbage: the opening had held on to the pot it didn't use."""

    films = _library(tmp_path)
    writer = _Writer(
        footage.Shots(shots=[footage.Shot(line=1, from_words="Your first", seen="pot", searches=["pot"]), footage.Shot(line=2, from_words="The pan", seen="pot", searches=["pot"])], openings=_ideas("face")),
        footage.Fits(shots=[footage.Fit(shot=n, clips=[c], searches=[]) for n, c in ((1, 1), (2, 1), (101, 2))]),
        footage.Moments(shots=[_moment(1, 1), _moment(2, 1), _moment(101, 2)]),
        _open((3, 9), (9, 8), best=2),
    )  # fmt: skip
    timed, seconds = _timed()
    shots = _editor(tmp_path, writer, {"pot": [films["pan"]], "face": [films["bin"]]}).choose(LINES, timed, seconds, "pancakes")
    assert [s["clip"]["url"] for s in shots[:2]] == ["bin", "pan"]


def test_weak_openings_send_it_looking_for_others(tmp_path: Path) -> None:
    films = _library(tmp_path)
    found = {"legs": [films["pancake"]], "face": [films["bin"]]}
    writer = _Writer(
        footage.Shots(shots=[footage.Shot(line=1, from_words="Your first", seen="legs", searches=["legs"])]),
        footage.Fits(shots=[footage.Fit(shot=1, clips=[1], searches=[])]),
        footage.Moments(shots=[_moment(1, 1)]),
        _open((3, 9), ideas=_ideas("face")),
        footage.Fits(shots=[footage.Fit(shot=301, clips=[2], searches=[])]),
        footage.Moments(shots=[_moment(301, 1)]),
        _open((3, 9), (8, 8), best=2),
    )
    editor = _editor(tmp_path, writer, found)
    [shot, *_] = editor.choose(LINES[:1], _timed(LINES[:1])[0], [2.0], "pancakes")
    assert shot["clip"]["url"] == "bin" and not writer.answers


def test_a_clip_that_shows_something_else_is_replaced_by_a_new_search(tmp_path: Path) -> None:
    """A bench for "we're bent over", clouds for "you do get tired": REEL_0104."""

    films = _library(tmp_path)
    writer = _Writer(
        footage.Looked(rows=[footage.Seen(row=1, person=False, wrong=""), footage.Seen(row=2, person=False, wrong="", shows=0, searches=["tired man"])]),
        footage.Fits(shots=[footage.Fit(shot=2, clips=[1], searches=[])]),
        footage.Moments(shots=[_moment(2, 1)]),
        footage.Looked(rows=[footage.Seen(row=2, person=True, wrong="")]),
    )  # fmt: skip
    editor = _editor(tmp_path, writer, {"tired man": [films["bin"]]})
    shots = _placed([2.0, 2.0], {0: 6.0, 1: 6.0})
    for n, s in enumerate(shots, 1):
        s.update(n=n, says="x", seen="y", searches=["z"], clip=s["clip"] | {"url": "pan"})
    sources = {k: Path(films["pan"]["file"].removeprefix("file://")) for k in "01"}
    gone = editor.check(shots, sources)
    assert shots[1]["clip"]["url"] == "bin" and shots[1]["clip"]["key"] in sources and shots[1].get("carries") is None
    assert "doesn't show" in gone[0] and "rule below" not in writer.asked[0]["system"]


def test_no_picture_stays_up_too_long() -> None:
    words = ["He", "said", "the", "one", "that", "is", "done", "all", "the", "time", "even", "if", "it", "is", "small"]
    timed, seconds = [[(w, n * 0.45) for n, w in enumerate(words)]], [6.9]
    shots = footage.plan_shots(_shots((1, "He said")), [" ".join(words)], timed, seconds)
    assert len(shots) >= 3 and max(s["seconds"] for s in shots) <= footage.LONGEST
    assert sum(s["seconds"] for s in shots) == pytest.approx(6.9) and " ".join(s["says"] for s in shots) == " ".join(words)
    # Nor does the clip beside a gap, when another one can be had.
    shots = _placed([2.5, 2.5, 2.5, 2.5], {0: 20, 1: 20, 3: 20})
    shots[0]["clip"]["key"] = shots[1]["clip"]["key"] = "same"
    footage.fill_gaps(shots)
    assert shots[2]["carries"] == 3


class _Everything(footage.Editor):
    """Real in all but the AI: a shot a line, and any clip in turn shows it."""

    fits = True

    def ask(self, purpose, system, prompt, output, images=(), **_):
        rows = [r for r in prompt.split("\n") if r.startswith(("Line", "Shot"))]
        if output is footage.Shots:
            words = [r.split(": ", 1)[1] for r in rows]
            return output(shots=[footage.Shot(line=n, from_words=w[:12], seen=w, searches=["any"]) for n, w in enumerate(words, 1)])  # fmt: skip
        if output is footage.Fits:
            return output(shots=[footage.Fit(shot=n, clips=[n] if self.fits else [], searches=[]) for n in range(1, len(rows) + 1)])  # fmt: skip
        if output is footage.Openings:
            return _open((8, 8))
        if output is footage.Looked:
            rows = [r for r in prompt.split("\n") if r.startswith("Row")]
            return output(rows=[footage.Seen(row=n, person=False, wrong="") for n in range(1, len(rows) + 1)])
        return output(shots=[_moment(n, n) for n in range(1, len(rows) + 1)])


@pytest.fixture()
def make(factory, tmp_path: Path, monkeypatch):
    films = [v for k, v in _library(tmp_path).items() if k != "blurry"]
    films = [v | {"user": "Ann", "source_name": "Pixabay"} for v in films]
    monkeypatch.setattr(footage, "Editor", _Everything)
    monkeypatch.setattr(voice, "build_voice", lambda config: _speaker(1.5))
    monkeypatch.setattr(ClipSource, "find", lambda self, q: films)
    template = factory.templates.create(name="Clips", spec=SOFT_LUXURY_POV)

    def run(key: str = "k") -> dict:
        factory.config.env["PIXABAY_API_KEY"] = key
        [rid] = factory.line.queue(template_id=template["id"], run=False, brief=dict(CLIPS))
        return factory.line.make(rid)

    return run


def test_the_line_makes_one_without_drawing_or_buying_a_picture(factory, make) -> None:
    reel = make()
    design = reel["recipe"]["design"]
    assert design["rendered"] and design["footage"] and design["shown"] == 1, reel["error"]
    folder = factory.config.files_dir / "reels" / reel["id"]
    assert (folder / "reel.mp4").stat().st_size > 10_000 and (folder / "cover.jpg").exists()
    # What pops up is heard, and the opening and some cuts; each is on the record.
    up = {x["name"].replace("-", " ") for x in design["extras"]}
    heard = {x["reason"].rsplit(": ", 1)[1] for x in reel["recipe"]["sound"]["sounds"]}
    assert up and heard & up and "opening" in heard and heard <= up | {"opening", "the cut", "hit", *pop_sounds._listed()[1]}
    # Where each clip came from is on record, and the page's next reel leaves them alone.
    used = [a for a in factory.bank.uses_in_reels([reel["id"]]) if factory.bank.require(a)["kind"] == "clip"]
    assert {factory.bank.require(a)["rights"]["credit"] for a in used} == {"Ann"}
    assert all("Pixabay" in factory.bank.require(a)["rights"]["licence"] for a in used)


def test_its_voice_alone_can_be_heard_without_another_reel(factory, make, monkeypatch) -> None:
    reel = make()
    line, folder = factory.line, factory.config.files_dir / "reels" / reel["id"]
    takes = factory.config.files_dir / "voice-takes" / reel["id"]
    film = (folder / "reel.mp4").read_bytes()
    spent = line._spent(reel["id"])
    # The recordings were kept, so it costs nothing.
    assert line.read_aloud(reel["id"])["cost_gbp"] == 0
    # A reel from before they were has to be read again, once.
    for old in takes.glob("*.raw"):
        old.unlink()
    assert line.read_aloud(reel["id"])["cost_gbp"] > 0 and line._spent(reel["id"]) > spent
    assert line.read_aloud(reel["id"])["cost_gbp"] == 0
    with wave.open(str(folder / "voice.wav")) as w:
        assert w.getnframes() / w.getframerate() > 1.5
    assert (folder / "reel.mp4").read_bytes() == film and line.require(reel["id"])["status"] == reel["status"]
    assert len(factory.db.all("SELECT id FROM reels")) == 1
    monkeypatch.setattr(voice, "build_voice", lambda config: None)
    with pytest.raises(ReelError, match="no narrator"):
        line.read_aloud(reel["id"])


def test_a_finished_reel_gets_another_voice_and_nothing_else(factory, make) -> None:
    first = make()
    line = factory.line
    [made] = redo.redo(line, [first["id"]], run=False, same_clips=True)["made"]
    reel = line.make(made["id"])
    folder = factory.config.files_dir / "reels" / reel["id"]
    spent, film = len(factory.db.all("SELECT * FROM spend")), (folder / "reel.mp4").read_bytes()

    def picture(path: Path) -> bytes:
        return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v", "-c", "copy", "-f", "md5", "-"], capture_output=True, check=True).stdout

    looked = line.new_voice(reel["id"], first["id"], check=True)
    assert looked["same_sounds"] and looked["most_off"] < 0.05 and (folder / "reel.mp4").read_bytes() == film
    line.new_voice(reel["id"], first["id"])
    assert (folder / "reel-first-voice.mp4").read_bytes() == film != (folder / "reel.mp4").read_bytes()
    assert picture(folder / "reel.mp4") == picture(folder / "reel-first-voice.mp4")
    after = line.require(reel["id"])
    assert after["recipe"]["narration"]["read_in"] == first["id"] and after["status"] == reel["status"]
    assert after["recipe"]["sound"] == reel["recipe"]["sound"] and len(factory.db.all("SELECT * FROM spend")) == spent
    # A recording that is gone is never bought here, and an approved reel is left alone.
    for take in (factory.config.files_dir / "voice-takes" / first["id"]).iterdir():
        take.unlink()
    with pytest.raises(ReelError, match="isn't kept"):
        line.new_voice(reel["id"], first["id"])
    assert len(factory.db.all("SELECT * FROM spend")) == spent
    line._set(reel["id"], status="approved")
    with pytest.raises(ReelError, match="approved"):
        line.new_voice(reel["id"], first["id"])


def test_it_stops_when_the_library_has_nothing_that_fits(make, monkeypatch) -> None:
    monkeypatch.setattr(_Everything, "fits", False)
    with pytest.raises(NotUnderstood, match="Try Informative"):
        make()


def test_a_reel_its_clips_stopped_keeps_its_script_and_one_limit(factory, make, monkeypatch) -> None:
    monkeypatch.setattr(_Everything, "fits", False)
    with pytest.raises(NotUnderstood):
        make()
    line = factory.line
    [row] = factory.db.all("SELECT id FROM reels")
    old = row["id"]
    line._set(old, status="failed")
    assert "clips_stopped" in {e["kind"] for e in factory.db.events_for(old)}
    monkeypatch.setattr(factory.spend, "spent_on", lambda s, *a: 0.0726 if s == old and not a else 0.0)
    assert redo.most_gbp(line, line.get(old)) == pytest.approx(factory.spend.reel_cap_of(old) - 0.0726)
    [made] = redo.redo(line, [old], run=False)["made"]
    assert line._script_to_draw_again(made["id"])["beats"] == line.get(old)["plan"]["beats"]
    # An opening that was written again may have taken the next line's words.
    plan = line.get(old)["plan"]
    plan["beats"][1]["say"] = "Small deeds done every day win."
    plan["beats"][0]["say"] = "First words. And small deeds done every day win."
    line._set(old, plan=plan)
    factory.db.log_event(old, "opening_read", {"looks": [{"clear": False}, {"clear": True}]})
    assert line._script_to_draw_again(made["id"])["beats"][0]["say"] == "First words."
    left = pytest.approx(factory.spend.reel_cap_of(old) - 0.0726)
    assert factory.spend.reel_left_gbp(made["id"]) == left
    # A third go counts the first one too, not only the one just before it.
    factory.db.set_setting("script_from:REEL_9999", made["id"])
    assert factory.spend.spent_before("REEL_9999") == pytest.approx(0.0726)
    # Drawn again and stopped again, it writes a new script, unless a person pays for finishing it.
    line._script_to_draw_again(made["id"])
    line._set(made["id"], status="failed", plan=line.get(old)["plan"])
    assert not redo.drawn_again(line, [line.get(made["id"])])
    cap = factory.spend.reel_cap_of(made["id"])
    [more] = redo.redo(line, [made["id"]], run=False, more_gbp=0.02)["made"]
    assert line._script_to_draw_again(more["id"])
    # Exactly what was said yes to, whatever was left.
    assert factory.spend.reel_left_gbp(more["id"]) == pytest.approx(0.02)
    # That yes was for one go: the next plain redo writes a new script, with its own limit.
    line._set(more["id"], status="failed", plan=line.get(old)["plan"])
    assert not redo.drawn_again(line, [line.get(more["id"])])
    line._set(more["id"], status="ready")
    with pytest.raises(ReelError, match="stopped or weak"):
        redo.redo(line, [more["id"]], run=False, more_gbp=0.02)
    # A finished one whose pictures were weak can have another go too, over the limit, and no further.
    line._set(more["id"], status="needs_look")
    factory.db.log_event(more["id"], "pictures_poor", {})
    monkeypatch.setattr(factory.spend, "spent_on", lambda s, *a: {old: 0.0726, more["id"]: 0.05}.get(s, 0.0) if not a else 0.0)
    [last] = redo.redo(line, [more["id"]], run=False, more_gbp=0.03)["made"]
    assert line._script_to_draw_again(last["id"])
    assert factory.spend.reel_left_gbp(last["id"]) == pytest.approx(0.03) and cap < 0.0726 + 0.05
    # Redone once more without a yes, it isn't given that money again, and the price shown says so.
    assert not redo.drawn_again(line, [line.get(more["id"])]) and redo.most_gbp(line, line.get(more["id"])) == cap
    line._set(last["id"], status="needs_look")
    [plain] = redo.redo(line, [more["id"]], run=False)["made"]
    assert line._script_to_draw_again(plain["id"]) is None


def test_a_finished_reel_is_cut_again_from_the_same_clips_for_nothing(factory, make, monkeypatch) -> None:
    first = make()
    was = first["recipe"]["design"]["shots"]
    line = factory.line
    monkeypatch.setattr(footage.Editor, "ask", lambda *a, **k: pytest.fail("nobody is asked anything"))
    up = {"word": "love", "kind": "icon", "name": "red-heart", "move": "beat", "at": 2.0, "until": 3.5}
    monkeypatch.setattr(pops, "choose", lambda *a, **k: [up])
    # The voice is heard later than was guessed the first time.
    real = line._word_times
    monkeypatch.setattr(line, "_word_times", lambda *a: [(w, at + 0.2) for w, at in real(*a)])
    [made] = redo.redo(line, [first["id"]], run=False, same_clips=True)["made"]
    assert factory.spend.reel_left_gbp(made["id"]) == pytest.approx(0)
    again = line.make(made["id"])
    design = again["recipe"]["design"]
    assert design["cut_again"] == first["id"] and design["rendered"], again["error"]
    assert [(s["clip"], s["says"]) for s in design["shots"]] == [(s["clip"], s["says"]) for s in was]
    assert again["plan"]["beats"] == first["plan"]["beats"] and factory.spend.spent_on(made["id"]) == 0
    assert (factory.config.files_dir / "reels" / made["id"] / "reel.mp4").exists()
    # What pops up is heard, and it is on the reel's record.
    assert {"opening"} < {x["reason"].rsplit(": ", 1)[1] for x in again["recipe"]["sound"]["sounds"]}
    # It looks like the one it takes the place of, and that is no repeat.
    assert again["status"] == "ready", again["error"]
    line._set(made["id"], status="failed", recipe={})
    with pytest.raises(ReelError, match="finished"):
        redo.redo(line, [made["id"]], run=False, same_clips=True)


def test_shots_move_to_where_their_words_are_heard() -> None:
    was = [{"says": q, "see": "x", "searches": [], "across": 0.5} for q in ("Your first pancake", "is always rubbish.", LINES[1])]
    timed, seconds = _timed(["Your first pancake is always rubbish.", LINES[1]])
    timed[0][3] = ("is", 1.9)
    shots = footage.on_the_words(was, timed, seconds)
    assert [round(s["at"], 2) for s in shots] == [0, 1.85, seconds[0]]
    assert sum(s["seconds"] for s in shots) == pytest.approx(sum(seconds))
    with pytest.raises(ValueError, match="same words"):
        footage.on_the_words(was[:2], timed, seconds)


def test_without_a_library_key_nothing_is_paid_for(make) -> None:
    with pytest.raises(ReelError, match="Pixabay key"):
        make("")


def test_its_price_is_kept_apart_from_drawn_reels() -> None:
    assert history._kind({"rendered": True, "kind": "animation", "footage": True}) == history.CLIPS
    assert history._kind({"rendered": True, "kind": "animation"}) == "animation"


def test_an_opening_a_stranger_cannot_place_loses_to_one_they_can(tmp_path):
    asked = []

    def stranger(paths):
        asked.append(paths)
        return {"clear": len(asked) == 2, "took_it_as": "sport", "saw": "a cheetah", "missing": "the Quran"}

    editor = footage.Editor(
        writer=None, search=lambda _: [], reel_id="r", work=tmp_path, ffmpeg="ffmpeg", left=lambda: 1.0, stranger=stranger
    )
    cheetah, book, other = {"key": "a"}, {"key": "b"}, {"key": "c"}
    frames = {n: [Image.new("RGB", (36, 64))] * 4 for n in (1, 2, 3)}
    rated = [cheetah, book, other]
    assert editor._told(rated, tmp_path, frames, rated) is book
    assert len(asked) == 2 and "read" not in other
    # What was already asked isn't paid for twice.
    assert editor._told(rated, tmp_path, frames, rated) is book and len(asked) == 2


def test_other_openings_that_cannot_be_paid_for_keep_the_strongest(tmp_path):
    from content_lab_factory.spend import SpendBlocked

    editor = footage.Editor(writer=None, search=lambda _: [], reel_id="r", work=tmp_path, ffmpeg="ffmpeg", left=lambda: 0.0)

    def ask(*_, **__):
        raise SpendBlocked("no money", reason="reel_cap")

    editor.ask = ask
    assert editor._other_openings({"says": "x"}, "y", {"missing": "", "saw": "", "took_it_as": ""}) == []


def test_when_no_stranger_can_place_an_opening_others_are_looked_for(tmp_path: Path) -> None:
    """The cheetah of REEL_0104 had the best marks, and nobody could tell that the video was about Islam."""

    films = _library(tmp_path)
    found = {"cheetah": [films["pancake"]], "mosque": [films["pan"]], "rest": [films["batter"]]}
    writer = _Writer(
        footage.Shots(shots=[footage.Shot(line=1, from_words="Your first", seen="cheetah", searches=["cheetah"]), footage.Shot(line=2, from_words="The pan", seen="rest", searches=["rest"])]),
        footage.Fits(shots=[footage.Fit(shot=n, clips=[n], searches=[]) for n in (1, 2)]),
        footage.Moments(shots=[_moment(1, 1), _moment(2, 2)]),
        _open((9, 9)),
        footage.Shots(shots=[], openings=_ideas("mosque")),
        footage.Fits(shots=[footage.Fit(shot=301, clips=[3], searches=[])]),
        footage.Moments(shots=[_moment(301, 1)]),
        _open((9, 9), (7, 9)),
    )  # fmt: skip
    looked = []

    def stranger(paths: list[Path]) -> dict:
        looked.append([Image.open(p).size for p in paths])
        clear = len(looked) > 1
        return {"clear": clear, "words_clear": True, "took_it_as": "animals", "saw": "a cheetah", "missing": "a mosque", "picture_helps": clear}

    editor = _editor(tmp_path, writer, found, stranger=stranger)
    timed, seconds = _timed()
    shots = editor.choose(LINES, timed, seconds, "faith", ["a hand putting a coin in a charity box", ""])
    assert writer.asked[0]["prompt"].count("The writer's pictures: a hand putting a coin") == 1 == writer.asked[0]["prompt"].count("writer's")
    assert shots[0]["clip"]["url"] == "pan" and editor.opening["read"]["clear"]
    # The start and a second in, upright, and nothing is asked about twice.
    assert looked == [[(360, 640)] * 2] * 2
    assert "a mosque" in writer.asked[4]["prompt"] and not writer.answers


@pytest.mark.parametrize("trouble", ["nothing found", "a bug"])
def test_looking_for_a_better_opening_never_loses_the_reel(tmp_path: Path, monkeypatch, trouble: str) -> None:
    """REEL_0105 had 8p of script, voice and clips, and stopped because the other openings it searched for had no clip."""

    films = _library(tmp_path)
    found = {"cheetah": [films["pancake"]], "mosque": [films["pan"]], "rest": [films["batter"]]}
    writer = _Writer(
        footage.Shots(shots=[footage.Shot(line=1, from_words="Your first", seen="cheetah", searches=["cheetah"]), footage.Shot(line=2, from_words="The pan", seen="rest", searches=["rest"])]),
        footage.Fits(shots=[footage.Fit(shot=n, clips=[n], searches=[]) for n in (1, 2)]),
        footage.Moments(shots=[_moment(1, 1), _moment(2, 2)]),
        _open((3, 3), ideas=tuple(_ideas("mosque"))),
        footage.Fits(shots=[footage.Fit(shot=301, clips=[], searches=[])]),
    )  # fmt: skip
    editor = _editor(tmp_path, writer, found)
    if trouble == "a bug":
        monkeypatch.setattr(editor, "find", lambda shots, real=editor.find: real(shots) if shots[0]["n"] < 300 else {}["x"])
    timed, seconds = _timed()
    shots = editor.choose(LINES, timed, seconds, "pancakes")
    assert shots[0]["clip"]["url"] == "pancake" and editor.opening["clip"] == "pancake"


class _Priced:
    """Answers everything as badly as it can (weak openings, refused clips) and charges what REEL_0106 paid."""

    cost: ClassVar = {"plan_shots": 0.0011, "spot_clips": 0.0019, "cut_clips": 0.0028, "choose_opening": 0.0009, "other_openings": 0.001, "check_clips": 0.0015}

    def __init__(self, left: float) -> None:
        self.left, self.asked = left, []

    def structured(self, *, purpose: str, prompt: str, **_: object) -> object:
        if self.left < self.cost[purpose]:
            raise SpendBlocked("no money", reason="reel_cap")
        self.left -= self.cost[purpose]
        self.asked.append(purpose)
        shots = [int(n) for n in re.findall(r"^Shot (\d+)", prompt, re.MULTILINE)]
        rows = [int(n) for n in re.findall(r"^Row (\d+)", prompt, re.MULTILINE)]
        if purpose == "plan_shots":
            return footage.Shots(shots=[footage.Shot(line=n + 1, from_words=" ".join(q.split()[:2]), seen=q, searches=[q]) for n, q in enumerate(LINES)], openings=_ideas("i"))
        if purpose == "spot_clips":
            return footage.Fits(shots=[footage.Fit(shot=n, clips=[(n - 1) % 4 + 1], searches=["again"]) for n in shots])
        if purpose == "cut_clips":
            return footage.Moments(shots=[_moment(n, k) for k, n in enumerate(shots, 1)])
        if purpose == "choose_opening":
            return _open(*[(3, 3)] * len(rows), ideas=tuple(_ideas("another")))
        if purpose == "other_openings":
            return footage.Shots(shots=[], openings=_ideas("another"))
        return footage.Looked(rows=[footage.Seen(row=n, person=False, wrong="a church" if n == rows[-1] and n > 1 else "") for n in rows])


@pytest.mark.parametrize("left", [0.0095, 0.012, 0.0135, 0.015, 0.0165, 0.018, 0.019, 0.02, 0.022, 0.024, 0.03])
def test_money_for_the_last_look_is_kept_back(tmp_path: Path, left: float) -> None:
    """REEL_0106 spent 1.8p looking for better clips and stopped 0.1p short of the check its page needs."""

    films = _library(tmp_path)
    every = [films[n] for n in ("pancake", "bin", "pan", "batter")]
    writer = _Priced(left)
    editor = footage.Editor(writer=writer, search=lambda _: every, reel_id="r", work=tmp_path, ffmpeg="ffmpeg", left=lambda: writer.left, faith=True)
    timed, seconds = _timed()
    shots = editor.choose(LINES, timed, seconds, "x")
    sources = footage.fetch_full(shots, tmp_path)
    footage.fill_gaps(shots)
    editor.check(shots, sources)
    assert "check_clips" in writer.asked and all(s.get("clip") for s in shots) and writer.left >= 0


def test_a_spare_opening_is_fetched_when_the_search_beside_it_cannot_be_paid_for(tmp_path: Path, monkeypatch) -> None:
    films = _library(tmp_path)
    editor = _editor(tmp_path, _Writer(), {}, faith=True)
    editor.clips = {"pan": {**films["pan"], "key": "pan"}}
    first, other = {"n": 1, "seconds": 1.0, "again": [], "spare": [{"key": "pan", "from": 0.0, "across": 0.5}]}, {"n": 2, "seconds": 1.0, "again": ["x"], "searches": [], "seen": "x"}

    def broke(*_: object) -> None:
        raise SpendBlocked("no money", reason="reel_cap")

    monkeypatch.setattr(editor, "hunt", broke)
    sources: dict[str, Path] = {}
    editor.replace([first, other], [first, other], sources)
    assert first["clip"]["key"] == "pan" and sources["pan"].is_file() and not other.get("clip")


def test_the_longest_shot_can_be_covered_by_a_shorter_moment_twice() -> None:
    shots = _placed([2.0, 3.0], {0: 6.0})
    footage.fill_with_checked(shots)
    parts = footage.pieces(shots)[1:]
    # Only the frames that were looked at, the second time closer.
    assert [p["from"] for p in parts] == [shots[0]["from"]] * 2 and all(p["seconds"] == 1.5 for p in parts)
    assert [p["close"] for p in parts] == [1.0, 1.22]


def test_openings_left_over_go_where_no_clip_fits(tmp_path: Path) -> None:
    """REEL_0107 had a minaret, a Quran and a lit window to hand, and showed the same water and plant twice."""

    editor = _editor(tmp_path, _Writer(), {}, faith=True)
    tags = {"used": "", "man": "man, praying", "minaret": "mosque", "gone": "mosque", "quran": "book", "brief": "mosque"}
    editor.clips = {k: {"source": "pixabay", "url": k, "tags": v, "duration": 1.0 if k == "brief" else 9.0} for k, v in tags.items()}
    editor.of_subject = [{"key": k, "from": 8.0, "across": 0.4, "seen": k} for k in tags]
    editor.refused = {"gone"}
    shots = [{"seconds": 2.0, "clip": {"key": "used"}}, {"seconds": 2.0, "nobody": True}, {"seconds": 2.0}, {"seconds": 2.0}, {"seconds": 2.0}]
    editor.borrow(shots[1:], shots)
    assert [(s.get("clip") or {}).get("key") for s in shots] == ["used", "minaret", "man", "quran", None]
    assert shots[1]["from"] == pytest.approx(6.9) and not shots[1].get("loose")
    # Who said it can't be filmed, so a mosque is right there. Over other words it is only about the subject.
    assert footage.shown(shots) == pytest.approx(2 / 5)


def test_words_that_cannot_be_filmed_do_not_lose_their_picture(tmp_path: Path) -> None:
    films = _library(tmp_path)
    rows = [footage.Seen(row=n, person=False, wrong="", shows=0) for n in (1, 2)]
    editor = _editor(tmp_path, _Writer(footage.Looked(rows=rows), footage.Looked(rows=rows)), {}, faith=True)
    shots = _placed([2.0, 2.0], {0: 6.0, 1: 6.0})
    for n, s in enumerate(shots, 1):
        s.update(n=n, says="x", nobody=n == 1, clip=s["clip"] | {"url": f"clip {n}"})
    gone = editor.check(shots, {k: Path(films["pan"]["file"].removeprefix("file://")) for k in "01"})
    assert gone == ["clip 2: doesn't show what is said"] and shots[0].get("carries") is None


def test_one_unreadable_answer_does_not_end_the_reel(tmp_path: Path) -> None:
    asked = []

    class Garbled:
        def structured(self, **_: object) -> object:
            asked.append(1)
            if len(asked) != 2:
                raise WriterUnavailable("not an answer")
            return "fine"

    editor = _editor(tmp_path, Garbled(), {})
    assert editor.ask("spot_clips", "", "", footage.Fits) == "fine"
    with pytest.raises(WriterUnavailable):
        editor.ask("spot_clips", "", "", footage.Fits)
    assert len(asked) == 4


def test_the_picture_does_not_change_inside_peace_be_upon_him() -> None:
    lines = ["Then one day the Prophet, peace be upon him, was asked which deed is loved the most."]
    timed, seconds = _timed(lines)
    asked = _shots((1, "Then one day"), (1, "be upon him"), (1, "was asked"))
    starts = [s["says"].split()[0].lower() for s in footage.plan_shots(asked, lines, timed, seconds)]
    assert "was" in starts and not {"peace", "be", "upon", "him,"} & set(starts)


def test_the_planner_hears_on_which_words_nobody_may_be_seen(tmp_path: Path) -> None:
    lines = ["Small deeds count.", "The Prophet, peace be upon him, loved them.", "So pick one."]
    writer = _Writer(_shots())
    _editor(tmp_path, writer, {}, faith=True).choose(lines, *_timed(lines), "deeds", ["", "a woman unrolls a prayer mat", ""])
    assert writer.asked[0]["prompt"].count("NOBODY") == 1
    assert "NOBODY while this is said: The Prophet, peace be upon him, loved them." in writer.asked[0]["prompt"]


def test_a_picture_of_the_subject_comes_before_a_clip_seen_twice(tmp_path: Path) -> None:
    films = _library(tmp_path)
    writer = _Writer(
        footage.Shots(shots=[footage.Shot(line=1, from_words="Your first", seen="p", searches=["p"]), footage.Shot(line=2, from_words="The pan", seen="odd", searches=["odd"])],
                      subject=[footage.Idea(seen="batter in a bowl", searches=["batter"])]),
        footage.Fits(shots=[footage.Fit(shot=1, clips=[1], searches=[]), footage.Fit(shot=201, clips=[2], searches=[])]),
        footage.Moments(shots=[_moment(1, 1), _moment(201, 2)]),
        _open((8, 8)),
    )  # fmt: skip
    shots = _editor(tmp_path, writer, {"p": [films["pancake"]], "batter": [films["batter"]]}).choose(LINES, *_timed(), "pancakes")
    assert "SUBJECT" in writer.asked[1]["prompt"]
    assert [s["clip"]["url"] for s in shots if s.get("loose")] == ["batter"] and shots[0]["clip"]["url"] == "pancake"


@pytest.mark.parametrize(("shows", "wrong", "kept"), [(2, "", "batter"), (1, "", "bin"), (2, "a church", "bin")])
def test_a_loose_clip_only_gives_way_to_a_plainly_better_one(tmp_path: Path, shows: int, wrong: str, kept: str) -> None:
    """A robin stood for "something so small" in REEL_0108."""

    films = _library(tmp_path)
    fine = footage.Seen(row=1, person=False, wrong="", shows=2)
    writer = _Writer(
        footage.Looked(rows=[fine, footage.Seen(row=2, person=False, wrong="", shows=1, searches=["batter"])]),
        footage.Fits(shots=[footage.Fit(shot=502, clips=[1], searches=[])]),
        footage.Moments(shots=[_moment(502, 1)]),
        footage.Looked(rows=[footage.Seen(row=502, person=False, wrong=wrong, shows=shows)]),
    )
    editor = _editor(tmp_path, writer, {"batter": [films["batter"]]}, faith=True)
    shots = _placed([2.0, 2.0], {0: 6.0, 1: 6.0})
    for n, (s, name) in enumerate(zip(shots, ("pancake", "bin"), strict=True), 1):
        s.update(n=n, line=0, says="x", seen="x", searches=["x"], clip=films[name] | {"key": f"pixabay:{films[name]['id']}"})
    sources = footage.fetch_full(shots, tmp_path)
    editor.check(shots, sources)
    assert [s["clip"]["url"] for s in shots] == ["pancake", kept]
    assert shots[1]["clip"]["key"] in sources


def test_a_clip_does_not_flicker_in_and_out() -> None:
    shots = _placed([2.0] * 6, {0: 9.0, 1: 9.0, 2: 9.0, 5: 9.0})
    footage.fill_gaps(shots)
    keys = [s["clip"]["key"] for s in shots]
    assert not any(keys[n] == keys[n - 2] != keys[n - 1] for n in range(2, len(keys)))


@pytest.mark.parametrize(("start", "seconds", "moved"), [(0.0, 1.5, 0.0), (1.5, 1.5, 0.4), (1.9, 1.5, 2.6), (1.0, 4.0, None)])
def test_a_shot_keeps_off_the_black_inside_its_clip(tmp_path: Path, start: float, seconds: float, moved: float | None) -> None:
    """Two seconds of picture, half a second of black, three and a half of picture."""

    film = tmp_path / "f.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=orange:s=320x180:r=20:d=6", "-vf", "drawbox=c=black:t=fill:enable='between(t,2,2.45)'", "-pix_fmt", "yuv420p", str(film)], check=True)  # fmt: skip
    shot = {"clip": {"key": "a", "duration": 6}, "from": start, "seconds": seconds}
    footage.out_of_the_dark([shot], {"a": film}, "ffmpeg")
    assert (shot["clip"] is None) if moved is None else shot["from"] == pytest.approx(moved, abs=0.06)
