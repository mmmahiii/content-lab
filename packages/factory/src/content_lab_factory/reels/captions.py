"""Spoken captions: the narrator's words on screen as they are said.

Short-form is mostly watched with the sound off, and the reels felt "like a book" partly
because the screen showed one sentence while the narrator said another. Every narrated
scene now carries a captions layer with the spoken words, a few at a time, the word being
said lit up (Captions.tsx draws it). Timing comes from the voice take itself: its length is
known after the dead air is trimmed, and each word gets a share of it by how long it takes
to say (syllables, plus a beat after punctuation). The pauses heard in the take pin the
sentences down: a narrator can hold a full stop for a tenth of a second or for a whole one,
and guessing it put the words up to two thirds of a second ahead of the voice.

That is only what is left when the recording can't be listened to. With ``wav`` each word starts
where it is heard (hearing.py): sharing a take by length was more than a second out in REEL_0108.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from content_lab_factory.reels import hearing

# Where the narration starts inside its scene (line.py _voice_track starts it 0.15 s in).
VOICE_START = 0.15
MAX_WORDS = 3
MAX_CHARS = 16
# Caption band: the lower middle, clear of Instagram's buttons and caption text.
BAND_H = 260
ONE_ROW_H = 110
SPOTS = (1220, 1000, 1440, 780)
# A scene that is staged and filmed (toon/director.ts): the camera keeps faces, hands and
# things above this line, so the captions never move and never cover anybody.
STAGED_Y = 1252
# Pictures for a narrator (Explain.tsx roomFor) fill the frame down to here.
EXPLAINED_Y = 1370
# Layers that carry words or blocks a caption must not land on.
_WORDY = {"text", "wordwall", "chat", "note", "list", "card", "chart", "counter"}


def _length(word: str) -> float:
    """How long a word takes to say, in ordinary syllables."""

    said = word.lower()
    digits = len(re.findall(r"\d", said))
    w = re.sub(r"[^a-z]", "", said)
    if digits:
        # "47" is four syllables, "2am" three, "2.92" five.
        return digits * 1.4 + (2 if w in ("am", "pm") else 1 if w else 0)
    if not w:
        return 1
    groups = len(re.findall(r"[aeiouy]+", w))
    # Silent endings: "made", "makes", "looked" (but not "wanted", "boxes" or "little").
    silent = re.search(r"([^aeiouyl]|[aeiouy]l)e$|[^aeiouydt]ed$|[^aeiouysxzhcg]es$", w)
    return max(1, groups - (1 if silent else 0))


def _pause(word: str) -> float:
    """How long a voice usually rests after this word, in syllables."""

    if re.search(r"[.!?…]$", word):
        return 1.2
    return 0.6 if re.search(r"[,;:—–-]$", word) else 0.0


def _heard(ends: list[tuple[int, float]], pauses: list[tuple[float, float]]) -> dict[int, int]:
    """Which pause belongs to which punctuated word: long ones, near where the word is
    expected to end, in order. A word whose pause can't be heard is left out.

    ``ends`` are (word, expected end) and ``pauses`` (where it falls, length), both in
    seconds of talking.
    """

    best: list[tuple[float, dict[int, int]]] = [(0.0, {})] * (len(pauses) + 1)
    for word, expected in ends:
        row = [best[0]]
        for i, (at, length) in enumerate(pauses):
            score = best[i][0] + length - 0.7 * abs(at - expected) + 0.1
            taken = (score, {**best[i][1], word: i})
            row.append(max(taken, best[i + 1], row[i], key=lambda option: option[0]))
        best = row
    return best[-1][1]


def word_times(
    text: str, start: float, seconds: float, pauses: Sequence[tuple[float, float]] = (), wav: Any = None
) -> list[tuple[str, float]]:
    """Each spoken word with the moment it starts, spread over the take by how long it takes.

    ``pauses`` are the silences heard in the take, in seconds from its start. With them the
    words share only the talking, and the sentences start where the voice picks up again.
    """

    words = text.split()
    if not words or seconds <= 0:
        return []
    if wav is not None and (heard := hearing.when_said(text, wav, max(0.0, start - VOICE_START), seconds)):
        return [(word, round(start + at, 3)) for word, at in zip(words, heard, strict=True)]
    rests = [_pause(w) for w in words]
    # A voice stretches the last word before it rests.
    syllables = [_length(w) * (1.3 if rest else 1) for w, rest in zip(words, rests, strict=True)]
    talking = seconds - sum(end - begin for begin, end in pauses)
    if not pauses or talking < 0.3:
        per = seconds / (sum(syllables) + sum(rests))
        out, t = [], start
        for word, syl, rest in zip(words, syllables, rests, strict=True):
            out.append((word, round(t, 3)))
            t += (syl + rest) * per
        return out

    # Where each pause falls, counted in seconds of talking.
    gaps, silent = [], 0.0
    for begin, end in pauses:
        gaps.append((begin - silent, end - begin))
        silent += end - begin
    per = talking / sum(syllables)
    ends = [(i, sum(syllables[: i + 1]) * per) for i, rest in enumerate(rests[:-1]) if rest]
    # Silence before the first word or after the last isn't a full stop.
    inner = {i: gap for i, gap in enumerate(gaps) if 0.05 < gap[0] < talking - 0.05}
    keys = list(inner)
    paused = {word: keys[i] for word, i in _heard(ends, list(inner.values())).items()}

    times: list[float] = []
    first, begin = 0, 0.0
    for last in [*sorted(paused), len(words) - 1]:
        stop = gaps[paused[last]][0] if last in paused else talking
        per = max(0.0, stop - begin) / sum(syllables[first : last + 1])
        for syl in syllables[first : last + 1]:
            times.append(begin)
            begin += syl * per
        first, begin = last + 1, stop
    # Back to seconds of the take: a word starts after every pause before it.
    return [
        (word, round(start + t + sum(length for at, length in gaps if at <= t + 1e-6), 3))
        for word, t in zip(words, times, strict=True)
    ]


def chunks(
    text: str, start: float, seconds: float, pauses: Sequence[tuple[float, float]] = (), wav: Any = None
) -> list[dict[str, Any]]:
    """The take's words in caption chunks of 1-3 words, each up until the next one starts."""

    timed = word_times(text, start, seconds, pauses, wav)
    groups: list[list[tuple[str, float]]] = []
    cur: list[tuple[str, float]] = []
    for w, at in timed:
        chars = len(" ".join(x for x, _ in cur + [(w, at)]))
        if cur and (len(cur) >= MAX_WORDS or chars > MAX_CHARS):
            groups.append(cur)
            cur = []
        cur.append((w, at))
        if re.search(r"[.!?,;:]$", w):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    out = []
    end_of_take = start + seconds
    for i, g in enumerate(groups):
        end = groups[i + 1][0][1] if i + 1 < len(groups) else end_of_take + 0.35
        out.append(
            {
                "at": g[0][1],
                "end": round(end, 3),
                "words": [{"text": _clean(w), "at": at} for w, at in g],
            }
        )
    return out


def spoken_words(
    text: str,
    seconds: float,
    pauses: Sequence[tuple[float, float]] = (),
    turns: Sequence[dict[str, Any]] = (),
    wav: Any = None,
) -> list[tuple[str, float]]:
    """Every word of a scene's take and when it is said, counted from the start of the scene."""

    out: list[tuple[str, float]] = []
    for turn in turns or [{"text": text, "start": 0.0, "seconds": seconds}]:
        start, length = float(turn["start"]), float(turn["seconds"])
        own = [
            (max(a, start) - start, min(b, start + length) - start)
            for a, b in pauses
            if a < start + length and b > start
        ]
        out += word_times(turn["text"], VOICE_START + start, length, own, wav)
    return out


def _clean(word: str) -> str:
    # Captions keep apostrophes, numbers and ?/! but drop trailing commas and full stops.
    return re.sub(r"[.,;:]+$", "", word)


def _box(layer: dict[str, Any]) -> tuple[float, float] | None:
    if layer.get("kind") not in _WORDY or "y" not in layer:
        return None
    h = layer.get("max_h") or layer.get("h") or 300
    return float(layer["y"]), float(layer["y"]) + float(h)


def _bodies(layers: list[dict[str, Any]], camera: str) -> list[tuple[float, float, float]]:
    """(top, bottom, how bad it is to cover) for the faces and bodies of the drawn cast."""

    out: list[tuple[float, float, float]] = []
    for la in layers:
        kind = la.get("kind")
        if kind not in ("character", "animal") or "y" not in la:
            continue
        if camera in ("close-up", "reaction-zoom"):
            # The camera brings the face to the middle of the frame (DesignedReel closeUp).
            return [(740.0, 1340.0, 12.0), (1340.0, 1920.0, 1.0)]
        y = float(la["y"])
        if kind == "animal":
            out.append((y, y + float(la.get("w") or 400) * 0.8, 8.0))
            continue
        k = float(la.get("h") or 820) / 820
        out += [
            (y + 100 * k, y + 310 * k, 12.0),
            (y + 310 * k, y + 520 * k, 5.0),
            (y + 520 * k, y + 800 * k, 1.0),
        ]
    return out


def spot(
    layers: list[dict[str, Any]],
    *,
    camera: str = "",
    near: float | None = None,
    band: float = BAND_H,
) -> tuple[float, float]:
    """Where the captions go, and how much they cover there (0 = nothing).

    Never on other words. Then off the characters' faces and bodies: above their heads, or
    over their legs, and as close as possible to where the last scene's captions were.
    """

    boxes = [b for b in (_box(la) for la in layers) if b]
    clear = lambda y: all(y + band <= top or y >= bottom for top, bottom in boxes)
    figures = _bodies(layers, camera)
    if not figures:
        y = next((y for y in SPOTS if clear(y)), SPOTS[0])
        return float(y), 0.0
    best = (float(SPOTS[0]), float("inf"), float("inf"))
    for y in range(640, 1441, 10):
        if not clear(y):
            continue
        covers = sum(
            max(0.0, min(y + band, bottom) - max(y, top)) / band * cost
            for top, bottom, cost in figures
        )
        total = covers + abs(y - (near or SPOTS[0])) / 900
        if total < best[2]:
            best = (float(y), covers, total)
    return best[0], best[1]


def _bright(colour: str) -> bool:
    """A highlight that reads on white-on-black captions: light and not white."""

    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", colour or "")
    if not m:
        return False
    r, g, b = (int(m.group(1)[i : i + 2], 16) / 255 for i in (0, 2, 4))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return 0.66 < lum < 0.92 and max(r, g, b) - min(r, g, b) > 0.25


def layer_for(
    text: str,
    seconds: float,
    layers: list[dict[str, Any]],
    palette: list[str],
    *,
    camera: str = "",
    near: float | None = None,
    staged: bool = False,
    pauses: Sequence[tuple[float, float]] = (),
    turns: Sequence[dict[str, Any]] = (),
    wav: Any = None,
) -> dict[str, Any] | None:
    """``turns``: who says which part of it and when ({text, start, seconds, ink, lit})."""

    found = []
    for turn in turns or [{"text": text, "start": 0.0, "seconds": seconds}]:
        start, length = float(turn["start"]), float(turn["seconds"])
        own = [
            (max(a, start) - start, min(b, start + length) - start)
            for a, b in pauses
            if a < start + length and b > start
        ]
        part = chunks(turn["text"], VOICE_START + start, length, own, wav)
        if found and part:
            found[-1]["end"] = min(found[-1]["end"], part[0]["at"])
        for chunk in part:
            if turn.get("ink"):
                chunk |= {"color": turn["ink"], "accent": turn["lit"]}
        found += part
    if not found:
        return None
    # Two rows of big type, or one row of smaller type where only that misses the cast.
    size = 100 if staged else 108
    low = EXPLAINED_Y if any(la.get("kind") == "explain" for la in layers) else STAGED_Y
    y, covers = (low, 0.0) if staged else spot(layers, camera=camera, near=near)
    if covers > 0.5:
        small_y, small = spot(layers, camera=camera, near=near, band=ONE_ROW_H)
        if small < covers:
            size, y = 84, small_y
    accent = next((c for c in palette[3:] + palette[1:3] if _bright(c)), "#ffd84a")
    if low == EXPLAINED_Y:
        accent = "#ffd84a"  # the background changes with every picture, this stands out on all of them
    return {
        "kind": "captions",
        "x": 60,
        "y": y,
        "w": 960,
        "size": size,
        "font": "archivo-black",
        "color": "#ffffff",
        "accent": accent,
        "stroke": "#000000",
        "case": "lower",
        "chunks": found,
    }
