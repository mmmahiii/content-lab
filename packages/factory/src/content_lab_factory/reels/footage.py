"""Reels told by a narrator over real, free video clips.

Mahi, 31 December 2026, on a trial put together by hand: "yes 100% i would post that. i want this to be
another distinguished choice in the app, that outputs videos like that."

What a person did by hand there, the app does here: split what is said into shots of one to three seconds,
think of what to search for, look at what the free library has, pick the clip and the moment in it, and cut
it all to the voice with every word on screen as it is said. A shot nothing fits is never given a wrong or
blurred clip: the good clip beside it carries on instead, and a reel with too many of those says so.
"""

from __future__ import annotations

import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageStat
from pydantic import BaseModel, Field

from content_lab_factory.reels import captions as spoken
from content_lab_factory.reels import explain
from content_lab_factory.reels import faith as guard
from content_lab_factory.render.text import load_font

FPS = 30
WIDTH, HEIGHT = 1080, 1920
THINKER, SPOTTER = "claude-sonnet-5-5", "claude-haiku-5-5"
#: One clip on screen: shorter can't be read, longer than this is cut to another moment of it.
SHORTEST, LONGEST = 0.7, 3.6
#: Times one clip may be seen in a reel, other moments of it included.
MOST_USES = 2
PER_SHOT = 8
FRAMES = 6
#: Share of the reel that has to show what is said. Under the first it isn't made, under the second
#: somebody has to look at it.
STOP_UNDER, LOOK_UNDER = 0.5, 0.8
#: How sharp a frame is (see :func:`sharpness`). Under this it looks out of focus on a phone.
BLURRED = 11.0
#: Clips the page's last reels used are left alone.
RECENT_REELS = 12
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
"batter poured into a pan; then, on 'too hot', smoke coming off a pan". Each is one plain thing people do or have,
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
is a mosque."""


# ---- what the models fill in ----------------------------------------------------------------------


class Shot(BaseModel):
    line: int = Field(description="Number of the line it goes with")
    from_words: str = Field(description="The first 2-4 words of the line it comes in on, copied exactly")
    seen: str = Field(description="What we must see in the clip, under 15 words")
    searches: list[str] = Field(description="2 or 3 searches, 1-3 plain words each, best first")


class Shots(BaseModel):
    shots: list[Shot]


class Fit(BaseModel):
    shot: int
    clips: list[int] = Field(description="Up to 3 clip numbers that show it, best first; empty if none does")
    searches: list[str] = Field(description="When none does: 2 other searches, 1-3 words. Else empty")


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


class Moments(BaseModel):
    shots: list[Moment]


class Seen(BaseModel):
    row: int
    person: bool = Field(description="Whether a person, or any part or shadow of one, is in any of its frames")
    wrong: str = Field(description="Which rule it breaks, in a few words. Empty if none")


class Looked(BaseModel):
    rows: list[Seen]


SPLIT = """You are the editor of a short vertical video: a narrator talks, and real clips from a free stock video
library show what is said. You get the narrator's lines. Split them into shots and say what to search for.

- A new shot about every 1 to 3 seconds (3 to 8 words). The first shot of a line comes in on its first words.
- `seen`: one plain thing that is happening, the way somebody would have filmed it: "batter poured into a hot pan".
  It shows what these words mean here, at a glance, with the sound off. Think of the whole video: "it's
  rubbish" about a pancake is a pancake going in a bin, not a landfill.
- What can't be filmed (an opinion, a number, a joke) gets what the person in it would be doing or looking at.
- Every shot shows something different. The first one is the subject itself, close and moving.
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
private about them (a thief, an illness, a bad mother): use hands, backs or things there. Leave out blurred, dark, dated-looking or animated clips, and ones with
writing or a logo on them. A protest, a flag or a uniform says something of its own: only when that is the subject.
A clip is the first choice of one shot only. If nothing fits a shot, leave its clips empty and give 2 other searches,
simpler and more common than the ones tried."""

CUT = """You are cutting a short vertical video out of stock clips. Each row of the sheets is one clip, six frames in
order of time, with its row number on the left. For each shot you get the words said over it, what we must see, and
its rows. Choose the row and the frame in which it is really happening: the pour, the flip, the bite, not the moment
before. The video is upright, so only a third of a wide picture's width is kept, around the place you give in `across`:
the middle of the thing these words are about, the chocolate rather than whoever holds it.

Be strict. A row that is out of focus, too dark to read, or shows something else is not used: say 0 and the clip next to
it carries on, which is better than a wrong picture. Each clip is used for one shot, and shots that follow each other
should not look the same."""

CHECK = """You are the last look before a video is published. Each row of the sheets is what is really on screen during one
shot, in order of time, with its row number on the left. For every row say whether anybody is in it, and whether it
breaks a rule below. Look at the background too: a church tower, a wine glass on the table, a cross on a wall, a woman
walking past without a headscarf. Say it when you are not sure. Whether it is a good picture is not your job."""


# ---- the pieces ------------------------------------------------------------------------------------


def plan_shots(asked: Shots, lines: Sequence[str], timed: Sequence[Sequence[tuple[str, float]]], seconds: Sequence[float]) -> list[dict[str, Any]]:  # fmt: skip
    """The shots in order, with when each comes in and goes, on the words the narrator really said."""

    starts = [sum(seconds[:i]) for i in range(len(seconds))]
    total = sum(seconds)
    out: list[dict[str, Any]] = []
    for i, start in enumerate(starts):
        after, here = 0, []
        for shot in (s for s in asked.shots if s.line == i + 1):
            found = explain.moment(shot.from_words, list(timed[i]), after)
            if not here:
                at = start
            elif found is None:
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
        shot["says"] = _said_during(shot, lines, timed, starts)
    return out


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
        for k in sorted(may, key=lambda k: (shots[k]["clip"].get("key") != wish if wish else False, abs(k - n), k > n)):
            if uses[k] < MOST_USES and room(k) >= shot["seconds"] - 0.2:
                break
        else:
            free = [k for k in may if room(k) >= 0.8] or may
            k = min(free, key=lambda k: (uses[k], abs(k - n)))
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
        may = [k for k in fine if shots[k]["seconds"] >= shot["seconds"] and not (shot.get("nobody") and shots[k].get("people"))]  # fmt: skip
        if shot.get("clip") or not may:
            continue
        # Straight after itself the same moment looks like a fault, and three times is plain dull.
        k = min(may, key=lambda k: (sum(s.get("carries") == k for s in shots), abs(k - n) == 1, abs(k - n)))
        shot.update(clip=shots[k]["clip"], across=shots[k].get("across", 0.5), carries=k, people=shots[k].get("people"))
        shot["from"] = shots[k]["from"]


def pieces(shots: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """What is cut together: a long shot is two, the second one closer, so something changes on screen."""

    out = []
    for n, s in enumerate(shots):
        parts = 2 if s["seconds"] > LONGEST else 1
        each = s["seconds"] / parts
        for p in range(parts):
            close = 1.22 if p or s.get("carries") is not None else 1.0
            out.append({"shot": n, "at": s["at"] + p * each, "seconds": each, "from": s["from"] + p * each, "close": close})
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


def assemble(parts: Sequence[Path], states: Sequence[tuple[float, float, list[str], int]], sound: Path | None, total: float, work: Path, out: Path, ffmpeg: str) -> None:  # fmt: skip
    """The pieces in order, the words over them and the voice under them."""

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
    mixed = f"[1:v]fps={FPS},format=rgba[w];[0:v][w]overlay=0:{CAPTION_TOP}:eof_action=pass,format=yuv420p[v]"
    voice = ["-i", sound.resolve()] if sound else []
    heard = "-map 2:a -c:a aac -b:a 192k -ar 48000" if sound else ""
    _run(
        ffmpeg, "-f concat -safe 0 -i parts.txt -f concat -safe 0 -i words.txt", voice, "-filter_complex", [mixed],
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


class Editor:
    """Finds the clips for one reel. ``search`` is the free library's, ``avoid`` the clips this page just used."""

    def __init__(self, *, writer: Any, search: Callable[[str], list[dict[str, Any]]], reel_id: str, work: Path,
                 ffmpeg: str, left: Callable[[], float], avoid: set[str] | None = None, faith: bool = False) -> None:  # fmt: skip
        self.writer = getattr(writer, "active", writer)
        self.search, self.reel_id, self.work, self.ffmpeg, self.left = search, reel_id, work, ffmpeg, left
        self.avoid = avoid or set()
        self.faith = faith
        self.extra = FAITH if faith else ""
        self.clips: dict[str, dict[str, Any]] = {}
        self.numbers: dict[int, str] = {}
        self.searched: dict[str, list[str]] = {}

    def ask(self, purpose: str, system: str, prompt: str, output: type[BaseModel], images: Sequence[Path] = (), *, best: str = THINKER, room: int = 6000) -> Any:  # fmt: skip
        """The better model while the reel's money lasts, the cheap one after that."""

        asked: dict[str, Any] = {"estimate_input_tokens": (len(system) + len(prompt)) // 3 + 600}
        if str(getattr(self.writer, "model", "")).startswith("claude-"):
            tokens = asked["estimate_input_tokens"] + 1600 * len(images)
            price = self.writer.estimate_gbp(input_tokens=tokens, output_tokens=room, model=best)
            asked["model"] = best if price <= self.left() else SPOTTER
            if asked["model"] == SPOTTER:
                room = min(room, 3000)  # it answers in a few hundred: holding more back stops a reel short of money
        return self.writer.structured(
            purpose=purpose, system=system + self.extra, prompt=prompt, output=output, images=list(images),
            subject=self.reel_id, max_tokens=room, effort="low", **asked,
        )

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
            f"Shot {s['n']}{NOBODY if s.get('nobody') else ''}. Said: \"{s['says']}\". See: {s['seen']}. Tried: {', '.join(s['searches'])}. "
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

    def look(self, shots: Sequence[dict[str, Any]]) -> None:
        """Open the best clips and choose the moment. A blurred one is out before anybody is asked."""

        folder = self.work / "look"
        folder.mkdir(exist_ok=True)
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
                return n, key, frames
            except (OSError, subprocess.SubprocessError):
                return n, key, []

        with ThreadPoolExecutor(3) as pool:
            rows = [r for r in pool.map(get, enumerate(keys, 1)) if r[2]]
        for s in shots:
            s.update(clip=None)
        if not rows:
            return
        row_of = {key: n for n, key, _ in rows}
        key_of = {n: key for n, key, _ in rows}
        listed = [
            f"Shot {s['n']} ({s['seconds']:.1f} s){NOBODY if s.get('nobody') else ''}. Said: \"{s['says']}\". See: {s['seen']}. "
            f"Rows: {', '.join(str(row_of[k]) for k in s['options'] if k in row_of) or 'none'}"
            for s in shots
        ]
        answer = self.ask("cut_clips", CUT, "\n".join(listed), Moments, row_sheets([(n, f) for n, _, f in rows], folder))
        by = {m.shot: m for m in answer.shots}
        taken: set[str] = set()
        for s in shots:
            m = by.get(s["n"])
            if m is None:
                continue
            for row, frame, across in ((m.row, m.frame, m.across), (m.second_row, m.second_frame, m.second_across)):
                key = key_of.get(row)
                if key is None or (s.get("nobody") and guard.has_people(self.clips[key])):
                    continue
                clip = self.clips[key]
                at = frame_times(clip["duration"])[min(max(frame, 1), FRAMES) - 1]
                latest = max(0.0, clip["duration"] - s["seconds"] - 0.1)
                start = min(max(0.0, at - 0.35 * s["seconds"]), latest)
                if key in taken:
                    # Another shot has it. Seen again later, it still beats a clip of something else.
                    s.setdefault("wish", (key, start))
                    continue
                taken.add(key)
                s.update(clip=clip | {"key": key}, across=min(max(across, 0), 100) / 100)
                s["from"] = start
                break

    def choose(self, lines: Sequence[str], timed: Sequence[Sequence[tuple[str, float]]], seconds: Sequence[float], about: str) -> list[dict[str, Any]]:  # fmt: skip
        """Every shot of the reel with its clip, its moment and what stood in where nothing fitted."""

        prompt = f"The video: {about}\n\n" + "\n".join(
            f"Line {i + 1} ({s:.1f} s): {text}" for i, (text, s) in enumerate(zip(lines, seconds, strict=True))
        )
        asked = self.ask("plan_shots", SPLIT, prompt, Shots)
        shots = plan_shots(asked, lines, timed, seconds)
        for n, s in enumerate(shots, 1):
            s["n"] = n
        if self.faith:
            _nobody_while_named(shots, timed, seconds)
        if not shots:
            return []
        self.find(shots)
        self.spot(shots)
        poor = [s for s in shots if not s["options"] and s["again"]]
        if poor:
            for s in poor:
                s["searches"] = s["again"]
            self.find(poor)
            self.spot(poor)
        self.look(shots)
        for s in shots:
            s["people"] = bool(s.get("clip")) and guard.has_people(s["clip"])
        return shots

    def check(self, shots: list[dict[str, Any]], sources: dict[str, Path]) -> list[str]:
        """What is really on screen, looked at once more for a page with rules of its own: a clip that breaks one is
        out, and so is what replaces it if that does too: then a moment that passed is seen again. Says what was wrong;
        a shot no passed moment can cover is left empty."""

        folder = self.work / "check"
        gone: list[str] = []
        todo = list(shots)
        for last in (False, True):
            todo = [s for s in todo if s.get("clip")]
            if not todo:
                break
            rows = [(s["n"], frames_of(sources[s["clip"]["key"]], s["seconds"], folder / f"{last}-{s['n']}", self.ffmpeg, start=s["from"])) for s in todo]  # fmt: skip
            listed = "\n".join(f"Row {s['n']}{NOBODY if s.get('nobody') else ''}. Said: \"{s['says']}\"" for s in todo)
            blank = {n for n, frames in rows if not frames}
            seen = {r.row: r for r in self.ask("check_clips", CHECK, listed, Looked, row_sheets(rows, folder)).rows}
            bad = []
            for s in todo:
                r = None if s["n"] in blank else seen.get(s["n"])
                s["people"] = r is None or r.person
                why = "not looked at" if r is None else r.wrong.strip() or ("somebody is in it" if s.get("nobody") and r.person else "")
                if why:
                    gone.append(f"{s['clip']['url']}: {why}")
                    bad.append(s)
            for s in bad:
                s.update(clip=None, wish=None)
                s.pop("carries", None)
            if last or not bad:
                break
            fill_gaps(shots)
            todo = bad
        fill_with_checked(shots)
        return gone


def fetch_full(shots: Sequence[dict[str, Any]], work: Path) -> dict[str, Path]:
    """The chosen clips at full size. One that can't be had is a shot without a clip."""

    folder = work / "full"
    folder.mkdir(exist_ok=True)
    clips = {s["clip"]["key"]: s["clip"] for s in shots if s.get("clip")}

    def get(item: tuple[int, str]) -> tuple[str, Path | None]:
        n, key = item
        clip, look = clips[key], work / "look"
        got = _fetch(clip.get("large") or clip["file"], folder / f"{n}.mp4")
        return key, got or _fetch(clip["file"], look / f"again-{n}.mp4")

    with ThreadPoolExecutor(3) as pool:
        out = {key: path for key, path in pool.map(get, enumerate(clips)) if path is not None}
    for s in shots:
        if s.get("clip") and s["clip"]["key"] not in out:
            s["clip"] = None
    return out


def build(shots: Sequence[dict[str, Any]], sources: dict[str, Path], chunks: Any, sound: Path | None, total: float, work: Path, out: Path, ffmpeg: str) -> None:  # fmt: skip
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
    assemble(parts, caption_states(chunks, total), sound, total, work, out, ffmpeg)


def shown(shots: Sequence[dict[str, Any]]) -> float:
    """The share of the reel whose picture shows what is being said."""

    total = sum(s["seconds"] for s in shots) or 1.0
    return sum(s["seconds"] for s in shots if s.get("clip") and s.get("carries") is None) / total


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
