"""Spoken captions: the narrator's words on screen as they are said.

Short-form is mostly watched with the sound off, and the reels felt "like a book" partly
because the screen showed one sentence while the narrator said another. Every narrated
scene now carries a captions layer with the spoken words, a few at a time, the word being
said lit up (Captions.tsx draws it). Timing comes from the voice take itself: its length is
known after the dead air is trimmed, and each word gets a share of it by how long it takes
to say (syllables, plus a beat after punctuation).
"""

from __future__ import annotations

import re
from typing import Any

# Where the narration starts inside its scene (line.py _voice_track starts it 0.15 s in).
VOICE_START = 0.15
MAX_WORDS = 3
MAX_CHARS = 16
# Caption band: the lower middle, clear of Instagram's buttons and caption text.
BAND_H = 260
SPOTS = (1220, 1000, 1440, 780)
# Layers that carry words or blocks a caption must not land on.
_WORDY = {"text", "wordwall", "chat", "note", "list", "card", "chart", "counter"}


def _syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        # Numbers and symbols: about one beat per two characters ("2.92" ~ "two point nine two").
        return max(1, len(re.sub(r"\W", "", word)) // 2 + 1)
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups) - (1 if w.endswith("e") and len(groups) > 1 and not w.endswith("le") else 0)
    return max(1, n)


def word_times(text: str, start: float, seconds: float) -> list[tuple[str, float]]:
    """Each spoken word with the moment it starts, spread over the take by how long it takes."""

    words = text.split()
    if not words or seconds <= 0:
        return []
    weights = []
    for w in words:
        pause = 1.2 if re.search(r"[.!?]$", w) else 0.6 if re.search(r"[,;:—–-]$", w) else 0.0
        weights.append((_syllables(w), pause))
    total = sum(s + p for s, p in weights)
    per = seconds / total
    out = []
    t = start
    for w, (syl, pause) in zip(words, weights, strict=True):
        out.append((w, round(t, 3)))
        t += (syl + pause) * per
    return out


def chunks(text: str, start: float, seconds: float) -> list[dict[str, Any]]:
    """The take's words in caption chunks of 1-3 words, each up until the next one starts."""

    timed = word_times(text, start, seconds)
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


def _clean(word: str) -> str:
    # Captions keep apostrophes, numbers and ?/! but drop trailing commas and full stops.
    return re.sub(r"[.,;:]+$", "", word)


def _box(layer: dict[str, Any]) -> tuple[float, float] | None:
    if layer.get("kind") not in _WORDY or "y" not in layer:
        return None
    h = layer.get("max_h") or layer.get("h") or 300
    return float(layer["y"]), float(layer["y"]) + float(h)


def spot(layers: list[dict[str, Any]]) -> float:
    """Where the captions go: the first caption band no words or blocks sit in."""

    boxes = [b for b in (_box(la) for la in layers) if b]
    for y in SPOTS:
        if all(y + BAND_H <= top or y >= bottom for top, bottom in boxes):
            return float(y)
    return float(SPOTS[0])


def _bright(colour: str) -> bool:
    """A highlight that reads on white-on-black captions: light and not white."""

    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", colour or "")
    if not m:
        return False
    r, g, b = (int(m.group(1)[i : i + 2], 16) / 255 for i in (0, 2, 4))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return 0.4 < lum < 0.92 and max(r, g, b) - min(r, g, b) > 0.25


def layer_for(
    text: str, seconds: float, layers: list[dict[str, Any]], palette: list[str]
) -> dict[str, Any] | None:
    found = chunks(text, VOICE_START, seconds)
    if not found:
        return None
    accent = next((c for c in palette[3:] + palette[1:3] if _bright(c)), "#ffd84a")
    return {
        "kind": "captions",
        "x": 60,
        "y": spot(layers),
        "w": 960,
        "size": 108,
        "font": "archivo-black",
        "color": "#ffffff",
        "accent": accent,
        "stroke": "#000000",
        "case": "lower",
        "chunks": found,
    }
