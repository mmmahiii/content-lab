"""What the saved Quran itself answers, without an AI or a website: how many verses a surah has, the letter each
ends in, and the real Arabic of a verse.

Mahi, 2 January 2027: "should we just save, or in the system, have the system just save a copy of the Quran? That it
can use, so you don't have to like verify all of this stuff here all the time". REEL_0115 lost "13 of its 14 verses end
in nun or mim", which is right, because no page said so; and REEL_0116 showed the AI's own Arabic where a verse was told.

The text is Tanzil's, in everyday spelling. faith.py fetches it and keeps it beside the English.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

NAMES = """Al-Fatihah|Al-Baqarah|Ali 'Imran|An-Nisa|Al-Ma'idah|Al-An'am|Al-A'raf|Al-Anfal|At-Tawbah|Yunus|Hud|Yusuf|Ar-Ra'd|\
Ibrahim|Al-Hijr|An-Nahl|Al-Isra|Al-Kahf|Maryam|Ta-Ha|Al-Anbiya|Al-Hajj|Al-Mu'minun|An-Nur|Al-Furqan|Ash-Shu'ara|An-Naml|\
Al-Qasas|Al-Ankabut|Ar-Rum|Luqman|As-Sajdah|Al-Ahzab|Saba|Fatir|Ya-Sin|As-Saffat|Sad|Az-Zumar|Ghafir|Fussilat|Ash-Shura|\
Az-Zukhruf|Ad-Dukhan|Al-Jathiyah|Al-Ahqaf|Muhammad|Al-Fath|Al-Hujurat|Qaf|Adh-Dhariyat|At-Tur|An-Najm|Al-Qamar|Ar-Rahman|\
Al-Waqi'ah|Al-Hadid|Al-Mujadila|Al-Hashr|Al-Mumtahanah|As-Saff|Al-Jumu'ah|Al-Munafiqun|At-Taghabun|At-Talaq|At-Tahrim|\
Al-Mulk|Al-Qalam|Al-Haqqah|Al-Ma'arij|Nuh|Al-Jinn|Al-Muzzammil|Al-Muddaththir|Al-Qiyamah|Al-Insan|Al-Mursalat|An-Naba|\
An-Nazi'at|Abasa|At-Takwir|Al-Infitar|Al-Mutaffifin|Al-Inshiqaq|Al-Buruj|At-Tariq|Al-A'la|Al-Ghashiyah|Al-Fajr|Al-Balad|\
Ash-Shams|Al-Layl|Ad-Duha|Ash-Sharh|At-Tin|Al-Alaq|Al-Qadr|Al-Bayyinah|Az-Zalzalah|Al-Adiyat|Al-Qari'ah|At-Takathur|\
Al-Asr|Al-Humazah|Al-Fil|Quraysh|Al-Ma'un|Al-Kawthar|Al-Kafirun|An-Nasr|Al-Masad|Al-Ikhlas|Al-Falaq|An-Nas""".split("|")
_ALSO = {"imran": 3, "inshirah": 94, "lahab": 111, "dahr": 76, "bani israil": 17, "mumin": 40}

#: letter: (its name, whether it is a sun letter)
LETTERS = {
    "ا": ("alif", False), "ب": ("ba", False), "ت": ("ta", True), "ث": ("tha", True), "ج": ("jim", False),
    "ح": ("ha (ح)", False), "خ": ("kha", False), "د": ("dal", True), "ذ": ("dhal", True), "ر": ("ra", True),
    "ز": ("zay", True), "س": ("sin", True), "ش": ("shin", True), "ص": ("sad", True), "ض": ("dad", True),
    "ط": ("ta (ط)", True), "ظ": ("za", True), "ع": ("ayn", False), "غ": ("ghayn", False), "ف": ("fa", False),
    "ق": ("qaf", False), "ك": ("kaf", False), "ل": ("lam", True), "م": ("mim", False), "ن": ("nun", True),
    "ه": ("ha (ه)", False), "و": ("waw", False), "ي": ("ya", False),
}  # fmt: skip
#: Written differently at the end of a word; neither sun nor moon by themselves.
_SHAPES = {"ى": "alif maqsura", "ة": "ta marbuta", "ء": "hamza", "أ": "hamza", "إ": "hamza", "آ": "alif", "ؤ": "hamza", "ئ": "hamza"}

_BISMILLAH = "بسم الله الرحمن الرحيم"
#: The longest verse that is shown whole: a part of one is never shown.
LONGEST_SHOWN = 170
#: A surah up to this long is handed to the writer whole.
WHOLE = 30
MOST_LISTED = 30


def _flat(text: str) -> str:
    """Arabic letters alone, without vowel signs and pause marks."""

    text = re.sub(r"[أإآ]", "ا", "".join(c for c in text if "\u0621" <= c <= "\u064a" and c != "\u0640" or c == " "))
    return " ".join(text.split())


def _key(name: str) -> str:
    """One spelling for all the ways a surah's name is typed: As-Saff, Saf, Yaseen, Ya-Sin."""

    name = re.sub(r"[’‘`']", "", name.casefold())
    name = re.sub(r"^(?:al|an|ash|as|ath|at|adh|ad|ar|az)[\s-]+(?=\w)", "", name)
    name = re.sub(r"[^a-z]", "", name)
    for a, b in (("ee", "i"), ("oo", "u"), ("ou", "u"), ("dh", "d"), ("th", "t"), ("y", "i"), ("w", "u"), ("e", "i"), ("o", "u")):
        name = name.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", name).rstrip("h")


_BY_KEY = {_key(n): i for i, n in enumerate(NAMES, 1)} | {_key(n): i for n, i in _ALSO.items()}
_NAMED = re.compile(r"\b(?:sur(?:ahs?|at|as?)|chapter)\s+((?:[\w’‘`']+[\s-]*){1,3})", re.IGNORECASE)
_WITH_ARTICLE = re.compile(r"\b(?:al|an|ash|as|ath|at|adh|ad|ar|az)-[a-z’‘`']+", re.IGNORECASE)


def named(text: str) -> list[int]:
    """The surahs a text names, by number."""

    out = []
    for m in _NAMED.finditer(text):
        words = re.findall(r"[\w’‘`']+", m[1])
        if words[0].isdigit():
            out.append(int(words[0]))
            continue
        for n in range(len(words), 0, -1):
            if found := _BY_KEY.get(_key(" ".join(words[:n]))):
                out.append(found)
                break
    out += [found for m in _WITH_ARTICLE.finditer(text) if (found := _BY_KEY.get(_key(m[0])))]
    return [n for n in dict.fromkeys(out) if 1 <= n <= len(NAMES)]


def _listed(numbers: list[int]) -> str:
    return ", ".join(map(str, numbers[:-1])) + (" and " if len(numbers) > 1 else "") + str(numbers[-1])


@dataclass(frozen=True)
class Arabic:
    """Every verse in Arabic, by surah and verse."""

    verses: dict[tuple[int, int], str]

    @classmethod
    def of(cls, rows: list[dict[str, object]]) -> Arabic:
        out = {}
        for r in rows:
            chapter, verse, text = int(str(r["chapter"])), int(str(r["verse"])), str(r["text"]).strip()
            # This copy writes the opening line in front of every surah's first verse. It is a verse only in the first.
            if verse == 1 and chapter != 1 and _flat(text).startswith(_BISMILLAH + " "):
                text = " ".join(text.split()[4:])
            out[chapter, verse] = text
        return cls(out)

    def count(self, chapter: int) -> int:
        return sum(1 for c, _ in self.verses if c == chapter)

    def ending(self, chapter: int, verse: int) -> str:
        """The name of the letter a verse is written with at its end."""

        letter = _flat_end(self.verses[chapter, verse])
        return LETTERS[letter][0] if letter in LETTERS else _SHAPES.get(letter, letter)

    def about(self, chapter: int) -> str:
        """What can be counted in a surah, in sentences a claim can be held against."""

        total = self.count(chapter)
        ends: dict[str, list[int]] = defaultdict(list)
        sun: dict[str, str] = {}
        for c, v in sorted(self.verses):
            if c == chapter:
                name = self.ending(c, v)
                ends[name].append(v)
                known = LETTERS.get(_flat_end(self.verses[c, v]))
                sun[name] = "" if known is None else ", a sun letter" if known[1] else ", a moon letter"
        out = [f"Surah {NAMES[chapter - 1]}, surah number {chapter} of the Quran, has {total} verses."]
        most = sorted(ends, key=lambda n: -len(ends[n]))
        for name in most:
            where = ends[name]
            if len(where) == 1:
                out.append(f"Verse {where[0]} ends in the letter {name}{sun[name]}. It is the only verse that does.")
            else:
                listed = f": verses {_listed(where)}" if len(where) <= MOST_LISTED else ""
                out.append(f"{len(where)} of its {total} verses end in the letter {name}{sun[name]}{listed}.")
        for n in (1, 2, 3):
            rest = sorted(v for name in most[n:] for v in ends[name])
            if rest and len(rest) <= 3 and total - len(rest) > 1:
                out.append(
                    f"{total - len(rest)} of its {total} verses end in {' or '.join(most[:n])}: all except"
                    f" verse{'s' if len(rest) > 1 else ''} {_listed(rest)}."
                )
                break
            if not rest:
                out.append(f"All {total} of its verses end in {' or '.join(most[:n])}.")
                break
        out.append("Other spellings: nun is noon, mim is meem, sad is saad, sin is seen.")
        return " ".join(out)

    def shown(self, chapter: int, verse: int) -> str:
        """A verse as it is put on screen: whole, without the reciter's pause marks, or '' if it is too long or isn't one."""

        text = self.verses.get((chapter, verse), "")
        text = " ".join(re.sub(r"[\u06d6-\u06dc\u06de\u06e9]", "", text).split())
        return text if len(text) <= LONGEST_SHOWN else ""

    def whole_verse(self, text: str) -> str:
        """The saved verse these Arabic words are, whatever vowel signs they came with; '' if they aren't one."""

        wanted = _flat(text)
        return next((self.shown(*at) for at, t in self.verses.items() if _flat(t) == wanted), "") if wanted else ""


def _flat_end(text: str) -> str:
    return next((c for c in reversed(text) if "\u0621" <= c <= "\u064a" and c != "\u0640"), "")
