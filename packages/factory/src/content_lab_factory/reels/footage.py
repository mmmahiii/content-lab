"""Reels told by a narrator over real, free video clips.

Mahi, 31 December 2026, on a trial put together by hand: "yes 100% i would post that. i want this to be
another distinguished choice in the app, that outputs videos like that."

What a person did by hand there, the app does here: split what is said into shots of one to three seconds,
think of what to search for, look at what the free library has, pick the clip and the moment in it, and cut
it all to the voice with every word on screen as it is said. A shot nothing fits is never given a wrong or
blurred clip: the good clip beside it carries on instead, and a reel with too many of those says so.
"""

from __future__ import annotations

import logging
import re
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat
from pydantic import BaseModel, Field

from content_lab_factory.providers.llm import NoConnection, WriterUnavailable
from content_lab_factory.reels import captions as spoken
from content_lab_factory.reels import explain
from content_lab_factory.reels import faith as guard
from content_lab_factory.reels import pops as popped
from content_lab_factory.render.text import load_font
from content_lab_factory.spend import SpendBlocked

log = logging.getLogger(__name__)
FPS = 30
WIDTH, HEIGHT = 1080, 1920
THINKER, SPOTTER = "claude-sonnet-5-5", "claude-haiku-5-5"
#: One clip on screen: shorter can't be read, longer than this is cut to another moment of it.
SHORTEST, LONGEST = 0.9, 3.2
#: Times one clip may be seen in a reel, other moments of it included.
MOST_USES = 2
#: Openings put side by side, and what the strongest has to score out of 10 before others are looked for.
OPENINGS, STRONG = 8, 7
#: How many of the best a stranger is asked about before others are looked for.
ASKED = 3
#: More goes at a shot nothing fits, each with other words or another picture, before it settles.
TRIES = 2
#: The same clip is never up longer than this in one go when there is another to use.
MOST_STILL = 4.2
PER_SHOT = 8
FRAMES = 6
#: Share of the reel that has to show what is said. Under the first it isn't made, under the second
#: somebody has to look at it.
STOP_UNDER, LOOK_UNDER = 0.5, 0.8
#: How sharp a frame is (see :func:`sharpness`). Under this it looks out of focus on a phone.
BLURRED = 11.0
#: Clips the page's last reels used are left alone.
RECENT_REELS = 12
#: Kept back for the last look at every clip, and for one round of others in place of what it refuses.
#: REEL_0106 spent it on more searching, and stopped with 0.1p left for a check of up to 0.2p.
KEEP_GBP = 0.006
#: Loosely linked shots that get a second search when there is money for one.
MOST_LOOSE = 4
#: From this mark on, an opening that wasn't used still shows what the video is about.
OF_SUBJECT = 6
#: The most one more round of searching, looking and cutting costs.
ROUND_GBP = 0.005
CAPTION_FONT = "ArchivoBlack.ttf"

CAN_SHOW = """The pictures are real video clips out of a free stock library, a new one every one to three seconds:
ordinary people doing everyday things (cooking, working, travelling, shopping, waiting, exercising, talking,
sleeping), hands doing something, food, homes, streets, shops, offices, cars, animals, nature, weather, cities,
machines, money, phones and screens. Each clip shows one plain thing that somebody, somewhere, has filmed. They
can't show: a named person or character, a brand, a film, something made up or long ago, an exact number, chart or
map, words, the inside of a body or a machine, two things side by side, one odd thing that only this story has,
or the same person twice."""

PICTURES = """THE PICTURES are real clips that change with the words, about every one to three seconds. A scene is one
step of the telling, usually 3 to 7 seconds, and its `action` lists what we see in it, in order, phrase by phrase:
"batter poured into a pan; then, on 'too hot', smoke coming off a pan". That is a different picture for about every six
words, so a line of twenty words lists three or four. Each is one plain thing people do or have,
seen close, the way it would be filmed. Tell it in things that can be filmed: not "your confidence drops" but
"you put the phone face down". What can't be filmed is said over something that can. Never the same
person again, and nothing that has to match from one clip to the next.
"""

FAITH = """
THIS PAGE IS ABOUT ISLAM. Never a clip with a person where a prophet, a companion, an angel or somebody else from
back then is meant, and nothing that stands for Allah: use a place, nature or an object. A shot marked NOBODY has no
person in it at all, no hand and no shadow either. Women only in a headscarf and long loose clothes; without one that
is, use a man, a place or a thing. No idols, crosses, statues,
other faiths' buildings or worship, alcohol, gambling, pork, dancing, music, or anybody immodestly dressed. A mosque
is a mosque. "Peace be upon him" stays in one shot with the name before it. A line that only says who said or reported something can't
be filmed: it goes with something of Islam, seen close (a page of the Quran, a mosque's arches or lamps, prayer beads, a
minaret), another one each time. Where a line says NOBODY for some
of its words, look for places, nature and things only on those words, whatever its writer had in mind, and never the same twice. A good deed is giving, praying, reciting, feeding or helping somebody, not housework."""


# ---- what the models fill in ----------------------------------------------------------------------


class Shot(BaseModel):
    line: int = Field(description="Number of the line it goes with")
    from_words: str = Field(description="The first 2-4 words of the line it comes in on, copied exactly")
    seen: str = Field(description="What we must see in the clip, under 15 words")
    searches: list[str] = Field(description="2 or 3 searches, 1-3 plain words each, best first")


class Idea(BaseModel):
    seen: str = Field(description="What is happening in the very first frame, under 15 words")
    searches: list[str] = Field(description="2 or 3 searches, 1-3 plain words each, best first")


class Shots(BaseModel):
    shots: list[Shot]
    openings: list[Idea] = Field(default_factory=list, description="4 different ideas for the very first picture")
    subject: list[Idea] = Field(default_factory=list, description="4 different things of the video's own subject, without people, that would fit any of its lines")


class Fit(BaseModel):
    shot: int
    clips: list[int] = Field(description="Up to 3 clip numbers that show it, best first; empty if none does")
    searches: list[str] = Field(description="When none does: 2 other searches, 1-3 words. Else empty")
    instead: str = Field(default="", description="When none does: another plain thing to film that shows the same words. Else empty")


class Fits(BaseModel):
    shots: list[Fit]


class Moment(BaseModel):
    shot: int
    row: int = Field(description="The row that shows it best, 0 if none truly does")
    frame: int = Field(description=f"The frame, 1-{FRAMES}, in which it is happening")
    across: int = Field(description="Where the thing that matters is in that frame, 0 at the left edge to 100 at the right")
    second_row: int = Field(description="The next best row that also truly shows it, 0 if there is none")
    second_frame: int = Field(description="The frame for second_row, 1 if there is none")
    second_across: int = Field(description="`across` for second_row, 50 if there is none")
    searches: list[str] = Field(default_factory=list, description="When row is 0: 2 other searches, 1-3 words. Else empty")
    instead: str = Field(default="", description="When row is 0: another plain thing to film that shows the same words. Else empty")


class Moments(BaseModel):
    shots: list[Moment]


class Seen(BaseModel):
    row: int
    person: bool = Field(description="Whether a person, or any part or shadow of one, is in any of its frames")
    wrong: str = Field(description="Which rule it breaks, in a few words. Empty if none")
    shows: int = Field(default=2, description="Does the picture show what is said? 2 plainly, 1 loosely, 0 no")
    searches: list[str] = Field(default_factory=list, description="When it breaks a rule or shows is 0 or 1: 2 searches for something better. Else empty")


class Looked(BaseModel):
    rows: list[Seen]


class Rated(BaseModel):
    row: int
    sees: str = Field(description="What a stranger sees in the first half second, in a few words")
    stops: int = Field(description="0-10: would their thumb stop?")
    fits: int = Field(description="0-10: does it belong with the words said over it and what the video is about?")


class Openings(BaseModel):
    rows: list[Rated]
    best: int = Field(description="The row to open with")
    ideas: list[Idea] = Field(default_factory=list, description="When the best is not strong: 2 other first pictures to look for. Else empty")


SPLIT = """You are the editor of a short vertical video: a narrator talks, and real clips from a free stock video
library show what is said. You get the narrator's lines. Split them into shots and say what to search for.

- A new shot about every 1 to 3 seconds (3 to 8 words). The first shot of a line comes in on its first words.
- `seen`: one plain thing that is happening, the way somebody would have filmed it: "batter poured into a hot pan".
  It shows what these words mean here, at a glance, with the sound off. Think of the whole video: "it's
  rubbish" about a pancake is a pancake going in a bin, not a landfill.
- A line may come with the pictures its writer had in mind. The writer knows what the video means: use those first, on the
  words they belong to, and only think of others where there are too few. Those stay in the same world as the rest.
- What can't be filmed (an opinion, a number, a joke) gets what the person in it would be doing or looking at.
- Every shot shows something different, and none is up longer than 3 seconds: a long sentence gets two or three pictures.
- Every shot is about these words, not only about the mood. "You get tired" is somebody tired, not clouds.
- `openings`: the first picture decides whether anybody stays, so give 4 really different ones for the first words, and
  the best will be chosen by eye. In each, half a second with the sound off tells a stranger what the video AND its page
  are about: something of that subject itself is in the picture (for a page about a religion its book, its prayer, its
  building, the hands of somebody praying; for one about cooking the food). And something is already happening: a person whose face or body shows what they feel, hands halfway through something, something about
  to go wrong or be finished. Seen close and plain. Not a thing standing there, a texture, a view, a sky, a clock, or a
  part of something nobody could name. Never a comparison: a cheetah for "like a sprint" stops a thumb and
  tells nobody that the video is about faith. At least one is without people, and the four don't all show the same thing.
- `subject`: pictures for where the library has nothing for the words. For each, something that belongs to what the video is
  about and to no line in particular, without anybody in it: for a video about potatoes a pan, a sack, a field, a peeler. Four
  that look different from each other and from the shots.
- `searches`: how a stock library names it. 1 to 3 everyday words, the thing and what happens to it: "pouring batter",
  "frying pan smoke". The first is exact, the last is broader and sure to exist. No feelings, no camera words, no
  sentences. The library is small and mostly American: "potato chips", not "crisps"; "trash can", not "bin". Common
  things exist, odd ones don't."""

SPOT = """You choose stock clips for a short vertical video. The sheets show numbered thumbnails, one per clip. For
each shot you get the words said over it, what we must see, and which numbers were found for it (another number that
fits better may be used too).

Give the clips that somebody watching with the sound off would say show it. The thing itself, doing what is said,
beats the thing standing there. Wrong beats nothing never: a pizza is not a pancake, a posed smile at the camera is not
somebody eating. Nobody whose face can be recognised goes with words that would insult them or say something bad or
private about them (a thief, an illness, a bad mother): use hands, backs or things there. A clip that only has a word in common with the
line doesn't show it: a small bird is not "something so small", a bin standing there is not "you drop it". Leave out blurred, dark, dated-looking or animated clips, and ones with
writing or a logo on them. A protest, a flag or a uniform says something of its own: only when that is the subject.
A clip is the first choice of one shot only. If nothing fits a shot, leave its clips empty and give 2 other searches,
simpler and more common than the ones tried, and in `instead` another thing that would show the same words and that
such a library surely has. A shot marked OPENING is one idea for the very first picture: take clips in which something is
happening at once. One marked SUBJECT goes with no words in particular: it only has to look good and show what it says."""

CUT = """You are cutting a short vertical video out of stock clips. Each row of the sheets is one clip, six frames in
order of time, with its row number on the left. For each shot you get the words said over it, what we must see, and
its rows. Choose the row and the frame in which it is really happening: the pour, the flip, the bite, not the moment
before. The video is upright, so only a third of a wide picture's width is kept, around the place you give in `across`:
the middle of the thing these words are about, the chocolate rather than whoever holds it. Of an animal or a person it is
the face, or there is a body on screen with its head cut off.

Be strict. A row that is out of focus, too dark to read, or shows something else is not used: say 0 and the clip next to
other clips are looked for with your new searches. Each clip is used for one shot, and shots that follow each other
should not look the same. A shot marked OPENING is one idea for the very first picture: `frame` is the one that would stop
somebody scrolling, and `second_row` another good one."""

OPEN = """You choose how a short vertical video opens. Each numbered row is one possible opening as it would really look on a
phone: its frames at the start, after half a second, after a second and at its end, with the first words on it. Somebody
is scrolling fast, sound off, and gives it half a second.

For every row say what they would see, and give two honest marks out of 10.
- `stops`: 8 or more only if it is plain at once what is going on AND it makes them want the next second: a face or a body
  that shows a feeling, an action caught halfway, something odd or about to happen. 3 or less for a thing standing there, a
  view, a texture, legs or a part of something without a reason, anything dark, dated, posed or hard to make out.
- `fits`: 8 or more only if a stranger who isn't told would name, from the picture and the words on it, what the video and its
  page are about. 3 or less when the picture is only a comparison or a mood and the subject itself isn't in it.
Then the one to open with: strong on both. A striking picture of something else is a cheat, and a fitting one nobody looks
at is wasted. When none has 7 on both, give 2 other first pictures to look for."""

LOOK = """You are the last look before a video is published. Each row of the sheets is what is really on screen during one
shot, in order of time, with its row number on the left. For every row say whether anybody is in it, and in `shows` whether
somebody watching with the sound off would see why this picture goes with these words: 2 plainly, 1 loosely, 0 if it is
about something else or can't be made out. Be strict: a bench is not "worn out", clouds are not "you get tired", and a word in common is not enough
(a small bird for "something so small" is 1 at most). For a 0 or a 1, and for a row that breaks a rule, give 2 other searches of 1 to 3 plain words."""

CHECK = """ Say too whether it breaks a rule below. Look at the background too: a church tower, a wine glass on the table, a cross on a wall, a woman
walking past without a headscarf. Say it when you are not sure."""


# ---- the pieces ------------------------------------------------------------------------------------


def plan_shots(asked: Shots, lines: Sequence[str], timed: Sequence[Sequence[tuple[str, float]]], seconds: Sequence[float]) -> list[dict[str, Any]]:  # fmt: skip
    """The shots in order, with when each comes in and goes, on the words the narrator really said."""

    starts = [sum(seconds[:i]) for i in range(len(seconds))]
    total = sum(seconds)
    out: list[dict[str, Any]] = []
    for i, start in enumerate(starts):
        after, here = 0, []
        whole = _with_the_name(timed[i])
        for shot in (s for s in asked.shots if s.line == i + 1):
            found = explain.moment(shot.from_words, list(timed[i]), after)
            if not here:
                at = start
            elif found is None or found[0] in whole:
                continue
            else:
                at = start + max(0.0, found[0] - 0.05)
            if found is not None:
                after = found[1] + 1
            if here and at - here[-1]["at"] < SHORTEST:
                continue
            here.append({"line": i, "at": at, "seen": shot.seen, "searches": _searches(shot.searches)})
        out += here
    if not out:
        return []
    out[0]["at"] = 0.0
    if total - out[-1]["at"] < SHORTEST and len(out) > 1:
        out.pop()
    for n, shot in enumerate(out):
        shot["seconds"] = (out[n + 1]["at"] if n + 1 < len(out) else total) - shot["at"]
    out = [part for shot in out for part in _halves(shot, timed, starts)]
    for shot in out:
        shot["says"] = _said_during(shot, lines, timed, starts)
    return out


def _with_the_name(words: Sequence[tuple[str, float]]) -> set[float]:
    """When the words of a "peace be upon him" are said: no picture changes there, away from the name before it."""

    said = [re.sub(r"\W", "", w).lower() for w, _ in words]
    return {words[k][1] for j in range(len(said)) if said[j : j + 3] == ["peace", "be", "upon"] for k in range(j, min(j + 4, len(said)))}


def on_the_words(was: Sequence[dict[str, Any]], timed: Sequence[Sequence[tuple[str, float]]], seconds: Sequence[float]) -> list[dict[str, Any]]:  # fmt: skip
    """The shots of a finished reel, moved to when their words are heard."""

    starts = [sum(seconds[:i]) for i in range(len(seconds))]
    words = [(i, starts[i] + at) for i, line in enumerate(timed) for _, at in line]
    if sum(len(s["says"].split()) for s in was) != len(words):
        raise ValueError("the shots don't have the same words as the recording")
    out, n = [], 0
    for s in was:
        line, at = words[n]
        opens = n == 0 or words[n - 1][0] != line
        out.append({"line": line, "at": starts[line] if opens else at - 0.05, "says": s["says"], "seen": s["see"], "searches": s["searches"],
                    "across": s["across"], "carries": 0 if s.get("carries_on") else None})  # fmt: skip
        n += len(s["says"].split())
    for s, after in zip(out, [*[s["at"] for s in out[1:]], sum(seconds)], strict=True):
        s["seconds"] = after - s["at"]
    return out


def _halves(shot: dict[str, Any], timed: Any, starts: Sequence[float]) -> list[dict[str, Any]]:
    """A shot that would stay up too long is two, cut on a word near its middle: a tap dripped for six seconds in REEL_0104."""

    if shot["seconds"] <= LONGEST:
        return [shot]
    end = shot["at"] + shot["seconds"]
    cuts = [starts[i] + at - 0.05 for i, words in enumerate(timed) for _, at in words if at not in _with_the_name(words)]
    cuts = [c for c in cuts if c - shot["at"] >= SHORTEST and end - c >= SHORTEST]
    if not cuts:
        return [shot]
    cut = min(cuts, key=lambda c: abs(c - (shot["at"] + end) / 2))
    first = shot | {"seconds": cut - shot["at"]}
    second = shot | {"at": cut, "seconds": end - cut, "seen": f"{shot['seen']}, or something else for these words", "searches": shot["searches"][::-1]}
    return _halves(first, timed, starts) + _halves(second, timed, starts)


def _searches(asked: Sequence[str]) -> list[str]:
    seen = dict.fromkeys(" ".join(str(q).lower().split()[:4]) for q in asked)
    return [q for q in seen if q][:3]


def _said_during(shot: dict[str, Any], lines: Sequence[str], timed: Any, starts: Sequence[float]) -> str:
    end = shot["at"] + shot["seconds"]
    said = [
        w
        for i, words in enumerate(timed)
        for w, at in words
        if shot["at"] - 0.06 <= starts[i] + at < end - 0.06
    ]
    return " ".join(said) or lines[shot["line"]]


def sharpness(frame: Image.Image) -> float:
    """How much fine detail a frame has, whatever its size and brightness: over 12 for a
    clip anybody would call sharp, 9 for the blurred queue in the first reel made this way."""

    grey = frame.convert("L")
    grey = grey.resize((480, max(1, round(480 * grey.height / grey.width))))
    edges = grey.filter(ImageFilter.Kernel((3, 3), (0, -1, 0, -1, 4, -1, 0, -1, 0), scale=1, offset=128))
    # The sharpest part counts: a blurred background behind a sharp hand is how good clips look.
    w, h = edges.width // 4, edges.height // 3
    parts = sorted(
        ImageStat.Stat(edges.crop((x * w, y * h, (x + 1) * w, (y + 1) * h))).stddev[0]
        for x in range(4)
        for y in range(3)
    )
    return sum(parts[-3:]) / 3


def _run(ffmpeg: str, *args: str | Path | Sequence[str | Path], timeout: int = 300, cwd: Path | None = None) -> None:
    """ffmpeg with these arguments. Text is split at its spaces; a path, or anything in a list, never is."""

    cmd = [ffmpeg, "-y", "-v", "error"]
    for a in args:
        cmd += a.split() if isinstance(a, str) else [str(a)] if isinstance(a, Path) else [str(x) for x in a]
    subprocess.run(cmd, check=True, capture_output=True, timeout=timeout, cwd=cwd)


def _fetch(url: str, out: Path, tries: int = 3) -> Path | None:
    """One file from the library, waiting when it asks to. None when it can't be had."""

    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "content-lab"})
            with urllib.request.urlopen(req, timeout=90) as resp:
                out.write_bytes(resp.read())
            return out
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or n + 1 == tries:
                return None
            wait = str(exc.headers.get("retry-after") or "")
            time.sleep(min(float(wait) if wait.isdigit() else 5.0, 60.0))
        except (OSError, ValueError):
            if n + 1 == tries:
                return None
            time.sleep(1.0)
    return None


def thumbnail_sheets(clips: Sequence[tuple[int, Path]], folder: Path) -> list[Path]:
    """Numbered thumbnails, 40 to a picture."""

    across, down, w, h = 6, 7, 256, 160
    out = []
    font = load_font("Inter.ttf", 26)
    for start in range(0, len(clips), across * down):
        part = clips[start : start + across * down]
        sheet = Image.new("RGB", (across * w, -(-len(part) // across) * h), (20, 20, 20))
        draw = ImageDraw.Draw(sheet)
        for k, (number, path) in enumerate(part):
            x, y = k % across * w, k // across * h
            _paste(sheet, path, x, y, w - 4, h - 4)
            draw.rectangle((x, y, x + 54, y + 32), fill=(255, 225, 60))
            draw.text((x + 5, y), str(number), font=font, fill=(0, 0, 0))
        out.append(folder / f"found-{start}.jpg")
        sheet.save(out[-1], quality=86)
    return out


def _paste(sheet: Image.Image, path: Path, x: int, y: int, w: int, h: int) -> None:
    try:
        with Image.open(path) as image:
            image.thumbnail((w, h))
            sheet.paste(image.convert("RGB"), (x + (w - image.width) // 2, y + (h - image.height) // 2))
    except OSError:
        return


def frames_of(clip: Path, seconds: float, folder: Path, ffmpeg: str, start: float = 0.0) -> list[Path]:
    """Evenly spaced frames of a clip, or of the part of it from ``start``, for looking at."""

    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for k, at in enumerate(frame_times(seconds)):
        path = folder / f"{k}.jpg"
        _run(ffmpeg, f"-ss {start + at:.3f} -i", clip, "-frames:v 1 -vf scale=640:-2 -q:v 3", path, timeout=60)
        if path.exists():
            out.append(path)
    return out


def frame_times(seconds: float) -> list[float]:
    seen = min(float(seconds), 24.0)
    return [(k + 0.5) * seen / FRAMES for k in range(FRAMES)]


def row_sheets(rows: Sequence[tuple[int, Sequence[Path]]], folder: Path) -> list[Path]:
    """One row of frames for each clip, eight clips to a picture."""

    w, h = 252, 180
    out = []
    font = load_font("Inter.ttf", 30)
    for start in range(0, len(rows), 8):
        part = rows[start : start + 8]
        sheet = Image.new("RGB", (56 + FRAMES * w, len(part) * h), (20, 20, 20))
        draw = ImageDraw.Draw(sheet)
        for r, (number, frames) in enumerate(part):
            draw.text((6, r * h + h // 2 - 20), str(number), font=font, fill=(255, 225, 60))
            for k, path in enumerate(frames):
                _paste(sheet, path, 56 + k * w, r * h, w - 4, h - 4)
        out.append(folder / f"rows-{start}.jpg")
        sheet.save(out[-1], quality=86)
    return out


def fill_gaps(shots: list[dict[str, Any]]) -> None:
    """A shot nothing fits carries on with the clip beside it, or another moment of a good one.

    A shot nobody may be seen in only takes a clip without people; it stays empty if the reel has none."""

    def room(k: int) -> float:
        """Seconds of its clip that this shot doesn't show."""

        clip = shots[k]["clip"]
        return clip["duration"] - shots[k]["seconds"] if clip else -1.0

    def stays(n: int, k: int) -> float:
        """How long shot k's clip would be up without a break if shot n showed it too."""

        key, long = shots[k]["clip"].get("key"), shots[n]["seconds"]
        for step in (-1, 1):
            m = n + step
            while 0 <= m < len(shots) and shots[m].get("clip") and shots[m]["clip"].get("key") == key:
                long += shots[m]["seconds"]
                m += step
        return long

    def flicks(n: int, k: int) -> bool:
        """Whether that clip was gone for one shot only: lantern, leaves, lantern, leaves in REEL_0108."""

        key = shots[k]["clip"].get("key")
        up = {m: (shots[m].get("clip") or {}).get("key") == key for m in range(n - 2, n + 3) if 0 <= m < len(shots)}
        return (up.get(n - 2, False) and not up.get(n - 1)) or (up.get(n + 2, False) and not up.get(n + 1))

    own = [n for n, s in enumerate(shots) if s.get("clip")]
    uses = {n: 1 + sum(s.get("carries") == n for s in shots) for n in own}
    for n, shot in enumerate(shots):
        if shot.get("clip"):
            continue
        # The clip it would have had, then the one beside it, then the nearest; long enough, and not seen too often.
        wish, moment = shot.get("wish") or (None, 0.0)
        may = [k for k in own if not (shot.get("nobody") and shots[k].get("people"))]
        if not may:
            continue
        for k in sorted(may, key=lambda k: (shots[k]["clip"].get("key") != wish if wish else False, round(max(0.0, stays(n, k) - MOST_STILL), 1), flicks(n, k), abs(k - n), k > n)):
            if uses[k] < MOST_USES and room(k) >= shot["seconds"] - 0.2:
                break
        else:
            free = [k for k in may if room(k) >= 0.8] or may
            k = min(free, key=lambda k: (uses[k], round(max(0.0, stays(n, k) - MOST_STILL), 1), flicks(n, k), abs(k - n)))
        uses[k] += 1
        shot.update(clip=shots[k]["clip"], across=shots[k].get("across", 0.5), carries=k, people=shots[k].get("people"))
        first, used = shots[k]["from"], shots[k]["seconds"]
        length = shot["clip"]["duration"]
        after, before = first + used, first - shot["seconds"]
        if wish and shot["clip"].get("key") == wish and (moment >= after or moment + shot["seconds"] <= first):
            shot["from"] = moment
        elif after + shot["seconds"] <= length or before < 0:
            shot["from"] = max(0.0, min(after, length - shot["seconds"]))
        else:
            shot["from"] = before


def fill_with_checked(shots: list[dict[str, Any]]) -> None:
    """The last resort on a page with rules: the very moment of another shot that was looked at and is fine.

    One refused clip ended a whole reel whose script and voice were paid for (REEL_0103)."""

    fine = [k for k, s in enumerate(shots) if s.get("clip")]
    for n, shot in enumerate(shots):
        free = [k for k in fine if not (shot.get("nobody") and shots[k].get("people"))]
        may = [k for k in free if shots[k]["seconds"] >= shot["seconds"]]
        # The longest shot of all: a shorter moment, seen twice, the second time closer.
        twice = not may
        may = may or [k for k in free if 2 * shots[k]["seconds"] >= shot["seconds"]]
        if shot.get("clip") or not may:
            continue
        # Straight after itself the same moment looks like a fault, back after one other shot it flickers, and three times is dull.
        k = min(may, key=lambda k: (sum(s.get("carries") == k for s in shots), max(0, 3 - abs(k - n)), abs(k - n)))
        shot.update(clip=shots[k]["clip"], across=shots[k].get("across", 0.5), carries=k, people=shots[k].get("people"))
        shot["from"] = shots[k]["from"]
        if twice:
            shot["twice"] = True


def pieces(shots: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """What is cut together: a long shot is two, the second one closer, so something changes on screen."""

    out = []
    for n, s in enumerate(shots):
        parts = 2 if s["seconds"] > LONGEST or s.get("twice") else 1
        each = s["seconds"] / parts
        for p in range(parts):
            close = 1.22 if p or (s.get("carries") is not None and not s.get("twice")) else 1.0
            out.append({"shot": n, "at": s["at"] + p * each, "seconds": each, "from": s["from"] + (0 if s.get("twice") else p * each), "close": close})
    return out


# ---- putting it together ---------------------------------------------------------------------------


def cut_piece(src: Path, out: Path, *, start: float, frames: int, length: float, across: float, close: float, ffmpeg: str) -> None:  # fmt: skip
    """One piece of a clip, upright, drifting slowly closer. Never runs out of clip."""

    need = frames / FPS
    # A clip too short for its words is slowed a little, and its last frame held if that isn't enough.
    slow = min(1.6, max(1.0, need / max(0.2, length - start)))
    w, h = round(WIDTH * 1.5), round(HEIGHT * 1.5)
    zoom = f"zoompan=z='{close}+0.05*on/{frames}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={WIDTH}x{HEIGHT}:fps={FPS}"
    look = (
        f"setpts={slow:.4f}*(PTS-STARTPTS),fps={FPS},tpad=stop_mode=clone:stop_duration={need:.2f},"
        f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}:clip(iw*{across:.2f}-ow/2\\,0\\,iw-ow):(ih-oh)/2,"
        f"{zoom},setsar=1,format=yuv420p"
    )
    _run(
        ffmpeg, f"-ss {max(0.0, start):.3f} -i", src, "-an -vf", [look],
        f"-frames:v {frames} -c:v libx264 -preset veryfast -crf 16", out,
    )  # fmt: skip


def caption_states(chunks: Sequence[Sequence[tuple[str, float]]], total: float) -> list[tuple[float, float, list[str], int]]:
    """(from, until, the words on screen, which one is being said), covering the whole reel."""

    out: list[tuple[float, float, list[str], int]] = []
    now = 0.0
    if chunks and chunks[0][0][1] < 0.6:
        # The first words are up with the first frame: nobody waits for them.
        chunks = [[(chunks[0][0][0], 0.0), *chunks[0][1:]], *chunks[1:]]
    for j, chunk in enumerate(chunks):
        following = chunks[j + 1][0][1] if j + 1 < len(chunks) else total
        for m, (_, at) in enumerate(chunk):
            end = chunk[m + 1][1] if m + 1 < len(chunk) else min(following, at + 0.9)
            at, end = max(now, at), min(end, total)
            if end <= at:
                continue
            if at > now:
                out.append((now, at, [], -1))
            out.append((at, end, [w for w, _ in chunk], m))
            now = end
    if now < total:
        out.append((now, total, [], -1))
    return out


CAPTION_BOX = (WIDTH, 420)
CAPTION_TOP = 1120


def draw_caption(words: Sequence[str], said: int) -> Image.Image:
    image = Image.new("RGBA", CAPTION_BOX, (0, 0, 0, 0))
    if not words:
        return image
    draw, size = ImageDraw.Draw(image), 112
    text = list(words)
    while True:
        font = load_font(CAPTION_FONT, size)
        gap = font.getlength(" ")
        rows: list[list[int]] = [[]]
        for n, w in enumerate(text):
            row = [*rows[-1], n]
            if rows[-1] and sum(font.getlength(text[k]) for k in row) + gap * (len(row) - 1) > WIDTH - 120:
                rows.append([n])
            else:
                rows[-1] = row
            widest = font.getlength(w)
            if widest > WIDTH - 120:
                break
        else:
            if len(rows) <= 3:
                break
        size -= 8
        if size <= 40:
            break
    height = size * 1.12
    y = (CAPTION_BOX[1] - height * len(rows)) / 2
    for row in rows:
        x = (WIDTH - sum(font.getlength(text[k]) for k in row) - gap * (len(row) - 1)) / 2
        for k in row:
            for off, ink in (((4, 5), (0, 0, 0, 130)), ((0, 0), (255, 216, 74, 255) if k == said else (255, 255, 255, 255))):
                draw.text((x + off[0], y + off[1]), text[k], font=font, fill=ink, stroke_width=7, stroke_fill=(0, 0, 0, ink[3]))
            x += font.getlength(text[k]) + gap
        y += height
    return image


def assemble(parts: Sequence[Path], states: Sequence[tuple[float, float, list[str], int]], sound: Path | None, total: float, work: Path, out: Path, ffmpeg: str, pops: Sequence[dict[str, Any]] = ()) -> None:  # fmt: skip
    """The pieces in order, what pops up on them, the words over that and the voice under it all."""

    (work / "parts.txt").write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    drawn: dict[tuple[tuple[str, ...], int], str] = {}
    lines, frame = [], 0
    for _, end, words, said in states:
        # Whole frames, counted from the start, or the words drift away from the voice.
        count = round(end * FPS) - frame
        if count <= 0:
            continue
        key = (tuple(words), said)
        if key not in drawn:
            drawn[key] = f"words-{len(drawn)}.png"
            draw_caption(words, said).save(work / drawn[key])
        lines.append(f"file '{drawn[key]}'\nduration {count / FPS:.6f}\n")
        frame += count
    if lines:
        lines.append(lines[-1].split("\n")[0] + "\n")  # ffmpeg forgets how long the last one lasts
    (work / "words.txt").write_text("".join(lines), encoding="utf-8")
    under, more = "[0:v]", []
    mixed = f"[1:v]fps={FPS},format=rgba[w];"
    if listed := popped.draw(pops, total, work):
        # After the words, so that the sound keeps its number.
        more = ["-f concat -safe 0 -i", listed.name]
        soft = popped.softened(pops)
        mixed += f"[{3 if sound else 2}:v]fps={FPS},format=rgba[p];[0:v]{soft + ',' if soft else ''}setpts=PTS[b];[b][p]overlay=0:0:eof_action=pass[u];"
        under = "[u]"
    mixed += f"{under}[w]overlay=0:{CAPTION_TOP}:eof_action=pass,format=yuv420p[v]"
    voice = ["-i", sound.resolve()] if sound else []
    heard = "-map 2:a -c:a aac -b:a 192k -ar 48000" if sound else ""
    _run(
        ffmpeg, "-f concat -safe 0 -i parts.txt -f concat -safe 0 -i words.txt", voice, *more, "-filter_complex", [mixed],
        f"-map [v] {heard} -t {total:.3f} -c:v libx264 -preset veryfast -crf 19 -r {FPS} -movflags +faststart",
        out.resolve(), timeout=600, cwd=work,
    )  # fmt: skip


# ---- the whole job ---------------------------------------------------------------------------------


NOBODY = " NOBODY"


def _nobody_while_named(shots: Sequence[dict[str, Any]], timed: Sequence[Sequence[tuple[str, float]]], seconds: Sequence[float]) -> None:  # fmt: skip
    """Mark the shots in which a prophet or a companion is spoken of (faith.nobody_during)."""

    hush: list[float] = []
    still = False
    for i, words in enumerate(timed):
        marks = guard.nobody_during([w for w, _ in words], still)
        still = bool(marks) and marks[-1]
        hush += [sum(seconds[:i]) + at for (_, at), quiet in zip(words, marks, strict=True) if quiet]
    for s in shots:
        s["nobody"] = any(s["at"] - 0.3 <= at < s["at"] + s["seconds"] for at in hush)


def _marks(shot: dict[str, Any]) -> str:
    return (" OPENING" if shot.get("opening") else " SUBJECT" if shot.get("subject") else "") + (NOBODY if shot.get("nobody") else "")


def _ideas(asked: Sequence[Idea], first: dict[str, Any], after: int) -> list[dict[str, Any]]:
    """Openings to look for, as shots of their own beside the first one."""

    return [
        {"n": after + k, "line": 0, "at": 0.0, "seconds": first["seconds"], "says": first["says"], "seen": idea.seen,
         "searches": _searches(idea.searches), "nobody": first.get("nobody", False), "opening": True}
        for k, idea in enumerate(asked, 1) if _searches(idea.searches)
    ]  # fmt: skip


def _of_the_subject(asked: Sequence[Idea], after: int) -> list[dict[str, Any]]:
    """Pictures that fit any line, looked for like shots, for where nothing else does."""

    return [
        {"n": after + k, "line": 0, "at": 0.0, "seconds": LONGEST, "says": "", "seen": idea.seen,
         "searches": _searches(idea.searches), "nobody": True, "subject": True}
        for k, idea in enumerate(asked, 1) if _searches(idea.searches)
    ]  # fmt: skip


def _quiet_words(timed: Sequence[Sequence[tuple[str, float]]]) -> list[str]:
    """For each line, the words during which nobody may be seen."""

    out, still = [], False
    for words in timed:
        marks = guard.nobody_during([w for w, _ in words], still)
        still = bool(marks) and marks[-1]
        out.append(" ".join(w for (w, _), quiet in zip(words, marks, strict=True) if quiet))
    return out


def opening_sheet(rows: Sequence[tuple[int, Sequence[Image.Image]]], out: Path) -> Path:
    """Two openings to a line, four frames each, with their numbers."""

    w, h, side = 180, 320, 44
    wide = side + 4 * (w + 4) + 16
    sheet = Image.new("RGB", (wide * min(2, len(rows)), -(-len(rows) // 2) * (h + 8)), (20, 20, 20))
    draw, font = ImageDraw.Draw(sheet), load_font("Inter.ttf", 34)
    for i, (number, frames) in enumerate(rows):
        x, y = i % 2 * wide, i // 2 * (h + 8)
        draw.text((x + 8, y + h // 2 - 20), str(number), font=font, fill=(255, 225, 60))
        for k, image in enumerate(frames):
            sheet.paste(image.resize((w, h)), (x + side + k * (w + 4), y))
    sheet.save(out, quality=88)
    return out


class Editor:
    """Finds the clips for one reel. ``search`` is the free library's, ``avoid`` the clips this page just used."""

    def __init__(self, *, writer: Any, search: Callable[[str], list[dict[str, Any]]], reel_id: str, work: Path,
                 ffmpeg: str, left: Callable[[], float], avoid: set[str] | None = None, faith: bool = False,
                 stranger: Callable[[Sequence[Path]], dict[str, Any] | None] | None = None) -> None:  # fmt: skip
        self.writer = getattr(writer, "active", writer)
        self.search, self.reel_id, self.work, self.ffmpeg, self.left = search, reel_id, work, ffmpeg, left
        self.avoid = avoid or set()
        self.faith = faith
        self.stranger = stranger  # says what an opening is about without being told (opening.py)
        self.extra = FAITH if faith else ""
        self.clips: dict[str, dict[str, Any]] = {}
        self.numbers: dict[int, str] = {}
        self.searched: dict[str, list[str]] = {}
        self.small: dict[str, Path] = {}
        self.refused: set[str] = set()
        self.opening: dict[str, Any] = {}
        self.of_subject: list[dict[str, Any]] = []  # openings that weren't used but show what the video is about

    def ask(self, purpose: str, system: str, prompt: str, output: type[BaseModel], images: Sequence[Path] = (), *, best: str = THINKER, room: int = 6000) -> Any:  # fmt: skip
        """The better model while the reel's money lasts, the cheap one after that."""

        asked: dict[str, Any] = {"estimate_input_tokens": (len(system) + len(prompt)) // 3 + 600}
        if str(getattr(self.writer, "model", "")).startswith("claude-"):
            tokens = asked["estimate_input_tokens"] + 1600 * len(images)
            price = self.writer.estimate_gbp(input_tokens=tokens, output_tokens=room, model=best)
            asked["model"] = best if price <= self.left() - KEEP_GBP else SPOTTER
            if asked["model"] == SPOTTER:
                room = min(room, 3000)  # it answers in a few hundred: holding more back stops a reel short of money
        for last in (False, True):
            try:
                return self.writer.structured(
                    purpose=purpose, system=system + self.extra, prompt=prompt, output=output, images=list(images),
                    subject=self.reel_id, max_tokens=room, effort="low", **asked,
                )
            except NoConnection:
                raise
            except WriterUnavailable:
                # One answer that can't be read must not end a reel whose script and voice are paid for.
                if last:
                    raise
        raise AssertionError

    def spare(self) -> bool:
        """Whether there is money to look for something better, beyond what the last check needs."""

        return self.left() > KEEP_GBP + ROUND_GBP

    def find(self, shots: Sequence[dict[str, Any]]) -> None:
        """Search for every shot, best searches first, and number each new clip."""

        for shot in shots:
            shot.setdefault("found", [])
            fresh: list[list[str]] = []
            for query in shot["searches"]:
                if query not in self.searched:
                    ids = []
                    for v in self.search(query):
                        key = f"{v['source']}:{v['id']}"
                        if key in self.avoid or (self.faith and not guard.clip_fits(v)):
                            continue
                        self.clips.setdefault(key, v)
                        ids.append(key)
                    self.searched[query] = ids
                fresh.append(self.searched[query])
            # A few of each search: the exact one may have nothing but its own odd idea of the words.
            turns = [q[k] for k in range(max(map(len, fresh), default=0)) for q in fresh if k < len(q)]
            turns = [key for key in turns if key not in self.refused]
            if shot.get("nobody"):
                turns = [key for key in turns if not guard.has_people(self.clips[key])]
            shot["found"] = list(dict.fromkeys(turns))[:PER_SHOT]
        known = {key: n for n, key in self.numbers.items()}
        for shot in shots:
            for key in shot["found"]:
                if key not in known:
                    known[key] = len(known) + 1
                    self.numbers[known[key]] = key

    def spot(self, shots: Sequence[dict[str, Any]]) -> None:
        """Look at the thumbnails: which clips are worth opening for each shot, and what to search instead."""

        known = {key: n for n, key in self.numbers.items()}
        wanted = sorted({known[k] for s in shots for k in s["found"]})
        folder = self.work / "thumbs"
        folder.mkdir(exist_ok=True)

        def get(n: int) -> tuple[int, Path | None]:
            path = folder / f"{n}.jpg"
            clip = self.clips[self.numbers[n]]
            return n, path if path.exists() else _fetch(clip.get("thumb") or clip["image"], path)

        with ThreadPoolExecutor(4) as pool:
            seen = [(n, p) for n, p in pool.map(get, wanted) if p is not None]
        for s in shots:
            s.update(options=[], again=[])
        if not seen:
            return
        there = {n for n, _ in seen}
        listed = [
            f"Shot {s['n']}{_marks(s)}. Said: \"{s['says']}\". See: {s['seen']}. Tried: {', '.join(s['searches'])}. "
            f"Found: {', '.join(str(known[k]) for k in s['found'] if known[k] in there) or 'nothing'}"
            for s in shots
        ]
        answer = self.ask("spot_clips", SPOT, "\n".join(listed), Fits, thumbnail_sheets(seen, folder))
        by = {f.shot: f for f in answer.shots}
        for s in shots:
            fit = by.get(s["n"])
            if fit is None:
                continue
            s["options"] = [
                key for c in dict.fromkeys(fit.clips)
                if c in there and (key := self.numbers[c]) and not (s.get("nobody") and guard.has_people(self.clips[key]))
            ][:3]  # fmt: skip
            s["again"] = [q for q in _searches(fit.searches) if q not in s["searches"]][:2]
            s["instead"] = fit.instead.strip()

    def look(self, shots: Sequence[dict[str, Any]], taken: set[str] | None = None) -> None:
        """Open the best clips and choose the moment. A blurred one is out before anybody is asked."""

        self.looks = getattr(self, "looks", 0) + 1
        folder = self.work / "look" / str(self.looks)
        folder.mkdir(parents=True, exist_ok=True)
        keys = list(dict.fromkeys(k for s in shots for k in s["options"][:2]))

        def get(item: tuple[int, str]) -> tuple[int, str, list[Path]]:
            n, key = item
            clip = self.clips[key]
            path = folder / f"{n}.mp4"
            try:
                if _fetch(clip.get("small") or clip["file"], path) is None:
                    return n, key, []
                frames = frames_of(path, clip["duration"], folder / str(n), self.ffmpeg)
                with_detail = []
                for f in frames:
                    with Image.open(f) as image:
                        with_detail.append(sharpness(image))
                if not frames or sorted(with_detail)[len(with_detail) // 2] < BLURRED:
                    return n, key, []
                self.small[key] = path
                return n, key, frames
            except (OSError, subprocess.SubprocessError):
                return n, key, []

        with ThreadPoolExecutor(3) as pool:
            rows = [r for r in pool.map(get, enumerate(keys, 1)) if r[2]]
        for s in shots:
            s.update(clip=None, picks=[])
        if not rows:
            return
        row_of = {key: n for n, key, _ in rows}
        key_of = {n: key for n, key, _ in rows}
        listed = [
            f"Shot {s['n']} ({s['seconds']:.1f} s){_marks(s)}. Said: \"{s['says']}\". See: {s['seen']}. "
            f"Rows: {', '.join(str(row_of[k]) for k in s['options'] if k in row_of) or 'none'}"
            for s in shots
        ]
        answer = self.ask("cut_clips", CUT, "\n".join(listed), Moments, row_sheets([(n, f) for n, _, f in rows], folder))
        by = {m.shot: m for m in answer.shots}
        taken = set() if taken is None else taken
        for s in shots:
            m = by.get(s["n"])
            if m is None:
                continue
            s["again"], s["instead"] = _searches(m.searches)[:2], m.instead.strip()
            for row, frame, across in ((m.row, m.frame, m.across), (m.second_row, m.second_frame, m.second_across)):
                key = key_of.get(row)
                if key is None or (s.get("nobody") and guard.has_people(self.clips[key])):
                    continue
                clip = self.clips[key]
                at = frame_times(clip["duration"])[min(max(frame, 1), FRAMES) - 1]
                latest = max(0.0, clip["duration"] - s["seconds"] - 0.1)
                start = min(max(0.0, at - 0.35 * s["seconds"]), latest)
                # An opening is on its best moment from the first frame.
                s["picks"].append({"key": key, "from": min(max(0.0, at - 0.1), latest), "across": min(max(across, 0), 100) / 100})
                if s.get("opening") or s.get("subject") or s.get("clip"):
                    continue
                if key in taken:
                    # Another shot has it. Seen again later, it still beats a clip of something else.
                    s.setdefault("wish", (key, start))
                    continue
                taken.add(key)
                s.update(clip=clip | {"key": key}, across=min(max(across, 0), 100) / 100)
                s["from"] = start
                s["people"] = guard.has_people(clip)

    def open_with(self, first: dict[str, Any], ideas: Sequence[dict[str, Any]], about: str, words: Sequence[str], tries: int = 1) -> None:  # fmt: skip
        """Put every possible opening side by side as it would look on a phone, and take the strongest.

        The first shot used to be whatever clip fitted its words: legs on a road in REEL_0104."""

        found: dict[str, dict[str, Any]] = {}
        # One of each idea before a second of any.
        for k in range(2):
            for s in (first, *ideas):
                if k < len(s.get("picks") or []):
                    pick = s["picks"][k]
                    found.setdefault(pick["key"], pick | {"seen": s["seen"]})
        maybe = [p for p in found.values() if p["key"] in self.small and p["key"] not in self.refused][:OPENINGS]
        if not maybe:
            return
        folder = self.work / f"open-{tries}"
        rows = [(n, *self._opens(p, first["seconds"], words, folder / str(n))) for n, p in enumerate(maybe, 1)]
        rows = [r for r in rows if r[1]]
        if not rows:
            return
        listed = f"The video: {about}\nSaid over the opening: \"{first['says']}\"{NOBODY if first.get('nobody') else ''}\n" + "\n".join(
            f"Row {n}: {'hardly moves' if moves < 2 else 'moves a little' if moves < 8 else 'moves a lot'}" for n, _, moves in rows
        )
        answer = self.ask("choose_opening", OPEN, listed, Openings, [opening_sheet([(n, f) for n, f, _ in rows], folder / "sheet.jpg")], room=2500)  # fmt: skip
        marks = {r.row: r for r in answer.rows}
        for n, p in enumerate(maybe, 1):
            if n in marks:
                p.update(stops=marks[n].stops, fits=marks[n].fits, sees=marks[n].sees, best=n == answer.best)
        rated = [p for p in maybe if "stops" in p]
        if not rated:
            return
        # Its own choice, unless its own marks say otherwise by a clear margin.
        rated.sort(key=lambda p: min(p["stops"], p["fits"] + 1) + (1.5 if p["best"] else 0), reverse=True)
        self.opening.setdefault("considered", []).extend(
            {"clip": self.clips[p["key"]]["url"], "sees": p["sees"], "stops": p["stops"], "fits": p["fits"]} for p in rated
        )
        self.of_subject += [p for p in rated if p["fits"] >= OF_SUBJECT]
        top = self._told(rated, folder, {n: f for n, f, _ in rows}, maybe)
        # Kept before anything more is tried: a search that fails must not lose it (REEL_0105).
        self._opened = {
            "clip": self.clips[top["key"]] | {"key": top["key"]}, "from": top["from"], "across": top["across"],
            "seen": top["seen"], "people": guard.has_people(self.clips[top["key"]]), "spare": [p for p in rated if p is not top],
        }  # fmt: skip
        self.opening.update(clip=self.clips[top["key"]]["url"], stops=top["stops"], fits=top["fits"], sees=top["sees"], read=top.get("read"))
        first.update(self._opened)
        unclear = bool(top.get("read")) and not top["read"]["clear"]
        fresh = answer.ideas[:2]
        tries = tries if self.spare() else 0
        if unclear and not fresh and tries > 0:
            fresh = self._other_openings(first, about, top["read"])
        if (unclear or min(top["stops"], top["fits"]) < STRONG) and tries > 0 and (more := _ideas(fresh, first, 300)):
            self.find(more)
            self.spot(more)
            self.look(more)
            if any(s["picks"] for s in more):
                keep = {"picks": [top, *(p for p in rated if p is not top)][:3]}
                self.open_with(first | keep, more, about, words, tries - 1)
                first.update(self._opened)

    def _told(self, rated: Sequence[dict[str, Any]], folder: Path, frames: dict[int, list[Image.Image]], maybe: Sequence[dict[str, Any]]) -> dict[str, Any]:  # fmt: skip
        """The strongest opening from which a stranger can say what the video is about; the strongest if none is."""

        asked = 0
        for p in rated if self.stranger else ():
            if "read" not in p:
                if asked == ASKED:
                    break
                asked += 1
                n = next(n for n, m in enumerate(maybe, 1) if m is p)
                shown = []
                for k in (0, 2):
                    if k < len(frames[n]):
                        shown.append(folder / f"told-{n}-{k}.jpg")
                        frames[n][k].save(shown[-1], quality=88)
                p["read"] = self.stranger(shown)
            if p["read"] is None:
                break  # nobody can look: its own marks decide
            if p["read"]["clear"]:
                return p
        return rated[0]

    def _other_openings(self, first: dict[str, Any], about: str, read: dict[str, Any]) -> list[Idea]:
        """Other first pictures to look for, when a stranger couldn't say what the best one was about."""

        prompt = (
            f"The video: {about}\n\nOnly this line, for its opening. Give one shot, and in `openings` 2 ideas.\nLine 1: {first['says']}\n\n"
            f"The last opening failed. {read['missing']} A stranger saw “{read['saw']}” and took it as “{read['took_it_as']}”."
        )
        try:
            return list(self.ask("other_openings", SPLIT, prompt, Shots, room=1500).openings[:2])
        except NoConnection:
            raise
        except (WriterUnavailable, SpendBlocked):
            return []  # the strongest one so far is still an opening

    def _opens(self, pick: dict[str, Any], seconds: float, words: Sequence[str], folder: Path) -> tuple[list[Image.Image], float]:  # fmt: skip
        """The first moments of an opening, upright and with its words, and how much moves in the first half second."""

        folder.mkdir(parents=True, exist_ok=True)
        frames = []
        for k, at in enumerate((0.0, 0.5, 1.0, max(1.4, min(seconds, 2.5) - 0.1))):
            path = folder / f"{k}.jpg"
            crop = f"scale=360:640:force_original_aspect_ratio=increase,crop=360:640:clip(iw*{pick['across']:.2f}-ow/2\\,0\\,iw-ow):(ih-oh)/2"
            try:
                _run(self.ffmpeg, f"-ss {pick['from'] + at:.3f} -i", self.small[pick["key"]], "-frames:v 1 -vf", [crop], "-q:v 3", path, timeout=60)  # fmt: skip
                with Image.open(path) as image:
                    frames.append(image.convert("RGB"))
            except (OSError, subprocess.SubprocessError):
                break
        if not frames:
            return [], 0.0
        moves = 0.0
        if len(frames) > 1:
            moves = ImageStat.Stat(ImageChops.difference(frames[0].convert("L"), frames[1].convert("L"))).mean[0]
        said = draw_caption(words, 0)
        said = said.resize((360, round(said.height * 360 / said.width)))
        for image in frames:
            image.paste(said, (0, round(CAPTION_TOP / HEIGHT * 640)), said)
        return frames, moves

    def choose(self, lines: Sequence[str], timed: Sequence[Sequence[tuple[str, float]]], seconds: Sequence[float], about: str, pictures: Sequence[str] = ()) -> list[dict[str, Any]]:  # fmt: skip
        """Every shot of the reel with its clip, its moment and what stood in where nothing fitted. ``pictures`` is what
        the writer wanted seen in each line: REEL_0107's had a charity box, and got a mop bucket nobody had asked for."""

        quiet = _quiet_words(timed) if self.faith else [""] * len(lines)
        prompt = f"The video: {about}\n\n" + "\n".join(
            f"Line {i + 1} ({s:.1f} s): {text}" + (f"\n  The writer's pictures: {pictures[i][:400]}" if i < len(pictures) and pictures[i].strip() else "")
            + (f"\n  NOBODY while this is said: {quiet[i]}" if quiet[i] else "")
            for i, (text, s) in enumerate(zip(lines, seconds, strict=True))
        )
        asked = self.ask("plan_shots", SPLIT, prompt, Shots)
        shots = plan_shots(asked, lines, timed, seconds)
        for n, s in enumerate(shots, 1):
            s["n"] = n
        if self.faith:
            _nobody_while_named(shots, timed, seconds)
        if not shots:
            return []
        ideas = _ideas(asked.openings[:4], shots[0], 100)
        subject = _of_the_subject(asked.subject[:4], 200)
        self.hunt([*shots, *ideas, *subject])
        # One of each before a second of any.
        self.of_subject = [s["picks"][k] | {"seen": s["seen"]} for k in range(2) for s in subject if k < len(s.get("picks") or [])]
        chunks = caption_chunks(timed, seconds)
        try:
            self.open_with(shots[0], ideas, about, [w for w, _ in chunks[0]] if chunks else [])
        except NoConnection:
            raise
        except (WriterUnavailable, SpendBlocked):
            pass  # no money left to compare them: the first shot keeps the best clip so far
        except Exception as exc:  # looking for something better never loses a paid script and voice
            log.warning("the opening was not improved further: %s", exc, exc_info=True)
        opened = (shots[0].get("clip") or {}).get("key")
        for s in shots[1:]:
            if opened and s.get("clip") and s["clip"]["key"] == opened:
                s.update(clip=None, wish=(opened, s["from"]))  # the opening has it now
        # The first shot's old clip is free again, and may be just what another shot asked for.
        held = {s["clip"]["key"] for s in shots if s.get("clip")}
        for s in shots[1:]:
            free = next((p for p in s.get("picks") or [] if p["key"] not in held and p["key"] not in self.refused), None)
            if not s.get("clip") and free:
                held.add(free["key"])
                s.update(clip=self.clips[free["key"]] | {"key": free["key"]}, across=free["across"], people=guard.has_people(self.clips[free["key"]]))
                s["from"] = free["from"]
        # Who said it can't be filmed: another picture of the subject is what belongs there.
        self.borrow([s for s in shots[1:] if s.get("nobody")], shots)
        # What nothing fitted is asked for again in other words before it settles for the clip beside it.
        for _ in range(TRIES - 1):
            bare = [s for s in shots if not s.get("clip") and s.get("again")]
            if not bare or not self.spare():
                break
            self.other_words(bare)
            self.hunt(bare, {s["clip"]["key"] for s in shots if s.get("clip")})
        self.borrow(shots[1:], shots)
        return shots

    def borrow(self, some: Sequence[dict[str, Any]], shots: Sequence[dict[str, Any]]) -> None:
        """For shots without a clip, the openings that weren't used: REEL_0107 left a minaret, a Quran and a lit window
        lying there and showed the same water and plant again."""

        held = {s["clip"]["key"] for s in shots if s.get("clip")}
        for s in some:
            if s.get("clip"):
                continue
            for p in self.of_subject:
                clip = self.clips[p["key"]]
                latest = clip["duration"] - s["seconds"] - 0.1
                if p["key"] in held or p["key"] in self.refused or latest < 0 or (s.get("nobody") and guard.has_people(clip)):
                    continue
                held.add(p["key"])
                s.update(clip=clip | {"key": p["key"]}, across=p["across"], people=guard.has_people(clip), seen=p["seen"])
                s["from"] = min(p["from"], latest)
                if not s.get("nobody"):
                    s["loose"] = True  # about the subject, not about these very words
                break

    @staticmethod
    def other_words(shots: Sequence[dict[str, Any]]) -> None:
        for s in shots:
            s["searches"] = s["again"]
            s["seen"] = s.get("instead") or s["seen"]

    def hunt(self, shots: Sequence[dict[str, Any]], taken: set[str] | None = None) -> None:
        """Search, look at what is found, search again in other words for what isn't, and choose the moments."""

        self.find(shots)
        self.spot(shots)
        for _ in range(TRIES):
            poor = [s for s in shots if not s["options"] and s["again"]]
            if not poor or not self.spare():
                break
            self.other_words(poor)
            self.find(poor)
            self.spot(poor)
        self.look(shots, taken)

    def check(self, shots: list[dict[str, Any]], sources: dict[str, Path]) -> list[str]:
        """What is really on screen, looked at once more: a clip that doesn't show what is said, or breaks a rule of the
        page, is out and another is looked for. What replaces it is looked at too; if that is no better, a moment that
        passed is seen again. Says what was wrong; a shot no passed moment can cover is left empty."""

        folder = self.work / "check"
        gone: list[str] = []
        todo = list(shots)
        others: list[dict[str, Any]] = []
        for last in (False, True):
            todo = [s for s in [*todo, *others] if s.get("clip")]
            if not todo:
                break
            out_of_the_dark([s for s in todo if s.get("carries") is not None], sources, self.ffmpeg, drop=False)
            rows = [(s["n"], frames_of(sources[s["clip"]["key"]], s["seconds"], folder / f"{last}-{s['n']}", self.ffmpeg, start=s["from"])) for s in todo]  # fmt: skip
            listed = "\n".join(f"Row {s['n']}{NOBODY if s.get('nobody') else ''}. Said: \"{s['says']}\"" for s in todo)
            blank = {n for n, frames in rows if not frames}
            system = LOOK + CHECK if self.faith else LOOK
            try:
                seen = {r.row: r for r in self.ask("check_clips", system, listed, Looked, row_sheets(rows, folder)).rows}
            except NoConnection:
                raise
            except (WriterUnavailable, SpendBlocked):
                if not last:
                    raise
                seen = {}  # nobody saw the new ones, so they are out, and moments that passed cover for them
            bad = []
            for s in todo:
                r = None if s["n"] in blank else seen.get(s["n"])
                s["people"] = r is None or r.person
                if self.faith:
                    why = "not looked at" if r is None else r.wrong.strip() or ("somebody is in it" if s.get("nobody") and r.person else "")
                else:
                    why = "not looked at" if last and not seen else ""
                # The opening was already chosen against others, by eye and with its words on it.
                # The second time round there is nothing better to be had, and only a rule still counts.
                if not why and not last and r is not None and r.shows < 1 and not (s["n"] == 1 and self.opening) and not s.get("nobody") and not s.get("loose"):
                    why = "doesn't show what is said"
                if s["n"] > 500:
                    # It only takes the place of the clip that is there if it is plainly better.
                    if not why and r is not None and r.shows >= (1 if s["again_seen"] else 2):
                        mine = next(x for x in shots if x["n"] == s["n"] - 500)
                        mine.update({k: s[k] for k in ("clip", "from", "across", "people")})
                        mine.pop("carries", None)
                    elif why:
                        self.refused.add(s["clip"]["key"])
                    continue
                if why:
                    gone.append(f"{s['clip']['url']}: {why}")
                    bad.append(s)
                    s["again"] = _searches(r.searches)[:2] if r is not None else []
                    self.refused.add(s["clip"]["key"])
            wrong = {s["n"] for s in bad}
            todo = [s for s in shots if s["n"] in wrong]
            for s in todo:
                s.update(clip=None, wish=None)
                s.pop("carries", None)
                s.pop("loose", None)
            if last:
                break
            others = self.others_for(shots, seen)
            if not bad and not others:
                break
            self.replace(todo, shots, sources, others)
            fill_gaps(shots)
        fill_with_checked(shots)
        return gone

    def others_for(self, shots: Sequence[dict[str, Any]], seen: dict[int, Seen]) -> list[dict[str, Any]]:
        """Shots that pass but could be better, as shots of their own to search for beside them: a clip seen a second
        time, or one only loosely about the words (a robin on "something so small" in REEL_0108)."""

        if self.left() < KEEP_GBP + 2 * ROUND_GBP:
            return []
        out = []
        for s in shots[1:]:
            r = seen.get(s["n"])
            again = s.get("carries") is not None
            if not s.get("clip") or r is None or not _searches(r.searches) or not (again or (r.shows == 1 and not s.get("nobody") and not s.get("loose"))):
                continue
            out.append({k: s[k] for k in ("line", "at", "seconds", "says", "seen", "nobody", "searches") if k in s}
                       | {"n": s["n"] + 500, "clip": None, "again": _searches(r.searches)[:2], "again_seen": again})  # fmt: skip
        return sorted(out, key=lambda s: (not s["again_seen"], -s["seconds"]))[:MOST_LOOSE]

    def replace(self, bad: Sequence[dict[str, Any]], shots: Sequence[dict[str, Any]], sources: dict[str, Path], others: Sequence[dict[str, Any]] = ()) -> None:  # fmt: skip
        """Other clips for these shots: the next best opening, or a new search. ``others`` are looked for along the way."""

        for s in bad:
            for p in s.get("spare") or []:
                if p["key"] not in self.refused:
                    s.update(clip=self.clips[p["key"]] | {"key": p["key"]}, across=p["across"], people=guard.has_people(self.clips[p["key"]]))
                    s["from"] = p["from"]
                    break
        bare = [s for s in [*bad, *others] if not s.get("clip") and s.get("again")]
        if bare:
            self.other_words(bare)
            try:
                self.hunt(bare, {s["clip"]["key"] for s in shots if s.get("clip")})
            except NoConnection:
                raise
            except (WriterUnavailable, SpendBlocked):
                pass  # no money for others: moments that passed cover for them, and a spare is still fetched
        self.borrow(bad, shots)
        fresh = [s for s in [*bad, *others] if s.get("clip") and s["clip"]["key"] not in sources]
        if fresh:
            sources.update(fetch_full(fresh, self.work))
            out_of_the_dark(fresh, sources, self.ffmpeg)


def fetch_full(shots: Sequence[dict[str, Any]], work: Path) -> dict[str, Path]:
    """The chosen clips at full size. One that can't be had is a shot without a clip."""

    folder = work / "full"
    folder.mkdir(exist_ok=True)
    clips = {s["clip"]["key"]: s["clip"] for s in shots if s.get("clip")}

    def get(item: tuple[int, str]) -> tuple[str, Path | None]:
        n, key = item
        clip, name = clips[key], key.replace(":", "-") or str(n)
        got = _fetch(clip.get("large") or clip["file"], folder / f"{name}.mp4")
        return key, got or _fetch(clip["file"], folder / f"{name}-small.mp4")

    with ThreadPoolExecutor(3) as pool:
        out = {key: path for key, path in pool.map(get, enumerate(clips)) if path is not None}
    for s in shots:
        if s.get("clip") and s["clip"]["key"] not in out:
            s["clip"] = None
    return out


def _black(clip: Path, ffmpeg: str, start: float = 0.0, seconds: float | None = None) -> list[tuple[float, float]]:
    """When a clip is black, a tenth of a second or more of it."""

    cmd = [ffmpeg, "-hide_banner", "-nostats", "-ss", f"{start:.3f}", *(["-t", f"{seconds:.3f}"] if seconds else []), "-i", str(clip),
           "-an", "-vf", "scale=160:-2,blackdetect=d=0.1:pic_th=0.97:pix_th=0.08", "-f", "null", "-"]  # fmt: skip
    try:
        told = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=120, check=True).stderr
    except (OSError, subprocess.SubprocessError):
        return []
    return [(start + float(a), start + float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", told)]


def out_of_the_dark(shots: Sequence[dict[str, Any]], sources: dict[str, Path], ffmpeg: str, drop: bool = True) -> None:
    """Move a shot off the black between two pictures of its clip: REEL_0108's bin was half a second of nothing.

    A clip with no stretch long enough is no clip (``drop``)."""

    for s in shots:
        if not s.get("clip") or s["clip"]["key"] not in sources:
            continue
        path, need = sources[s["clip"]["key"]], s["seconds"]
        if not _black(path, ffmpeg, s["from"], need):
            continue
        length, at, free = float(s["clip"]["duration"]), 0.0, []
        for a, b in [*_black(path, ffmpeg), (length, length)]:
            if a - at >= need + 0.2:
                free.append((at + 0.1 if at else 0.0, a - need - 0.1))
            at = b
        if free:
            s["from"] = min((min(max(s["from"], a), b) for a, b in free), key=lambda new: abs(new - s["from"]))
        elif drop:
            s["clip"] = None


#: The clip key of a picture made here, when no clip may be shown.
PLAIN = "plain:backdrop"


def plain_where_bare(shots: Sequence[dict[str, Any]], sources: dict[str, Path], work: Path, ffmpeg: str) -> None:
    """Words nothing may be shown over are said over slow, dark colour: nothing wrong is shown, and the reel is made."""

    bare = [s for s in shots if not s.get("clip")]
    if not bare:
        return
    long = max(s["seconds"] for s in bare) + 2.0
    path = work / "plain.mp4"
    subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", f"gradients=s=540x960:c0=0x14213d:c1=0x26445a:x0=0:y0=0:x1=540:y1=960:speed=0.01:r={FPS}:d={long:.2f}",
         "-vf", "scale=1080:1920", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(path)],
        capture_output=True, timeout=180, check=True,
    )  # fmt: skip
    sources[PLAIN] = path
    for s in bare:
        s.update(clip={"key": PLAIN, "url": "", "file": "", "duration": long}, across=0.5, people=False, loose=True)
        s["from"] = 0.0
        s.pop("carries", None)


def build(shots: Sequence[dict[str, Any]], sources: dict[str, Path], chunks: Any, sound: Path | None, total: float, work: Path, out: Path, ffmpeg: str, pops: Sequence[dict[str, Any]] = ()) -> None:  # fmt: skip
    """The finished reel."""

    todo = pieces(shots)
    parts = [work / f"part-{n}.mp4" for n in range(len(todo))]

    def cut(n: int) -> None:
        p, shot = todo[n], shots[todo[n]["shot"]]
        until = todo[n + 1]["at"] if n + 1 < len(todo) else total
        cut_piece(
            sources[shot["clip"]["key"]], parts[n], start=p["from"], length=shot["clip"]["duration"],
            frames=max(1, round(until * FPS) - round(p["at"] * FPS)), across=shot["across"], close=p["close"], ffmpeg=ffmpeg,
        )

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(cut, range(len(todo))))
    # A word that fills the screen isn't written under itself too.
    big = [p for p in pops if p["kind"] == "card"]
    states = [(a, b, [], -1) if any(p["at"] - 0.05 <= a < p["until"] - 0.05 for p in big) else (a, b, w, said) for a, b, w, said in caption_states(chunks, total)]
    assemble(parts, states, sound, total, work, out, ffmpeg, pops)


def shown(shots: Sequence[dict[str, Any]]) -> float:
    """The share of the reel whose picture shows what is being said."""

    total = sum(s["seconds"] for s in shots) or 1.0
    return sum(s["seconds"] for s in shots if s.get("clip") and s.get("carries") is None and not s.get("loose")) / total


#: Always written with a capital here, wherever they stand.
_ALWAYS = {"I", "I'm", "I've", "I'll", "I'd", "Allah", "Allah's", "Quran", "Qur'an", "Prophet", "Prophet's", "Islam", "Muslim", "Muslims", "Ramadan"}


def _names(words: Sequence[str]) -> set[str]:
    """The words that keep their capitals: names. The first word of a sentence has one only for being first."""

    names, first = set(_ALWAYS), True
    for w in words:
        clean = spoken._clean(w)
        holy = guard._HOLY.fullmatch(clean.removesuffix("'s").removesuffix("’s"))  # "Aisha reported that": REEL_0104
        if clean[:1].isupper() and (not first or holy or (len(clean) > 1 and clean.isupper())):
            names.add(clean)
        first = w.rstrip("\"'”’)")[-1:] in (".", "!", "?", ":")
    return names


def caption_chunks(timed: Sequence[Sequence[tuple[str, float]]], seconds: Sequence[float]) -> list[list[tuple[str, float]]]:
    """The words two or three at a time, on the reel's own clock."""

    out: list[list[tuple[str, float]]] = []
    names = _names([w for words in timed for w, _ in words])
    for i, words in enumerate(timed):
        start, cur = sum(seconds[:i]), []
        for w, at in words:
            if cur and (len(cur) >= spoken.MAX_WORDS or len(" ".join(x for x, _ in cur)) + 1 + len(w) > spoken.MAX_CHARS):
                out.append(cur)
                cur = []
            said = spoken._clean(w)
            cur.append((said if said in names else said.lower(), start + at))
            if w[-1:] in ".!?,;:":
                out.append(cur)
                cur = []
        if cur:
            out.append(cur)
    return [[(w, at) for w, at in c if w] for c in out if any(w for w, _ in c)]
