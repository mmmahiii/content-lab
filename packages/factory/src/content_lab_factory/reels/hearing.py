"""When each word is really said, heard in the recording itself.

The words on screen used to share a take by how long each one should take to say. A narrator doesn't keep to that:
in REEL_0108 "the Prophet" was up more than a second before anybody said it. Here a small speech recogniser that runs on
the computer, free and offline (PocketSphinx, its English model comes with it), is given the recording AND the words, and
only has to say where each one starts. Everything that comes in on a word goes by this: captions, pictures, clips, sounds.
"""

from __future__ import annotations

import logging
import re
import threading
import wave
from functools import lru_cache
from pathlib import Path
from typing import Any

from content_lab_factory.providers import voice

log = logging.getLogger(__name__)
RATE = 16000
#: Words at the very end of a take that may be placed by their length after all.
MOST_LOST = 3
#: Words its dictionary lacks or says another way.
SAID = {
    "allah": "AH L AA", "hadith": "HH AH D IY TH", "sahih": "S AH HH IY", "aisha": "AA IY SH AH", "quran": "K ER AA N",
    "qur'an": "K ER AA N", "bukhari": "B UW K AA R IY", "sunnah": "S UH N AH", "surah": "S UH R AH", "dua": "D UW AA",
}  # fmt: skip
_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["zero", "ten", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_AFTER = {"%": "percent", "am": "a m", "pm": "p m", "k": "thousand", "m": "million", "bn": "billion", "p": "p", "kg": "kilos", "km": "kilometers", "cm": "centimeters", "g": "grams", "ml": "milliliters", "°": "degrees", "°c": "degrees", "x": "times"}  # fmt: skip
_MONEY = {"£": "pounds", "$": "dollars", "€": "euros"}
#: Letters to sounds, longest first: rough, but it only has to tell the word from its neighbours.
_SOUNDS = [
    ("tion", "SH AH N"), ("sch", "S K"), ("tch", "CH"), ("igh", "AY"), ("sh", "SH"), ("ch", "CH"), ("th", "TH"), ("ph", "F"),
    ("kh", "K"), ("gh", "G"), ("wh", "W"), ("ck", "K"), ("ng", "NG"), ("qu", "K W"), ("oo", "UW"), ("ee", "IY"), ("ea", "IY"),
    ("ai", "EY"), ("ay", "EY"), ("oa", "OW"), ("ou", "AW"), ("ow", "OW"), ("oi", "OY"), ("oy", "OY"), ("au", "AO"), ("aw", "AO"),
    ("ie", "IY"), ("ar", "AA R"), ("er", "ER"), ("ir", "ER"), ("ur", "ER"), ("or", "AO R"), ("aa", "AA"), ("a", "AE"), ("b", "B"),
    ("c", "K"), ("d", "D"), ("e", "EH"), ("f", "F"), ("g", "G"), ("h", "HH"), ("i", "IH"), ("j", "JH"), ("k", "K"), ("l", "L"),
    ("m", "M"), ("n", "N"), ("o", "OW"), ("p", "P"), ("q", "K"), ("r", "R"), ("s", "S"), ("t", "T"), ("u", "AH"), ("v", "V"),
    ("w", "W"), ("x", "K S"), ("y", "IY"), ("z", "Z"),
]  # fmt: skip
_LETTERS = dict(zip("abcdefghijklmnopqrstuvwxyz", ["EY", "B IY", "S IY", "D IY", "IY", "EH F", "JH IY", "EY CH", "AY", "JH EY", "K EY", "EH L", "EH M", "EH N", "OW", "P IY", "K Y UW", "AA R", "EH S", "T IY", "Y UW", "V IY", "D AH B AH L Y UW", "EH K S", "W AY", "Z IY"], strict=True))  # fmt: skip
_lock = threading.Lock()


def number(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + (f" {_ONES[n % 10]}" if n % 10 else "")
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred")):
        if n >= size:
            rest = n % size
            return f"{number(n // size)} {name}" + (f"{' and' if rest < 100 else ''} {number(rest)}" if rest else "")
    raise AssertionError


def _figures(whole: str, part: str) -> str:
    n = int(whole.replace(",", ""))
    if n >= 10**12:
        return " ".join(_ONES[int(d)] for d in whole if d.isdigit())
    if not part and "," not in whole and len(whole) == 4 and 1100 <= n < 2100 and not 2000 <= n < 2010:
        # A year, most of the time.
        tail = "hundred" if n % 100 == 0 else f"oh {_ONES[n % 100]}" if n % 100 < 10 else number(n % 100)
        return f"{number(n // 100)} {tail}"
    return number(n) + (" point " + " ".join(_ONES[int(d)] for d in part) if part else "")


def spoken(word: str) -> list[str]:
    """The words a voice says for one written word: "£20" is two, "it's" is one, a dash is none."""

    w = word.lower().replace("’", "'").replace("‘", "'").replace("&", " and ")
    if not re.search(r"\d", w) and re.fullmatch(r"\W*[A-Z]{2,4}s?\W*", word) and re.search(r"[A-Z]", word):
        return [re.sub(r"[^a-z]", "", w)]
    w = re.sub(r"(\d):(\d\d)\b", r"\1 \2", w)

    def said(m: re.Match[str]) -> str:
        after = m["after"] or ""
        money = _MONEY.get(m["money"] or "", "")
        if after in ("st", "nd", "rd", "th", "s"):
            after = ""
        size, part = _AFTER.get(after, after), m["part"] or ""
        if money and len(part) == 2 and not size:
            return f" {_figures(m['whole'], '')} {money} {number(int(part)) if int(part) else ''} "
        return f" {_figures(m['whole'], part)} {size} {money} "

    w = re.sub(r"(?P<money>[£$€])?(?P<whole>\d[\d,]*)(?:\.(?P<part>\d+))?(?P<after>%|°c?|[a-z]+)?", said, w)
    return [q for q in (re.sub(r"^'+|'+$", "", p) for p in re.findall(r"[a-z']+", w)) if q]


@lru_cache(maxsize=1)
def _decoder() -> Any:
    from pocketsphinx import Decoder

    # No language model: it is told the words. "FATAL" keeps its chatter out of the log.
    return Decoder(lm=None, loglevel="FATAL")


def _teach(decoder: Any, word: str) -> str:
    """What to call it so that the dictionary has it: as listed here, as the word without its 's, or by its letters."""

    name = f"our-{word}"
    if word in SAID:
        phones = SAID[word]
    elif decoder.lookup_word(word) is not None:
        return word
    elif word.endswith("'s") and (base := SAID.get(word[:-2]) or decoder.lookup_word(word[:-2])):
        phones = f"{base} Z"
    elif len(word) <= 4 and not re.search(r"[aeiouy]", word):
        phones = " ".join(_LETTERS[c] for c in word if c in _LETTERS)
    else:
        found, rest = [], re.sub(r"(.)\1", r"\1", word.replace("'", "")) if len(word) > 3 else word.replace("'", "")
        rest = re.sub(r"(?<=[^aeiouy])e$", "", rest) or rest
        while rest:
            letters, sound = next((k, v) for k, v in _SOUNDS if rest.startswith(k))
            found.append(sound)
            rest = rest[len(letters) :]
        phones = " ".join(found)
    if decoder.lookup_word(name) is None:
        decoder.add_word(name, phones, True)
    return name


def _recording(path: str) -> Any:
    """The take as the recogniser wants it: one channel, 16 kHz."""

    import numpy as np

    with wave.open(path) as w:
        rate, channels, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        frames = w.readframes(w.getnframes())
    if width != 2:
        raise ValueError("not a 16-bit recording")
    pcm = np.frombuffer(frames, dtype="<i2").astype(float).reshape(-1, channels).mean(axis=1)
    if rate != RATE and len(pcm):
        count = round(len(pcm) * RATE / rate)
        waves = np.fft.rfft(pcm)[: count // 2 + 1]
        pcm = np.fft.irfft(waves, count) * count / len(pcm)
    return np.clip(pcm, -32768, 32767).astype("<i2")


@lru_cache(maxsize=256)
def _heard(path: str, _changed: int, text: str, begin: float, seconds: float) -> tuple[float, ...] | None:
    import numpy as np

    words = [spoken(w) for w in text.split()]
    flat = [q for w in words for q in w]
    pcm = _recording(path)[round(begin * RATE) : round((begin + seconds) * RATE)]
    if not flat or len(pcm) < RATE // 5:
        return None
    # A little quiet on both sides, so that the first sound isn't cut in half. Never pure zeros.
    quiet = (np.arange(RATE // 5) % 2).astype("<i2")
    with _lock:
        decoder = _decoder()
        known = {q: _teach(decoder, q) for q in set(flat)}
        flat = [known[q] for q in flat]
        decoder.set_align_text(" ".join(flat))
        decoder.start_utt()
        decoder.process_raw(np.concatenate([quiet, pcm, quiet]).tobytes(), full_utt=True)
        decoder.end_utt()
        found = [(re.sub(r"\(\d+\)$", "", s.word), s.start_frame / 100 - 0.2) for s in decoder.seg() or []]
    told = [(w, at) for w, at in found if not w.startswith(("<", "["))]
    lost = len(flat) - len(told)
    if [w for w, _ in told] != flat[: len(told)] or not told or lost > min(MOST_LOST, len(flat) // 4):
        return None
    starts = [at for _, at in told]
    if lost:
        # A voice that trails off: the last small words share what is left by their letters.
        tail, left = flat[len(told) - 1 :], len(pcm) / RATE - starts[-1]
        for w in tail[:-1]:
            starts.append(starts[-1] + left * len(w) / sum(map(len, tail)))
    silent = [(a - begin, b - begin) for a, b in voice.pauses(path)]
    for n, at in enumerate(starts):
        after = starts[n + 1] if n + 1 < len(starts) else len(pcm) / RATE
        # Nobody starts a word in a silence: it starts where the voice comes back.
        starts[n] = next((b - 0.02 for a, b in silent if a + 0.03 < at < b < after - 0.03), at)
    out: list[float] = []
    k = 0
    for w in words:
        # Something that isn't said, like a dash, comes with the next word.
        out.append(max(0.0, starts[min(k, len(starts) - 1)]))
        k += len(w)
    return tuple(out)


def when_said(text: str, wav: Any, begin: float = 0.0, seconds: float | None = None) -> list[float] | None:
    """The second each written word of ``text`` starts, counted from ``begin``; None if it can't be made out."""

    try:
        path = Path(str(wav))
        found = _heard(str(path), path.stat().st_mtime_ns, text, round(begin, 3), round(seconds or 3600.0, 3))
    except Exception as exc:  # the words still show, by their length, as they used to
        log.warning("the words of a take could not be placed by ear: %s", exc, exc_info=True)
        return None
    return list(found) if found else None

