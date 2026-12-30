"""How the narrator says each line: the script's own voice, coloured by the reel's look and
by what the line itself does.

The voice (who is speaking) stays the page's, and one tone runs through the whole reel, so
it is always the same person telling one story. Only the inflection moves from line to line.
"""

from __future__ import annotations

import re
from typing import Any

from content_lab_factory.providers import voice

ROOM = 200  # characters of direction the voice model is given
DEFAULT = "a creator telling a friend, natural and lively"

# The tone each kind of look asks for (styles.SOUNDS).
LOOK_VOICE = {
    "natural": "",
    "warm": "warm, a smile in the voice",
    "hushed": "low, close and restrained",
    "punchy": "bold, punchy, big contrasts",
    "sparse": "dry and understated",
}
_QUIET = {"hushed", "sparse"}
_TURN = re.compile(r"\b(?:but|except|until|instead|actually|turns out|then suddenly)\b")
_SOFT = re.compile(r"\b(?:alone|lonely|lost|miss(?:es|ed)? (?:you|her|him|them)|cry|crying|sorry"
                   r"|goodbye|grief|afraid)\b")  # fmt: skip


def inflection(text: str, *, first: bool, last: bool) -> str:
    """What this one line needs from the voice, read from the line itself."""

    low = text.strip().lower()
    if low.endswith("?"):
        return "curious, lift at the end"
    if low.endswith("!"):
        return "bursting with it"
    if _SOFT.search(low):
        return "gentle, let it ache a little"
    if turn := _TURN.search(low):
        return f"lean on the turn at '{turn[0]}'"
    if last:
        return "land it, sure and final"
    return "pull them in from the first word" if first else ""


def _clip(text: str, room: int) -> str:
    text = " ".join(text.split()).strip(" .;,")
    return text if len(text) <= room else text[:room].rsplit(" ", 1)[0].strip(" .;,")


TALK_PACE = "in the middle of a real conversation, quick and natural, not reading"


def speak(sounds: str, how: str, text: str) -> str:
    """The direction for somebody in the reel, saying their own line."""

    turn = "" if how else inflection(text, first=False, last=False)
    after = [p for p in (_clip(how, 70), turn, "in a real conversation, not reading" if how else TALK_PACE) if p]
    return "; ".join([_clip(sounds or "an ordinary person", ROOM - sum(len(p) + 2 for p in after)), *after])


def direct(voice_style: str, lines: list[str], style: dict[str, Any] | None, words_a_second: float | None = None, *, quick: bool = False) -> list[str]:  # fmt: skip
    """The direction for each line. The pace always survives: it is never what gets cut."""

    sound = str((style or {}).get("sound") or "natural")
    tone = LOOK_VOICE.get(sound, "")
    pace = voice.QUICK_PACE if quick else voice.CALM_PACE if sound in _QUIET else voice.PACE
    if words_a_second:
        pace = f"about {words_a_second:.1f} words a second, no long pauses"
    said = [i for i, text in enumerate(lines) if text]
    out = []
    for i, text in enumerate(lines):
        turn = inflection(text, first=i == said[0], last=i == said[-1]) if text else ""
        after = [p for p in (tone, turn, pace) if p]
        room = ROOM - sum(len(p) + 2 for p in after)
        out.append("; ".join([_clip(voice_style or DEFAULT, room), *after]))
    return out
