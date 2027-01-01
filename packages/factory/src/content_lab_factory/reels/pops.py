"""What pops up over real clips on the word it goes with: icons, a source, a number, the Prophet's name.

Mahi, 1 January 2027, on somebody else's reel: "this reel is basically what we have now with the stock footage
and text, and then some more stuff ontop. Can we improve the stock system to do this without any cost at all.
Should we store the animations and icons etc so the system can reuse it".

Everything is stored with the app (assets/pops), chosen by plain rules from the words as they are heard, and drawn
here. Nobody is asked and nothing is paid. A wrong icon is worse than none, so a word that could mean two things
isn't in the list, a thing already seen in the clip isn't shown twice, and "never gets tired" gets no tired icon.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from content_lab_factory.reels import faith as guard
from content_lab_factory.render.text import load_font

FOLDER = Path(__file__).parent.parent / "assets" / "pops"
FPS = 30
WIDTH, HEIGHT = 1080, 1920
#: Where they stand: under the app's own buttons, over the words being said.
MIDDLE, SIZE = 700, 620
#: The opening is where people decide to stay, so something may come up from the first word. Mahi, 1 January 2027: "why is
#: your app blocking the first 1.5 seconds?"
FIRST = 0.1
#: One for about every so many seconds, and the clip alone for a moment between two. Mahi on reel 112, which had one in
#: 23 seconds: "it barely used any icons". The reel they showed has six in 27, two of them right after each other.
EVERY, BETWEEN = 2.7, 0.35
#: The same one may come back after so many seconds.
AGAIN = 9.0
#: Letters a second when a source is typed: slow enough to be seen and heard.
TYPED = 24
#: How long one is up, and how long before its word it starts to move, so that it lands on it.
SHORTEST, USUAL, LONGEST = 1.0, 1.5, 2.4
LEAD = 0.18
#: A big word needs this long to be read.
BIG_WORD = 0.42
YELLOW = (255, 226, 61, 255)

_TURNS = {"however", "instead", "suddenly", "unfortunately", "surprisingly", "incredibly", "wrong", "nope", "finally", "but", "until", "except", "actually"}
_NOT = re.compile(r"^(?:not|never|no|nobody|nothing|without|don't|doesn't|didn't|isn't|aren't|wasn't|weren't|can't|cannot|couldn't|won't|wouldn't|shouldn't|hasn't|haven't|stop|less|nor)$")
_FIGURE = re.compile(r"^[£$€]?\d[\d,]*(?:\.\d+)?(?:%|k|m|bn)?$", re.IGNORECASE)
_UNITS = {"percent": "%", "million": " million", "billion": " billion", "trillion": " trillion", "thousand": ",000", "times": "x"}
#: "Eight months", "six weeks": a small number is worth showing with what it counts.
_COUNTS = {w: str(n) for n, w in enumerate(["two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty"], 2)}
_COUNTS |= {"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "ninety": "90"}
_COUNTED = {"seconds", "minutes", "hours", "days", "nights", "weeks", "months", "years", "times", "steps", "degrees", "inches", "feet", "miles", "metres", "cm", "km", "kilos", "grams",
            "litres", "lines", "words", "people", "prayers", "verses", "slices", "calories", "pages", "rules", "things", "reasons"}  # fmt: skip
#: After one of these it is only the end of a number: "two or three", "twenty five", "a hundred and six".
_PART = {"or", "to", "and", "hundred", "thousand", "million", "point", "minus", "seventy", "eighty"}
#: Pounds are money only where money is talked about: "she lost 100 pounds" isn't.
_MONEY = re.compile(r"\b(?:cost\w*|pay\w*|paid|spen[dt]\w*|sav(?:e|ed|ing|ings)|price\w*|bills?|money|cash|worth|charity|donat\w+|cheap\w*|expensive|earn\w*|sold|sell\w*|buy\w*|bought|rent|wages?|salary|fine|debt|owe\w*|tax\w*)\b")
_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
#: Signs that would stand for Allah or for what He gives, when a line is about Him. A mountain or a book doesn't.
_SIGNS = re.compile(r"heart|star|sun|moon|light|crown|medal|trophy|gem|candle|fire|shield|eye|ear|mouth|hand|bulb|gift|money|coin|king")
_BOOKS = re.compile(r"(?:^| )(?:quran|qur'an|(?:al-)?bukhari|sahih muslim)$")  # "a Muslim" is a person
_MUHAMMAD = re.compile(r"^(?:muhammad|mohammed|mohammad)$")
_SAID = {"said", "says", "asked", "told", "reported", "taught", "hadith", "verse", "reads"}


def _plain(word: str) -> str:
    return re.sub(r"[^\w'%£$€.,-]", "", word.replace("’", "'")).strip(".,-'").casefold()


@lru_cache(maxsize=1)
def library() -> dict[tuple[str, ...], tuple[str, str, frozenset[str]]]:
    """Every word or few words there is something for: the icon, how it moves and its marks."""

    out: dict[tuple[str, ...], tuple[str, str, frozenset[str]]] = {}
    for line in (FOLDER / "words.txt").read_text(encoding="utf-8").splitlines():
        if not (m := re.match(r"^([\w-]+) \[([\w-]+)((?:, \w+)*)\] = (.+)$", line)):
            continue
        what = (m[1], m[2], frozenset(x.strip() for x in m[3].split(",") if x.strip()))
        for said in m[4].split(", "):
            out.setdefault(tuple(said.split()), what)
    return out


def _found(words: Sequence[str], at: int) -> tuple[int, tuple[str, str, frozenset[str]]] | None:
    """The longest thing in the list that starts with this word, and how many words it is."""

    known = library()
    for n in range(min(5, len(words) - at), 0, -1):
        said = tuple(words[at : at + n])
        last = said[-1].removesuffix("'s")
        for form in (last, re.sub(r"s$", "", last), re.sub(r"(?<=[sxzh])es$", "", last), re.sub(r"ies$", "y", last)):
            # Two letters less may be another word altogether: "news" isn't "new".
            if (got := known.get((*said[:-1], form))) and (form == last or len(form) > 2):
                return n, got
    return None


def _word_list(timed: Sequence[Sequence[tuple[str, float]]], seconds: Sequence[float]) -> list[dict[str, Any]]:
    """Every word with its time on the reel's own clock and the sentence it is in."""

    out: list[dict[str, Any]] = []
    sentence, first = 0, True
    for i, words in enumerate(timed):
        for w, at in words:
            out.append({"word": _plain(w), "as": w, "at": sum(seconds[:i]) + at, "line": i, "sentence": sentence, "first": first})
            first = w.rstrip("\"'”’)")[-1:] in (".", "!", "?", ":")
            sentence += first
        if not first:
            sentence, first = sentence + 1, True
    return [w for w in out if w["word"]]


def _source_for(line: int, lines: Sequence[str], facts: Sequence[dict[str, Any]]) -> str:
    """Where the check found what this line says: a book of scripture with its number, never a guess."""

    said = " ".join(re.findall(r"\w+", lines[line].casefold()))
    for f in facts:
        source = str(f.get("source") or "")
        if f.get("status") != "confirmed" or not guard.from_texts(source):
            continue
        told = " ".join(re.findall(r"\w+", str(f.get("line") or "").casefold()))
        if told and (told in said or said in told):
            return source
    return ""


def _written(ws: Sequence[dict[str, Any]], n: int) -> tuple[str, int] | None:
    """A number worth its own picture, as it is written, and how many words it takes."""

    word = ws[n]["word"]
    after = ws[n + 1]["word"] if n + 1 < len(ws) and ws[n + 1]["sentence"] == ws[n]["sentence"] else ""
    before = ws[n - 1]["word"] if n else ""
    many = _COUNTS.get(word) or (word if word.isdigit() and 2 <= int(word) < 1000 else "")
    if many and after in _COUNTED and not (before in _PART or before in _COUNTS or before[-1:].isdigit()):
        return f"{many} {after}", 2
    if not _FIGURE.match(word):
        return None
    if before in ("in", "since", "by", "year", "number", "chapter", "verse", "page", "muslim", "bukhari", "al-bukhari", "quran"):
        return None
    if after == "pounds" and word.replace(",", "").isdigit() and _MONEY.search(" ".join(w["word"] for w in ws if w["sentence"] == ws[n]["sentence"])):
        return "£" + word, 2
    if after == "thousand" and not word.isdigit():
        return None  # "2.5,000"
    if after in _UNITS:
        return word.upper().replace("BN", "bn") + _UNITS[after], 2
    if re.search(r"[£$€%]|[kmn]$", word) or (re.sub(r"\D", "", word).isdigit() and int(re.sub(r"\D", "", word)) >= 100 and not re.fullmatch(r"(?:1\d|20)\d\d", word)):
        return word.upper().replace("BN", "bn"), 1
    return None


def _leaf_of(ws: Sequence[dict[str, Any]], n: int) -> str:
    """The day, month or year said here, as it is printed on a calendar."""

    word = ws[n]["word"].removesuffix("'s")
    before = ws[n - 1]["word"] if n else ""
    if (day := word.removesuffix("s")) in _DAYS:
        return day.upper()
    if word in _MONTHS and (word not in ("march", "may", "august") or before in ("in", "last", "every", "since", "until", "by") and ws[n]["as"][:1].isupper()):
        return word.upper()
    if re.fullmatch(r"(?:1\d|20)\d\d", word) and before in ("in", "since", "from", "until", "by", "year", "back"):
        return word
    return ""


def choose(
    timed: Sequence[Sequence[tuple[str, float]]], seconds: Sequence[float], shots: Sequence[dict[str, Any]], *,
    lines: Sequence[str] = (), facts: Sequence[dict[str, Any]] = (), faith: bool = False,
) -> list[dict[str, Any]]:  # fmt: skip
    """What to show and when. The same words always get the same things, and no AI is asked."""

    ws, total = _word_list(timed, seconds), sum(seconds)
    wanted: list[dict[str, Any]] = []
    words = [w["word"] for w in ws]
    sentences: dict[int, str] = {}
    for w in ws:
        sentences[w["sentence"]] = (sentences.get(w["sentence"], "") + " " + w["word"]).strip()
    # "The Prophet" is Muhammad only where no other prophet is in the story.
    others = {m for s in sentences.values() for m in guard.other_prophets(s)} if faith else set()

    def want(n: int, many: int, weight: float, **what: Any) -> None:
        wanted.append({"word": " ".join(w["as"] for w in ws[n : n + many]), "said": ws[n]["at"], "last": ws[n + many - 1]["at"], "weight": weight} | what)

    n = 0
    books = [bool(_BOOKS.search(" ".join(words[max(0, k - 1) : k + 1]))) for k in range(len(words))]
    while n < len(ws):
        w, step = ws[n], 1
        word, said = w["word"], sentences[w["sentence"]]
        nexts = ws[n + 1]["at"] if n + 1 < len(ws) else total
        if faith and (_MUHAMMAD.match(word) or (word == "prophet" and n and words[n - 1] == "the" and not others)):
            want(n, 1, 10, kind="name", name="muhammad", move="slam")
        elif faith and lines and (books[n] if any(books) else word in _SAID) and (source := _source_for(w["line"], lines, facts)):
            want(n, 1, 9, kind="typed", name=source, move="type")
        elif leaf := _leaf_of(ws, n):
            want(n, 1, 7.5, kind="day", name=leaf, move="flip")
        elif word in _TURNS and w["first"] and nexts - w["at"] >= BIG_WORD:
            want(n, 1, 8, kind="card", name=w["as"].strip(" .,;:!?…\"'“”").upper(), move="card", until=nexts)
        elif number := _written(ws, n):
            want(n, number[1], 7 if re.match(r"\D|\d[\d,.]*(?:%| \w*illion|$|[,x])", number[0]) else 5.2, kind="number", name=number[0], move="count")
            step = number[1]
        elif found := _found(words, n):
            step, (icon, move, marks) = found
            same = all(x["sentence"] == w["sentence"] for x in ws[n : n + step])
            denied = "idea" in marks and any(_NOT.match(x["word"]) and x["sentence"] == w["sentence"] for x in ws[max(0, n - 4) : n])
            # What Allah loves, gives or does gets no sign (faith.DRAW).
            his = guard.about_allah(said) and ("idea" in marks or _SIGNS.search(icon))
            holy = faith and ("worldly" in marks or his or not guard.fitting(icon))
            free = re.match(r"money|receipt|coin|credit|shopping", icon) and any(x["word"] in ("nothing", "free") for x in ws[n + step : n + step + 3])
            in_view = "idea" not in marks and _in_view(ws[n : n + step], icon, shots)
            if same and not denied and not holy and not in_view and not free:
                want(n, step, 4 + ("idea" not in marks) + 0.5 * (step > 1), kind="icon", name=icon, move=move, **({"good": True} if "good" in marks else {}))
        n += step

    out: list[dict[str, Any]] = []
    cuts = [s["at"] for s in shots] + [total]
    for p in sorted(wanted, key=lambda p: (-p["weight"], p["said"])):
        at = max(FIRST, p["said"] - (0.0 if p["kind"] == "card" else LEAD))
        until = p.pop("until", 0.0) or _until(at, p["last"], cuts, total, p["kind"])
        if p["kind"] != "card" and until - at < SHORTEST or len(out) >= max(1, round(total / EVERY)):
            continue
        # What a reel is about may come back later.
        again = [o for o in out if p["name"] == o["name"] and not (p["kind"] != "name" and abs(o["at"] - at) > AGAIN)]
        if again or any(p["kind"] == o["kind"] and p["kind"] in ("name", "typed", "card") for o in out):
            continue
        if any(at < o["until"] + BETWEEN and until > o["at"] - BETWEEN for o in out):
            continue
        out.append({k: v for k, v in p.items() if k not in ("said", "last", "weight")} | {"at": round(at, 3), "until": round(until, 3)})
    return sorted(out, key=lambda p: p["at"])


def _until(at: float, last: float, cuts: Sequence[float], total: float, kind: str) -> float:
    """Long enough to be seen, gone with the clip it stands on when that ends about then."""

    usual = min(max(at + USUAL + (0.5 if kind in ("typed", "name") else 0.0), last + 0.7), at + LONGEST)
    near = [c for c in cuts if at + SHORTEST <= c <= usual + 0.35]
    return min(near[-1] if near else usual, total)


def _in_view(said: Sequence[dict[str, Any]], icon: str, shots: Sequence[dict[str, Any]]) -> bool:
    """Whether the clip on screen then already shows it."""

    at = said[0]["at"]
    shot = next((s for s in reversed(shots) if s["at"] <= at + 0.05), None)
    seen = set(re.findall(r"[a-z]+", str((shot or {}).get("seen") or (shot or {}).get("see") or "").casefold()))
    seen |= {w.rstrip("s") for w in seen}
    return any(len(w) > 2 and w.rstrip("s") in seen for w in [x["word"] for x in said] + icon.split("-"))


# ---- drawing them ----------------------------------------------------------------------------------


@lru_cache(maxsize=64)
def _stored(name: str, size: int = SIZE) -> Image.Image:
    with Image.open(FOLDER / f"{name}.webp") as file:
        art = file.convert("RGBA")
    k = min(size / art.width, size / art.height)
    return art.resize((max(1, round(art.width * k)), max(1, round(art.height * k))), Image.Resampling.LANCZOS)


def _shadowed(art: Image.Image) -> Image.Image:
    """With a soft shadow under it, so it stands in front of the clip."""

    pad = 46
    out = Image.new("RGBA", (art.width + 2 * pad, art.height + 2 * pad), (0, 0, 0, 0))
    shade = Image.new("L", out.size, 0)
    shade.paste(art.getchannel("A").point(lambda a: a * 120 // 255), (pad, pad + 16))
    out.putalpha(shade.filter(ImageFilter.GaussianBlur(17)))
    out.alpha_composite(art, (pad, pad))
    return out


def _turned(art: Image.Image, degrees: float) -> Image.Image:
    return art.rotate(degrees, Image.Resampling.BICUBIC) if abs(degrees) > 0.2 else art


@lru_cache(maxsize=1)
def _clock_face() -> Image.Image:
    s = 2 * SIZE
    face = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(face)
    d.ellipse((4, 4, s - 4, s - 4), fill=(28, 30, 36, 255))
    d.ellipse((58, 58, s - 58, s - 58), fill=(250, 249, 246, 255))
    font = load_font("Inter.ttf", 118)
    for m in range(60):
        a, long = math.radians(m * 6), 40 if m % 5 == 0 else 18
        r = s / 2 - 78
        d.line([(s / 2 + math.sin(a) * q, s / 2 - math.cos(a) * q) for q in (r, r - long)], fill=(28, 30, 36, 255), width=12 if m % 5 == 0 else 5)
    for h in range(1, 13):
        a = math.radians(h * 30)
        d.text((s / 2 + math.sin(a) * (s / 2 - 195), s / 2 - math.cos(a) * (s / 2 - 195)), str(h), font=font, fill=(28, 30, 36, 255), anchor="mm", stroke_width=3, stroke_fill=(28, 30, 36, 255))
    return face


def _clock(t: float) -> Image.Image:
    face = _clock_face().copy()
    d, s = ImageDraw.Draw(face), face.width
    for turn, long, thick, ink in ((1.7 + t * 0.9, 0.25, 30, (28, 30, 36, 255)), (t * 10.8, 0.36, 20, (28, 30, 36, 255))):
        a = math.radians(turn * 30)
        x, y = math.sin(a), -math.cos(a)
        d.line([(s / 2 - x * s * 0.06, s / 2 - y * s * 0.06), (s / 2 + x * s * long, s / 2 + y * s * long)], fill=ink, width=thick)
    d.ellipse((s / 2 - 30, s / 2 - 30, s / 2 + 30, s / 2 + 30), fill=(214, 51, 51, 255))
    return face.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


def _calendar(t: float) -> Image.Image:
    """Seven days, ticked one after the other."""

    s, k = 2 * SIZE, 2 * SIZE / 560
    page = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(page)
    d.rounded_rectangle((10, 60 * k, s - 10, s - 30 * k), 52 * k, fill=(250, 249, 246, 255))
    d.rounded_rectangle((10, 60 * k, s - 10, 200 * k), 52 * k, fill=(226, 54, 54, 255))
    d.rectangle((10, 140 * k, s - 10, 196 * k), fill=(226, 54, 54, 255))
    for x in (150, 410):
        d.rounded_rectangle(((x - 15) * k, 22 * k, (x + 15) * k, 112 * k), 15 * k, fill=(60, 62, 70, 255))
    for n in range(12):
        x, y = (82 + (n % 4) * 132) * k, (258 + (n // 4) * 98) * k
        d.rounded_rectangle((x - 38 * k, y - 36 * k, x + 38 * k, y + 36 * k), 14 * k, fill=(226, 226, 232, 255))
        far = (t - 0.25 - n * 0.11) / 0.1
        if n < 7 and far > 0:
            d.rounded_rectangle((x - 38 * k, y - 36 * k, x + 38 * k, y + 36 * k), 14 * k, fill=(52, 178, 92, 255))
            far = min(1.0, far)
            a, b, c = (x - 20 * k, y + 1 * k), (x - 5 * k, y + 16 * k), (x + 21 * k, y - 14 * k)
            d.line([a, b], fill="white", width=round(10 * k))
            if far > 0.4:
                d.line([b, (b[0] + (c[0] - b[0]) * far, b[1] + (c[1] - b[1]) * far)], fill="white", width=round(10 * k), joint="curve")
    return page.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


@lru_cache(maxsize=32)
def _leaf(text: str) -> Image.Image:
    """One leaf of a calendar with a day, a month or a year on it."""

    s, k = 2 * SIZE, 2 * SIZE / 560
    page = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(page)
    d.rounded_rectangle((10, 60 * k, s - 10, s - 30 * k), 46 * k, fill=(250, 249, 246, 255))
    d.rounded_rectangle((10, 60 * k, s - 10, 190 * k), 46 * k, fill=(226, 54, 54, 255))
    d.rectangle((10, 140 * k, s - 10, 190 * k), fill=(226, 54, 54, 255))
    size = 400
    while load_font("ArchivoBlack.ttf", size).getlength(text) > s - 150 and size > 60:
        size -= 6
    d.text((s / 2, 358 * k), text, font=load_font("ArchivoBlack.ttf", size), fill=(28, 30, 36, 255), anchor="mm")
    return page.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


def _before(text: str, n: int) -> str:
    """What the leaf ``n`` before this one says."""

    for names in (_DAYS, _MONTHS):
        if text.casefold() in names:
            return names[(names.index(text.casefold()) - n) % len(names)].upper()
    return str(int(text) - n)


def _flipped(text: str, t: float) -> Image.Image:
    """Three leaves are turned over, and the one that is meant stays."""

    gone = min(3.0, max(0.0, t - 0.06) / 0.1)
    n = 3 - int(gone)
    if not n:
        out, turn = _leaf(text).copy(), 0.0
    else:
        out, turn = _leaf(_before(text, n - 1)).copy(), gone - int(gone)
    if n:
        # The leaf on top folds up at its upper edge.
        top, edge = _leaf(_before(text, n)), round(SIZE * 190 / 560)
        sheet = top.crop((0, edge, SIZE, SIZE))
        high = max(1, round(sheet.height * (1 - turn)))
        out.alpha_composite(sheet.resize((SIZE, high), Image.Resampling.BILINEAR), (0, edge))
    d = ImageDraw.Draw(out)
    k = SIZE / 560
    for x in (150, 410):
        d.rounded_rectangle(((x - 15) * k, 22 * k, (x + 15) * k, 112 * k), 15 * k, fill=(60, 62, 70, 255))
    return out


@lru_cache(maxsize=1)
def _arrows() -> Image.Image:
    """Two arrows going round."""

    s = 2 * SIZE
    art = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(art)
    r, thick = s * 0.36, 128
    for from_ in (200, 20):
        box = (s / 2 - r, s / 2 - r, s / 2 + r, s / 2 + r)
        d.arc((box[0] - thick / 2, box[1] - thick / 2, box[2] + thick / 2, box[3] + thick / 2), from_, from_ + 118, fill=(38, 190, 105, 255), width=thick)
        a = math.radians(from_)
        x, y = s / 2 + math.cos(a) * r, s / 2 + math.sin(a) * r
        d.ellipse((x - thick / 2, y - thick / 2, x + thick / 2, y + thick / 2), fill=(38, 190, 105, 255))
        a = math.radians(from_ + 116)
        x, y = s / 2 + math.cos(a) * r, s / 2 + math.sin(a) * r
        on, out = (-math.sin(a), math.cos(a)), (math.cos(a), math.sin(a))
        d.polygon([(x + out[0] * 150, y + out[1] * 150), (x - out[0] * 150, y - out[1] * 150), (x + on[0] * 220, y + on[1] * 220)], fill=(38, 190, 105, 255))
    # Lighter at the top, like the stored ones.
    light = Image.linear_gradient("L").resize((s, s)).point(lambda v: 90 - v * 90 // 255)
    shine = Image.new("RGBA", (s, s), (255, 255, 255, 0))
    shine.putalpha(ImageChops.multiply(light, art.getchannel("A")))
    art.alpha_composite(shine)
    return art.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


@lru_cache(maxsize=1)
def _plus() -> Image.Image:
    art = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    d = ImageDraw.Draw(art)
    for box in ((112, 10, 188, 290), (10, 112, 290, 188)):
        d.rounded_rectangle(box, 34, fill=YELLOW)
    return art.resize((150, 150), Image.Resampling.LANCZOS)


def _number(text: str, far: float) -> Image.Image:
    """It counts up to what is said and stops there."""

    m = re.match(r"^([£$€]?)([\d,]+)((?:\.\d+)?)(.*)$", text)
    shown = text
    if m and far < 1:
        shown = f"{m[1]}{round(int(m[2].replace(',', '')) * (1 - (1 - far) ** 3)):,}{m[3]}{m[4]}"
    size = 300
    while load_font("ArchivoBlack.ttf", size).getlength(text) > WIDTH - 150 and size > 80:
        size -= 10
    return _lettering(shown, size, YELLOW)


def _lettering(text: str, size: int, ink: Any, edge: int = 14) -> Image.Image:
    font = load_font("ArchivoBlack.ttf", size)
    box = font.getbbox(text, stroke_width=edge)
    art = Image.new("RGBA", (round(box[2] - box[0]) + 8, round(box[3] - box[1]) + 8), (0, 0, 0, 0))
    ImageDraw.Draw(art).text((4 - box[0], 4 - box[1]), text, font=font, fill=ink, stroke_width=edge, stroke_fill=(0, 0, 0, 255))
    return art


def _typed(text: str, t: float) -> Image.Image:
    """The source, typed letter by letter in a dark box."""

    head, _, number = text.rpartition(" ")
    rows = [head, number] if head and re.match(r"\d", number) else [text]
    size = 118
    while max(load_font("PlayfairDisplay.ttf", size).getlength(r.upper()) for r in rows) > WIDTH - 260 and size > 50:
        size -= 4
    font, high = load_font("PlayfairDisplay.ttf", size), round(size * 1.16)
    w = round(max(font.getlength(r.upper()) for r in rows)) + 130
    art = Image.new("RGBA", (w, high * len(rows) + 84), (0, 0, 0, 0))
    d = ImageDraw.Draw(art)
    d.rounded_rectangle((0, 0, w - 1, art.height - 1), 62, fill=(8, 8, 10, 222))
    left = max(0, int((t - 0.06) * TYPED))
    for n, row in enumerate(rows):
        row = row.upper()
        x = (w - font.getlength(row)) / 2
        d.text((x, 34 + n * high), row[: max(0, left)], font=font, fill=YELLOW, stroke_width=2, stroke_fill=YELLOW)
        if 0 <= left < len(row):
            at = x + font.getlength(row[:left]) + 6
            d.rectangle((at, 48 + n * high, at + 6, 34 + (n + 1) * high - 8), fill=YELLOW)
        left -= len(row)
    return art


def _card(text: str, t: float, left: float) -> Image.Image:
    """One big word on crumpled paper that jumps a little, and is pulled at the viewer as it ends."""

    step = int(t / 0.13)
    with Image.open(FOLDER / f"paper-{step % 3}.webp") as file:
        out = file.convert("RGBA").resize((WIDTH, HEIGHT))
    size = 230
    while load_font("ArchivoBlack.ttf", size).getlength(text) > WIDTH - 130 and size > 60:
        size -= 6
    art = _shadowed(_lettering(text, size, (255, 255, 255, 255)))
    grown = 1.0 + 0.04 * t + (0.9 * (1 - left / 0.1) if left < 0.1 else 0.0) + 0.25 * max(0.0, 1 - t / 0.1)
    art = art.resize((round(art.width * grown), round(art.height * grown)), Image.Resampling.BICUBIC)
    layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
    layer.paste(art, ((WIDTH - art.width) // 2, 900 - art.height // 2))
    out.alpha_composite(layer.filter(ImageFilter.BoxBlur(9)) if left < 0.07 else layer)
    return out


def _settle(far: float) -> float:
    """0 to 1, a little past it and back."""

    far = min(1.0, max(0.0, far))
    return 1 + 2.1 * (far - 1) ** 3 + 1.1 * (far - 1) ** 2


def _art(pop: dict[str, Any], t: float) -> Image.Image:
    name, move = pop["name"], pop["move"]
    if pop["kind"] == "number":
        return _number(name, min(1.0, t / 0.6))
    if pop["kind"] == "typed":
        return _typed(name, t)
    if pop["kind"] == "name":
        return _stored(name, WIDTH - 190)
    if pop["kind"] == "day":
        return _flipped(name, t)
    if name == "clock":
        return _clock(t)
    if name == "calendar":
        return _calendar(t)
    if name == "clockwise-arrows":
        return _turned(_arrows(), -150 * t)
    if move == "drain":
        return _stored("battery" if t < 0.34 or 0.42 < t < 0.5 else "low-battery")
    return _stored(name)


def frame(pop: dict[str, Any], t: float) -> Image.Image:
    """The whole screen with what is up ``t`` seconds after it started, see-through where nothing is."""

    lasts = pop["until"] - pop["at"]
    left = lasts - t
    if pop["kind"] == "card":
        return _card(pop["name"], t, left)
    move, out = pop["move"], Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    art = _art(pop, t)
    far = min(1.0, t / 0.36)
    come = _settle(far)
    x, y, big, turn, smear = 0.0, 0.0, 1.0, 0.0, (0, 0)
    if move in ("grow", "beat", "spin-in", "count", "sprout"):
        big = max(0.05, _settle(t / 0.3))
    elif move == "slam":
        big = 1 + 0.7 * (1 - min(1.0, t / 0.16)) ** 2
    elif move in ("slide", "launch"):
        x = -(1 - come) * 900
        smear = (round(34 * (1 - far) ** 2), 0)
    elif move == "drop":
        y = -(1 - come) * 1000
        smear = (0, round(34 * (1 - far) ** 2))
    elif move != "type":
        y = (1 - come) * 1150
        smear = (0, round(38 * (1 - far) ** 2))
    after = max(0.0, t - 0.36)
    if move == "beat":
        big *= 1 + 0.07 * max(0.0, math.sin(after * 11))
    elif move == "shake":
        turn = 9 * math.sin(after * 24) * math.exp(-after * 3.2)
    elif move in ("swing", "turn"):
        turn = 7 * math.sin(after * 5.5) if move == "swing" else -180 * _settle(min(1.0, after / 0.4)) if after else 0.0
    elif move == "spin" and pop["name"] not in ("clockwise-arrows",):
        turn = -16 * after
    elif move == "spin-in":
        turn = 200 * (1 - min(1.0, t / 0.4)) ** 2
    elif move == "launch":
        y = -26 * after
    elif move in ("slide", "rise", "drop", "drain", "clock", "calendar"):
        y += 7 * math.sin(after * 3.4)
    big *= 1 + 0.03 * t  # never quite still
    art = _turned(_shadowed(art), turn)
    if abs(big - 1) > 0.002:
        art = art.resize((max(2, round(art.width * big)), max(2, round(art.height * big))), Image.Resampling.BICUBIC)
    layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
    foot = (1 - big) * SIZE / 2 if move == "sprout" else 0  # a plant comes up out of the ground
    layer.paste(art, (round((WIDTH - art.width) / 2 + x), round(MIDDLE - art.height / 2 + y + foot)))
    if max(smear) > 1:
        layer = layer.filter(ImageFilter.BoxBlur(smear))
    if pop.get("good") and t > 0.5:
        plus = _plus()
        for n, (px, py) in enumerate(((-330, -210), (335, -130), (-300, 190))):
            k = max(0.0, _settle((t - 0.5 - 0.09 * n) / 0.22)) if t > 0.5 + 0.09 * n else 0
            if k > 0.04:
                p = _shadowed(plus)
                p = p.resize((max(2, round(p.width * k)), max(2, round(p.height * k))), Image.Resampling.BICUBIC)
                layer.alpha_composite(p, (round(WIDTH / 2 + px - p.width / 2), round(MIDDLE + py - p.height / 2 - 10 * (t - 0.5))))
    if (seen := min(1.0, (left + 1 / FPS) / 0.14, (t + 1 / FPS) / 0.07)) < 1:
        layer.putalpha(layer.getchannel("A").point(lambda a: round(a * max(0.0, seen))))
    return layer


def draw(pops: Sequence[dict[str, Any]], total: float, work: Path) -> Path | None:
    """All of them as one list of pictures for ffmpeg, as long as the reel."""

    if not pops:
        return None
    nothing = "pop-none.png"
    Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0)).save(work / nothing)
    lines, now, todo = [], 0, []
    for n, p in enumerate(pops):
        a, b = round(p["at"] * FPS), min(round(p["until"] * FPS), round(total * FPS))
        if a > now:
            lines.append((nothing, a - now))
        for f in range(a, b):
            name = f"pop-{n}-{f - a}.png"
            todo.append((p, (f - a) / FPS, work / name))
            lines.append((name, 1))
        now = b
    if (rest := round(total * FPS) - now) > 0:
        lines.append((nothing, rest))
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda x: frame(x[0], x[1]).save(x[2], compress_level=1), todo))
    text = "".join(f"file '{name}'\nduration {count / FPS:.6f}\n" for name, count in lines) + f"file '{lines[-1][0]}'\n"
    (work / "pops.txt").write_text(text, encoding="utf-8")
    return work / "pops.txt"


def softened(pops: Sequence[dict[str, Any]]) -> str:
    """The clip goes soft behind what is up, in three steps in and out, and is sharp again after."""

    steps: dict[int, list[str]] = {7: [], 15: [], 24: []}
    for p in pops:
        if p["kind"] == "card":
            continue
        a, b = round(p["at"] * FPS) / FPS - 0.01, round(p["until"] * FPS) / FPS - 0.01
        e = 2 / FPS
        for soft, spans in ((7, ((a, a + e), (b - e, b))), (15, ((a + e, a + 2 * e), (b - 2 * e, b - e))), (24, ((a + 2 * e, b - 2 * e),))):
            steps[soft] += [f"gte(t,{x:.3f})*lt(t,{y:.3f})" for x, y in spans]
    return ",".join(f"gblur=sigma={soft}:steps=2:enable='{'+'.join(spans)}'" for soft, spans in steps.items() if spans)
