"""What a page about Islam needs that no other page does.

Mahi, 30 December 2026: "I'm going to start with islam page" (a mix of reminders, stories and what the
Quran and hadith say). A misremembered film fact is embarrassing; a made-up verse or hadith does harm. So:

- the text of the Quran and of Sahih al-Bukhari and Sahih Muslim is kept on this computer. It is fetched
  once, from one fixed version whose fingerprint is checked, and searched for free;
- the writer is handed real passages on its topic, and the facts check (facts.py) settles what Allah or the
  Prophet said only by them, never by a model's memory. Words in quotation marks must be in them;
- where each one is from is added to the caption by code;
- prophets, companions, angels and Allah are never drawn or voiced: said to the writer and the planner,
  and taken out by code if a planner does it anyway.

It goes by what the page is about, so it holds for any Islam page, however it was set up.
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import math
import os
import re
import ssl
import threading
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import certifi

from content_lab_factory.providers import connection
from content_lab_factory.providers.llm import NoConnection
from content_lab_factory.reels import quran
from content_lab_factory.reels.asked import gist

log = logging.getLogger(__name__)

NICHE = "islam"
_ABOUT = re.compile(r"\b(?:islam|islamic|muslims?|qur'?an|hadiths?|sunnah|deen)\b", re.IGNORECASE)


def applies(page: dict[str, Any] | None) -> bool:
    """Whether this page is about Islam: by its own description, as other niches are told apart."""

    page = page or {}
    if page.get("niche") == NICHE:
        return True
    dna = page.get("dna") or {}
    return bool(_ABOUT.search(" ".join([str(dna.get("niche") or ""), *map(str, dna.get("niche_tags") or [])])))


# ---- the texts ------------------------------------------------------------------------------------

_RAW = "https://raw.githubusercontent.com/fawazahmed0/"
_QURAN = f"{_RAW}quran-api/93e6f64925ae76273520d636fcaaf061129f2316/editions/eng-ummmuhammad.min.json"
_ARABIC = f"{_RAW}quran-api/93e6f64925ae76273520d636fcaaf061129f2316/editions/ara-quransimple.min.json"
_HADITH = f"{_RAW}hadith-api/df57907be35291c91ad6a6691180e22ca9920784/editions/"
#: file name: where it is, and its SHA-256
FILES = {
    "quran.json": (_QURAN, "2b151ae6829e1edff538189a5ec8b102e00eaae820bbc343df53a605ec5f463f"),
    "quran-arabic.json": (_ARABIC, "ef8a46246dca0806eaa1990e82a15d9f1be404ca2a739a550316d3feb4ce6e62"),
    "bukhari.json": (_HADITH + "eng-bukhari.min.json", "60f8dfcf2cb8bcd2c8e281be68d912ee153e0fc4d02ad317d33c532d3814a04f"),
    "muslim.json": (_HADITH + "eng-muslim.min.json", "b5a04a66206b2cfaab18e2439ed2efeb824c6e179627e36a883dc060c03d4960"),
}  # fmt: skip
QURAN, BUKHARI, MUSLIM = "Quran", "Sahih al-Bukhari", "Sahih Muslim"
#: Whose English it is, for the caption.
TRANSLATION = "Saheeh International"


class TextsDamaged(ValueError):
    """What came is not the text it should be, so nothing is made from it."""


@dataclass(frozen=True)
class Passage:
    name: str  # "Quran 94:5", "Sahih Muslim 2664"
    text: str


_STOP = frozenset(
    ["the", "and", "for", "that", "this", "with", "from", "was", "were", "are", "his", "her", "him", "she", "they", "them", "then", "than", "but", "not", "you", "your", "who", "whom", "what", "when", "where", "which", "will", "would", "shall", "have", "has", "had", "did", "does", "into", "upon", "there", "their", "said", "says", "say", "one", "all", "any", "our", "out", "how", "why", "about", "it's", "its", "let", "may", "also", "been", "being", "over", "more", "most", "very", "just"]
)


def _stem(word: str) -> str:
    for end in ("ings", "ing", "edly", "ed", "ies", "es", "s", "ly"):
        if word.endswith(end) and len(word) - len(end) >= 4:
            return word[: -len(end)]
    return word


#: The translations use the English names, and people say the Arabic ones.
_NAMES = {
    "nuh": "noah", "ibrahim": "abraham", "ismail": "ishmael", "ishaq": "isaac", "yaqub": "jacob", "yusuf": "joseph",
    "musa": "moses", "harun": "aaron", "dawud": "david", "sulayman": "solomon", "sulaiman": "solomon", "ayyub": "job",
    "yunus": "jonah", "yahya": "john", "zakariya": "zechariah", "isa": "jesus", "maryam": "mary", "jibril": "gabriel",
    "iblis": "iblees", "salah": "prayer", "sabr": "patience", "dua": "supplication", "zakat": "zakah",
    "jannah": "paradise", "whale": "fish",
}  # fmt: skip


def _terms(text: str) -> list[str]:
    words = [w for w in re.findall(r"[a-z]{3,}", _bare(text)) if w not in _STOP]
    # Both names: Bukhari and Muslim keep some of the Arabic ones.
    return [_stem(w) for w in [*words, *(_NAMES[w] for w in words if w in _NAMES)]]


def _bare(text: str) -> str:
    text = re.sub(r"[’‘`']", "", text.casefold())
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", text)).strip()


#: "Quran 94:5-6", "(2:286)", "Bukhari 6464", "Sahih Muslim, hadith no. 2664"
_VERSE = re.compile(r"(?<![\d:])(\d{1,3}):(\d{1,3})(?:\s*[-–]\s*(\d{1,3}))?(?![\d:])")
_BOOK = re.compile(r"\b(bukhari|muslim)\b[\s,:#(]*(?:hadith)?[\s,:#]*(?:no\.?|number)?\s*(\d{1,5})\b", re.IGNORECASE)


_NUMBERED = re.compile(r"\bverses?\s+\d{1,3}(?:(?:\s*,\s*|\s+and\s+|\s*,\s*and\s+)\d{1,3})*\b", re.IGNORECASE)


class Texts:
    """The Quran, Bukhari and Muslim in English, looked up by reference or by what they say, and the Quran in Arabic."""

    def __init__(self, passages: list[Passage], arabic: quran.Arabic | None = None) -> None:
        self.passages = passages
        self.arabic = arabic or quran.Arabic({})
        self._at = {p.name: i for i, p in enumerate(passages)}
        self._found: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self._long = []
        for i, p in enumerate(passages):
            counts = Counter(_terms(p.text))
            self._long.append(sum(counts.values()))
            for term, n in counts.items():
                self._found[term].append((i, n))
        self._usual = sum(self._long) / max(len(self._long), 1)
        self._whole = "|".join(f" {_bare(p.text)} " for p in passages)

    @classmethod
    def load(cls, folder: Path) -> Texts:
        rows = json.loads((folder / "quran.json").read_text(encoding="utf-8"))["quran"]
        # The translator's additions stay, without their brackets: nobody reads those out.
        out = [Passage(f"{QURAN} {v['chapter']}:{v['verse']}", re.sub(r"[\[\]]", "", v["text"]).strip()) for v in rows]
        for file, book in (("bukhari.json", BUKHARI), ("muslim.json", MUSLIM)):
            joined: dict[str, str] = {}
            for h in json.loads((folder / file).read_text(encoding="utf-8"))["hadiths"]:
                # Muslim is quoted by the number that several tellings of one hadith share.
                number = str(h.get("arabicnumber") or "").split(".")[0]
                if number and h["text"].strip():
                    joined[number] = "\n".join(filter(None, [joined.get(number), " ".join(h["text"].split())]))
            out += [Passage(f"{book} {n}", text) for n, text in joined.items()]
        return cls(out, quran.Arabic.of(json.loads((folder / "quran-arabic.json").read_text(encoding="utf-8"))["quran"]))

    def counted(self, text: str) -> list[Passage]:
        """What the saved Arabic itself says of the surahs a text names: their verses and the letters those end in."""

        return [Passage(f"{QURAN} {n}", self.arabic.about(n)) for n in quran.named(text)[:3] if self.arabic.count(n)]

    def verses_of(self, line: str, text: str) -> list[Passage]:
        """ "Verse 4", in a reel about one surah."""

        surahs = quran.named(line) or quran.named(text)
        if len(surahs) != 1:
            return []
        numbers = [int(n) for m in _NUMBERED.finditer(line) for n in re.findall(r"\d+", m[0])]
        return [p for n in dict.fromkeys(numbers) if (p := self.get(f"{QURAN} {surahs[0]}:{n}"))]

    def get(self, name: str) -> Passage | None:
        at = self._at.get(name)
        return None if at is None else self.passages[at]

    def references(self, text: str) -> tuple[list[Passage], list[str]]:
        """The passages a line names, and the references in it that don't exist."""

        names = []
        for m in _VERSE.finditer(text):
            chapter, first, last = int(m[1]), int(m[2]), int(m[3] or m[2])
            names += [f"{QURAN} {chapter}:{v}" for v in range(first, min(max(first, last), first + 12) + 1)]
        names += [f"{BUKHARI if m[1].lower() == 'bukhari' else MUSLIM} {int(m[2])}" for m in _BOOK.finditer(text)]
        found = [p for n in dict.fromkeys(names) if (p := self.get(n))]
        return found, [n for n in dict.fromkeys(names) if not self.get(n)]

    def search(self, text: str, *, verses: int = 3, hadiths: int = 3) -> list[Passage]:
        """What says most about this (BM25), some from the Quran and some from hadith."""

        scores: dict[int, float] = defaultdict(float)
        total = len(self.passages)
        for term in set(_terms(text)):
            rows = self._found.get(term) or []
            if not rows:
                continue
            rare = math.log(1 + (total - len(rows) + 0.5) / (len(rows) + 0.5))
            for i, n in rows:
                scores[i] += rare * n * 2.2 / (n + 1.2 * (0.35 + 0.65 * self._long[i] / self._usual))
        room = {True: verses, False: hadiths}
        out = []
        for i in sorted(scores, key=lambda i: -scores[i]):
            kind = self.passages[i].name.startswith(QURAN)
            if room[kind] > 0:
                room[kind] -= 1
                out.append(self.passages[i])
            if not any(room.values()):
                break
        return out

    def has(self, words: str) -> bool:
        """Whether these exact words are in them, whatever the punctuation. "..." may leave words out."""

        parts = [b for p in re.split(r"\.{3}|…", words) if (b := _bare(p))]
        return bool(parts) and all(f" {b} " in self._whole for b in parts)


_LOCK = threading.Lock()
_LOADED: dict[Path, Texts] = {}


def _download(url: str) -> bytes:
    # Windows can hold an expired certificate (see facts.wikipedia).
    trusted = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen(url, timeout=60, context=trusted) as answer:
        return answer.read()  # type: ignore[no-any-return]


def texts(data_dir: Path, *, download: Any = None) -> Texts:
    """The texts, fetched the first time they are needed. Without them no reel is written."""

    folder = Path(data_dir) / "scripture"
    with _LOCK:
        if folder in _LOADED:
            return _LOADED[folder]
        folder.mkdir(parents=True, exist_ok=True)
        for name, (url, fingerprint) in FILES.items():
            path = folder / name
            if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == fingerprint:
                continue
            try:
                body = (download or _download)(url)
            except urllib.error.HTTPError as exc:
                raise TextsDamaged(f"The Quran and hadith texts couldn't be fetched ({exc.code}), so this reel wasn't written.") from exc
            except OSError as exc:
                raise NoConnection(connection.MESSAGE) from exc
            if hashlib.sha256(body).hexdigest() != fingerprint:
                raise TextsDamaged("The Quran and hadith texts didn't arrive as they should, so this reel wasn't written.")
            part = path.with_suffix(".part")
            part.write_bytes(body)
            os.replace(part, path)
        _LOADED[folder] = Texts.load(folder)
        return _LOADED[folder]


# ---- what the writer is told ----------------------------------------------------------------------

RULES = """THIS PAGE IS ABOUT ISLAM. These rules come before every other one, and the owner set them.
- What Allah says, what the Prophet (peace be upon him) said or did, and what a verse means comes only from the
  passages below, or from others in the Quran, Sahih al-Bukhari or Sahih Muslim you are certain of. Everything is
  looked up afterwards, and a verse or hadith that can't be found is taken out. Never invent,
  improve, stretch or join them, add no detail they don't have (that nobody was watching, what somebody felt), and
  never promise a reward or punishment they don't.
- Quotation marks only around words copied exactly from a passage. Otherwise tell it in your own plain words
  ("the Quran says that with hardship comes ease"). Say which surah, or that it is a hadith.
- A hadith doesn't need quoting: what it is getting at, in everyday words, is enough ("there's a hadith about how small
  kindnesses count"). Leave out what you don't need, and keep its point.
- What is counted in a surah (its verses, the letters they end in) is taken from the counts below, never from memory.
- A verse or hadith keeps its meaning: never cut one so that it says something else.
- What the owner noticed in the text (a pattern in its words or its endings) is told as something noticed, with the verses
  it rests on, and never as what Allah meant by it.
- History that isn't in the passages: only what is widely agreed. Popular stories nobody can trace are left out.
- No rulings (what is halal or haram for somebody, whose prayer counts), nothing on which Muslims differ told as the
  only view, no politics, no sects, nothing against people of any faith, no guilt or fear to get shares.
- Allah, every prophet, the companions, the Prophet's family and angels are never drawn, played, given a voice, a face,
  a shadow, a silhouette or a figure of light. Tell their story over places and things: the desert at night, a well,
  a cave mouth, footprints, a boat, a door, a letter, stars. In a story, say of the Prophet what he did and leave him
  out of `action`, `first_frame` and the cast.
- Ordinary people today can be shown, modestly dressed, called by what they are ("a student"), never by a name.
- The narrator speaks English: no Arabic recitation, only everyday words like salah, dua, sabr. Say "peace be upon him"
  the first time the Prophet is named.
- Whoever speaks or is asked in a hadith is named there, never only "he": "The Prophet, peace be upon him, said yes".
- Warm and human, like a friend who finds this beautiful: no preaching at the viewer, and no jokes about any of it.
A reel can be a reminder, a story from Islamic history, or what a verse or hadith means and why it matters today."""

PASSAGE_CHARS = 420


def notes(ctx: Any) -> list[str]:
    """For whoever thinks up, writes or repairs a reel for this page; nothing on any other page."""

    if not applies(ctx.page):
        return []
    out = [RULES]
    topic, angle = (str(ctx.brief.get(k) or "") for k in ("topic", "angle"))
    about, topic = f"{gist(topic)} {angle}".strip(), f"{topic} {angle}".strip()
    if topic and ctx.texts is not None:
        named, _ = ctx.texts.references(topic)
        surahs = _surahs(topic, ctx.texts)
        # A reel about one surah has it in front of it: the rest only matched on "verse" and "surah".
        found = [*named, *ctx.texts.search(about, verses=2 if surahs else 5, hadiths=2 if surahs else 5)]
        if about != topic and not surahs:  # a long brief may only name its point further on
            found += ctx.texts.search(topic, verses=2, hadiths=2)
        out += surahs
        rows = [f"- {p.name}: {_short(p.text, about, PASSAGE_CHARS)}" for p in dict.fromkeys(found)]
        if rows:
            out.append(
                "Passages found by searching for the topic's words. Exact wording; some won't fit, so use only"
                " what does:\n" + "\n".join(rows)
            )
    return ["\n\n".join(out)]


def _surahs(topic: str, known: Texts) -> list[str]:
    """Each surah the topic names, as it is: what can be counted in it, and a short one whole."""

    out = []
    for p in known.counted(topic):
        number = int(p.name.rpartition(" ")[2])
        count = known.arabic.count(number)
        said = f"{p.name}, counted by the app in the Arabic itself, so it is certain: {p.text}"
        if count <= quran.WHOLE:
            said += "\nThe whole surah, with the letter each verse ends in:\n" + "\n".join(
                f"{v}. ({known.arabic.ending(number, v)}) {_short(q.text, topic, PASSAGE_CHARS)}"
                for v in range(1, count + 1) if (q := known.get(f"{QURAN} {number}:{v}"))
            )  # fmt: skip
        out.append(said)
    return out


def real_arabic(filled: dict[str, Any], scenes: list[dict[str, Any]], known: Texts | None) -> dict[str, Any]:
    """A plan whose second language is Arabic, with the Quran's words only ever the Quran's. The planner names the
    verse and the saved text is put there. What it wrote itself beside a line about Allah, the Quran or a prophet goes:
    REEL_0116 showed a translation of the English where a verse belonged."""

    filled = copy.deepcopy(filled)
    for scene in filled.get("scenes") or []:
        beat = scene.get("beat")
        said = str(scenes[beat].get("said") or "") if isinstance(beat, int) and 0 <= beat < len(scenes) else ""
        holy = is_holy_word(said) or bool(_HOLY.search(said))

        def real(text: Any, said: str = said, holy: bool = holy) -> str:
            text = str(text or "").strip()
            if m := _VERSE.search(text):
                at = int(m[1]), int(m[2])
                english = known.get(f"{QURAN} {at[0]}:{at[1]}") if known and not m[3] else None
                if not known or not english:
                    return ""
                # The verse has to be the one being told, and not any verse.
                told = len(set(_terms(said)) & set(_terms(english.text))) >= 2 or bool(re.search(rf"\bverse {at[1]}\b", said, re.IGNORECASE))
                return known.arabic.shown(*at) if told else ""
            if not holy or not text:
                return text
            return known.arabic.whole_verse(text) if known else ""

        scene["also"] = [real(t) for t in scene.get("also") or []]
        for box in [x for p in scene.get("pictures") or [] for x in (p, *(p.get("items") or []))]:
            if box.get("also"):
                # A label of a word or two ("آية") says nothing for the Quran; a longer one might.
                box["also"] = real(box["also"]) if len(str(box["also"]).split()) > 2 or _VERSE.search(str(box["also"])) else box["also"]
    return filled


def _short(text: str, about: str, room: int) -> str:
    """The stretch of a long passage that says most about something."""

    if len(text) <= room:
        return text
    wanted = set(_terms(about))
    starts = [0, *(m.end() for m in re.finditer(r"[.!?,;:\"]\s*", text))]
    best = max(starts, key=lambda s: (len(wanted & set(_terms(text[s : s + room]))), -s))
    cut = text[best : best + room]
    return ("... " if best else "") + (cut.rsplit(" ", 1)[0] + " ..." if best + room < len(text) else cut)


TOPICS = """

This page is about Islam. Mix the three kinds across the 6: a reminder for an ordinary day, a story from Islamic
history, and what one verse of the Quran or one hadith means. Name only verses, sound hadith (Bukhari or Muslim)
and events you are certain of. No rulings, sects, politics, end-times fear or stories nobody can trace. The first
picture is a place or a thing: never Allah, a prophet, a companion or an angel in any form."""


# ---- what may be drawn ----------------------------------------------------------------------------

DRAW = """THIS PAGE IS ABOUT ISLAM, and this rule comes before every other. Allah, any prophet, the companions, the \
Prophet's family and angels are never drawn: not as a person, a face, a shadow, a silhouette, somebody seen from behind \
or a figure of light, whatever the script says. They are never in `cast`, `items` or `icon`. While they are talked about \
show the place or the thing: desert at night, cave mouth, well, tent, boat, door, footprints, open book, stars. Ordinary \
people are modestly dressed (women in a headscarf and long loose clothes) and called by what they are, "student", \
never by a name. Allah and what He does get no picture or symbol: no star, heart, light, hand, crown or medal for a \
reward or for forgiveness; stay with the person, the animal or the place. A story from the past has only things of \
its time, and `looks` says so: 'plain leather slipper, no laces', 'clay jug', 'oil lamp'. Never add a thing the story \
doesn't have, least of all one that spoils it: no bucket on the well when he has to use his shoe. Nothing that belongs to \
another religion, no building, sign or feast of one: a gate is a plain door, prayer is a prayer rug. No Arabic lettering and no writing on a Quran's pages: letters come out wrong."""

_HOLY = re.compile(
    r"\b(?:allah|god|lord|prophets?|messengers? of|rasul\w*|muhammad|mohammed|mohammad|companions?|sahab\w*|angels?|"
    r"jibr\w+|gabriel|mika'?il|israfil|adam|hawwa|nuh|noah|ibrahim|abraham|isma'?il|ishmael|ishaq|isaac|ya'?qub|jacob|"
    r"yusuf|joseph|musa|moses|harun|aaron|dawu?d|david|sula[iy]man|solomon|ayyub|yunus|jonah|yahya|zakariy\w+|"
    r"zechariah|isa|jesus|maryam|virgin mary|shu'?ayb|salih|idris|ilyas|elijah|abu bakr|umar|omar|uthman|othman|ali|"
    r"khadija\w*|aisha|a'isha|fatima\w*|bilal|hamza|hasan|hussain|husayn|abu hurair\w+|khalid|salman|"
    r"caliphs?|khalifas?)\b",
    re.IGNORECASE,
)
#: Things named after them can be shown: the Prophet's Mosque, Noah's ark, Dawud's armour.
_THING = re.compile(
    r"\b(?:mosque|masjid|ark|boat|ship|cave|well|city|staff|coat|shirt|letter|house|door|tent|camel|whale|fish|sword|shield|"
    r"book|mountain|sea|tree|fire|throne|ring|minaret|grave|tomb|road|desert|dome|cloak|footprints?|sandals?)\b",
    re.IGNORECASE,
)
#: Prizes and signs that stood for what Allah did: REEL_0100 showed "Allah thanked him" as a gold star.
_SYMBOL = re.compile(
    r"^(?:(?:big|gold(?:en)?|bright|shining|glowing|sparkling|red|a|the) )*(?:stars?|sparkles?|hearts?|medals?|trophy|"
    r"trophies|crowns?|halos?|award|rosette|thumbs? up|light|light beam|beam of light|hands?|sun|sunrise|moon|rays?|sunbeams?)$",
    re.IGNORECASE,
)


#: What only Allah does or gives, as a narrator says it.
_HIS = re.compile(r"\b(?:allah|god|lord|forgiv\w+|forgave|merc(?:y|iful)|reward\w*|bless\w*|paradise)\b", re.IGNORECASE)


def _symbols(shown: list[dict[str, Any]], said: str) -> list[dict[str, Any]]:
    """Such signs, up while it is about Allah. Stars that are talked
    about are stars, and so is a king's crown."""

    out = []
    low = " ".join(said.casefold().split())
    starts = [max(low.find(" ".join(str(p.get("from_words") or "").casefold().split())), 0) for p in shown]
    for n, p in enumerate(shown):
        signs = [i for i in p.get("items") or [] if i.get("kind") == "thing" and _SYMBOL.match(_named(i))]
        if not signs:
            continue
        end = next((s for s in starts[n + 1 :] if s > starts[n]), len(low))
        # A phrase may start just after His name: "Allah / thanked him for it".
        heard = low[max(starts[n] - 12, 0) : end]
        if _HIS.search(heard):
            out += [i for i in signs if not re.search(rf"\b{re.escape(_named(i).split()[-1].rstrip('s').casefold())}", heard)]
    return out


def _named(item: dict[str, Any]) -> str:
    return str(item.get("name") or "").replace("-", " ").strip()


_FIGURE = re.compile(r"\b(?:man|woman|person|figure|silhouette|face|standing|holding|robed?|bearded|wings?|kneeling|praying)\b", re.IGNORECASE)


def _is_holy(item: dict[str, Any]) -> bool:
    words = " ".join(str(item.get(k) or "") for k in ("name", "looks", "look", "icon")).replace("-", " ")
    if not _HOLY.search(words):
        return False
    living = item.get("kind") in ("person", "animal") or "look" in item
    return living or not _THING.search(words) or bool(_FIGURE.search(words))


#: What stands for another religion, by name. REEL_0102 showed Paradise as a Shinto shrine's gate, and was posted.
_ANOTHERS = re.compile(
    r"\b(?:tor+ii?|shinto|shrines?|pagodas?|temples?|church\w*|chapels?|cathedrals?|synagogues?|crucifix\w*|christian\w*|christmas|"
    r"santa|bibles?|torah|menorah|star of david|jewish|buddh\w*|hindu\w*|ganesh\w*|krishna|shiva|yin yang|ankh|pentagrams?|zodiac|"
    r"horoscopes?|confuci\w+|rosary|namaste|pray|hands? folded|folded hands|praying hands|hand prayer)\b|^om$|"
    r"^(?:(?:a|the|big|old|gold(?:en)?|silver|stone|wooden|holy) )*cross$",
    re.IGNORECASE,
)
#: The same, by what an icon is filed under. "temple" and "worship" are said of a mosque too.
_FILED = re.compile(r"\b(?:christian|christianity|jesus|judaism|jewish|hinduism|buddhism|shinto|taoism|confucianism|occult|witchcraft|horoscope|pagoda|namaste)\b")  # fmt: skip


def _instead(name: str) -> str:
    return "door-open" if re.search(r"\b(?:tor+ii?|gate)\b", name, re.IGNORECASE) else "prayer-rug" if re.search(r"\b(?:pray\w*|namaste|hands?)\b", name, re.IGNORECASE) else ""  # fmt: skip


def fitting(icon: str, filed: str = "") -> str:
    """The icon a page about Islam shows for this one: itself, or one that isn't another religion's. '' = none."""

    name = icon.replace("-", " ")
    return _instead(name) if _ANOTHERS.search(name) or _FILED.search(filed) else icon


def _of_ours(item: dict[str, Any]) -> bool:
    """Whether this may be drawn here, as something else if need be."""

    box = "icon" if item.get("icon") else "name"
    name = str(item.get(box) or "").replace("-", " ")
    if not _ANOTHERS.search(f"{name} {item.get('looks') or ''}") and not _ANOTHERS.search(name):
        return True
    if not (other := _instead(name)):
        return False
    item[box] = other if box == "icon" else other.replace("-", " ")
    if "looks" in item:
        item["looks"] = ""
    return True


def shown_wrongly(plan: dict[str, Any]) -> str:
    """Somebody who may not be drawn, if the script's own picture notes ask for them. '' = nobody.

    Every way of drawing a reel starts from these notes, the fallbacks included. What is only named after
    them is fine: "the Prophet's Mosque", "the cave of Abu Bakr"."""

    notes = [str(plan.get("first_frame") or "")]
    for beat in plan.get("beats") or []:
        shot = beat.get("shot") or {}
        notes += [str(shot.get("action") or ""), *map(str, shot.get("cast_roles") or [])]
    return next((who for note in notes if (who := _somebody_holy(note))), "")


def without_them(plan: dict[str, Any]) -> dict[str, Any]:
    """The script with every picture note that asks for somebody who may not be drawn taken out. The
    writer was told and asked for it again; the reel is still made, without that picture."""

    plain = "Only the words being said, over soft light and a plain pattern"
    if _somebody_holy(str(plan.get("first_frame") or "")):
        plan = plan | {"first_frame": plain}
    beats = []
    for beat in plan.get("beats") or []:
        shot = dict(beat.get("shot") or {})
        if _somebody_holy(str(shot.get("action") or "")):
            shot["action"] = plain
        shot["cast_roles"] = [r for r in shot.get("cast_roles") or [] if not _somebody_holy(str(r))]
        beats.append(beat | {"shot": shot})
    return plan | {"beats": beats}


def _somebody_holy(text: str) -> str:
    """The prophet, companion or angel a text is about; '' = nobody, or only something named after them."""

    rest = re.sub(rf"(?:{_HOLY.pattern})['’]s?\s+\w+", " ", text, flags=re.IGNORECASE)
    rest = re.sub(rf"{_THING.pattern}\s+of\s+(?:the\s+)?(?:{_HOLY.pattern})", " ", rest, flags=re.IGNORECASE)
    # The word "Allah" itself may be on screen.
    return next((m[0] for m in _HOLY.finditer(rest) if m[0].casefold() not in ("allah", "god", "lord")), "")


# ---- real clips (footage.py) ------------------------------------------------------------------------

#: What a stock clip is filed under that has no place here. "Fire dance" and "wine glass" both count.
_UNFIT = re.compile(
    r"\b(?:alcohol\w*|beers?|wines?|whisk(?:e)?y|vodka|cocktails?|champagne|liquor|pubs?|bars?|bartender|nightclubs?|clubbing|party|parties|"
    r"danc\w+|concerts?|music\w*|guitars?|pianos?|violins?|drums?|singers?|singing|dj|festivals?|casinos?|gambl\w+|poker|betting|"
    r"pigs?|piggy|pork|bacon|ham|bikinis?|swimsuits?|swimwear|lingerie|underwear|nude\w*|naked|sexy|sensual|erotic|topless|"
    r"kiss\w*|romantic|romance|valentine\w*|yoga|meditat\w+|tattoos?|smoking|cigar\w*|vap(?:e|ing)|hookah|shisha|halloween|easter|"
    r"statues?|sculptures?|idols?|monks?|nuns?|priests?|angels?|fairy|witch\w*|magic|protests?|demonstrations?|soldiers?|guns?)\b",
    re.IGNORECASE,
)
_OURS = re.compile(r"\b(?:mosques?|masjid|islam\w*|muslims?|quran\w*|koran|kaaba|minarets?)\b", re.IGNORECASE)
_WOMAN = re.compile(r"\b(?:wom[ae]n|girls?|female|lady|ladies|brides?|mothers?|mom|mum|blonde|brunette|ballerina)\b", re.IGNORECASE)
_COVERED = re.compile(r"\b(?:hijab|headscarf|head scarf|niqab|veil(?:ed)?|muslim\w*|islam\w*)\b", re.IGNORECASE)
_PEOPLE = re.compile(
    r"\b(?:m[ae]n|wom[ae]n|people|persons?|human|boys?|girls?|child(?:ren)?|kids?|bab(?:y|ies)|hands?|fingers?|face|faces|portrait|"
    r"crowd|famil(?:y|ies)|father|mother|silhouettes?|walking|pedestrians?|couples?|friends?|worker|student|farmer|traveller|traveler|"
    r"hiker|male|female)\b",
    re.IGNORECASE,
)


def _filed_as(clip: dict[str, Any]) -> str:
    return f"{clip.get('tags') or ''} {str(clip.get('url') or '').rstrip('/').rpartition('/')[2]}".replace("-", " ").replace("_", " ")


def clip_fits(clip: dict[str, Any]) -> bool:
    """Whether a stock clip may be offered at all, by what it is filed under. The finished shots are looked at too."""

    words = _filed_as(clip)
    if _OURS.search(words):
        # A mosque is often filed under "temple" too, and the prayer in it under "meditation".
        words = re.sub(r"\b(?:temples?|meditat\w+)\b", " ", words, flags=re.IGNORECASE)
    if _UNFIT.search(words) or _ANOTHERS.search(words) or _FILED.search(words.casefold()):
        return False
    return not _WOMAN.search(words) or bool(_COVERED.search(words))


def has_people(clip: dict[str, Any]) -> bool:
    return bool(_PEOPLE.search(_filed_as(clip)))


def nobody_during(words: list[str], before: bool = False) -> list[bool]:
    """For each word said, whether nobody may be on screen: whoever it is would be taken for the prophet or
    companion this sentence is about. "He" in the next sentence is still him. ``before``: it was him at the end of the last line."""

    out: list[bool] = []
    sentence: list[str] = []
    for n, word in enumerate(words):
        sentence.append(word)
        if word.rstrip("\"'”’)")[-1:] in (".", "!", "?") or n == len(words) - 1:
            said = " ".join(sentence)
            before = bool(_somebody_holy(said) or _of_a_prophet(said)) or (before and bool(re.search(r"\b(?:he|him|his|she|her|hers|they|them|their)\b", said, re.IGNORECASE)))
            out += [before] * len(sentence)
            sentence = []
    return out


#: Clothes of the past, by what a planner calls them.
_LONG_AGO = re.compile(r"\b(?:robes?|tunic|turban|head ?(?:cloth|scarf|wrap)|sandals|cloak|bedouin)\b", re.IGNORECASE)
_SANDY = re.compile(r"\b(?:sand\w*|dust\w*|desert|dunes?|dry|arid|journey|caravan|well|road|path|track)\b", re.IGNORECASE)
#: Drawn places with nothing of today in them.
_TIMELESS = re.compile(r"\b(?:desert|oasis|canyon|cave|mountain|sea|river|lake|cliff|ruins|raft|ship deck|beach|night sky)s?\b", re.IGNORECASE)
_SHOE = re.compile(r"\b(?:(?:an?|his|the|one|plain|old|soft|brown|leather|simple|worn|wet|dry) )*(?:shoe|boot)s?\b", re.IGNORECASE)
SLIPPER = "old soft leather slipper, no laces, no heel, pointed toe"


def _of_its_time(document: dict[str, Any]) -> None:
    """A story from long ago has no shop fronts and no lace-ups. "Dry road with sandy ground" was a street with
    a pizza shop, and the shoe a brogue, whatever the planner was told (REEL_0101)."""

    if not any(m.get("outfit") == "robe" or _LONG_AGO.search(str(m.get("look") or "")) for m in document.get("cast") or []):
        return
    for scene in document.get("scenes") or []:
        place = str(scene.get("place") or "")
        if place and not _TIMELESS.search(place):
            scene["place"] = "desert" if _SANDY.search(place) else ""
        for item in [i for p in scene.get("pictures") or [] for i in p.get("items") or []]:
            if item.get("kind") == "thing" and re.fullmatch(_SHOE.pattern, str(item.get("name") or "").strip(), re.IGNORECASE):
                more = _SHOE.sub("", str(item.get("looks") or item.get("label") or "")).strip(" ,")
                item.update(name="leather slipper", looks=", ".join(q for q in (SLIPPER, more) if q), label="")
            elif item.get("kind") == "person":
                item["looks"] = _SHOE.sub(SLIPPER.split(",")[0], str(item.get("looks") or ""))
                if _SHOE.search(str(item.get("holding") or "")):
                    item["holding"] = "leather slipper"


def _nobody_beside_his_name(shown: list[dict[str, Any]], said: str) -> list[dict[str, Any]]:
    """No person is up while a prophet is named: whoever it is would be taken for him. REEL_0101 showed the
    traveller under "The Prophet, peace be upon him, told this story". An open book is, and they come after."""

    plain = " ".join(said.split())
    low = plain.casefold()
    starts = [max(low.find(" ".join(str(p.get("from_words") or "").casefold().split())), 0) for p in shown]
    sentences = [(m.start(), m.end()) for m in re.finditer(r"[^.!?]+[.!?]*\s*", plain)]
    out: list[dict[str, Any]] = []
    for n, p in enumerate(shown):
        person = next((i for i in p.get("items") or [] if i.get("kind") == "person"), None)
        end = next((s for s in starts[n + 1 :] if s > starts[n]), len(plain))
        parts = [(max(a, starts[n]), min(b, end)) for a, b in sentences if a < end and b > starts[n]]
        if person is None or not any(_of_a_prophet(plain[a:b]) for a, b in parts):
            out.append(p)
            continue
        book = {**person, "kind": "thing", "name": "open book", "looks": "", "size": "normal", "label": "", "from_words": "", "does": "",
                "act": "", "close": False, "holding": "", "feeling": "neutral", "where": "", "amount": 0}  # fmt: skip
        before = None
        for a, b in parts:
            named = _of_a_prophet(plain[a:b])
            if named == before:
                continue
            words = str(p.get("from_words") or "") if before is None else " ".join(plain[a:b].split()[:4])
            before = named
            up = {**p, "from_words": words}
            out.append({**up, "how": "one", "contact": "", "items": [book]} if named else up)
    return out


_HE = re.compile(r"\bhe (?:said|says|replied|answered|told|smiled and said)\b", re.IGNORECASE)
_ASKED = re.compile(r"\b(?:people|they|companions?) (?:then )?asked\b(?!\s+(?-i:[A-Z]))", re.IGNORECASE)
_THE_PROPHET = re.compile(r"\b(?:prophet|messenger|muhammad)\b", re.IGNORECASE)


def nameless(lines: list[str]) -> str:
    """The line where a question is answered by a "he" nobody has named. '' = none.

    REEL_0100: "The people asked if there is reward even for serving animals. He said yes"."""

    said = ""
    for line in lines:
        said += " " + line
        if _ASKED.search(line) and _HE.search(line) and not _THE_PROPHET.search(said):
            return line
    return ""


#: The skull of that desert, and what our villages and halls have of a church.
_NOT_HERE = {"skull", "church", "altar", "organ"}


def set_right(document: dict[str, Any]) -> None:
    """The drawn desert is the American one: its cactus and its skull have no place in Arabia (REEL_0100)."""

    for scene in document.get("scenes") or []:
        made = (scene.get("background") or {}).get("made") or {}
        if made.get("set"):
            made["set"] = [
                {**t, "thing": "palm"} if t.get("thing") == "saguaro" else t for t in made["set"] if t.get("thing") not in _NOT_HERE
            ]


def cover(document: dict[str, Any], said: list[str] | None = None) -> list[str]:
    """Take anybody who may not be drawn out of a planned reel, and say who that was.

    Words on screen stay ("Allah"), and a picture left empty shows its place. ``said``: what the narrator says
    in each beat, which tells a star for Allah's thanks from a star."""

    gone: list[str] = []
    # A planner may call somebody "the man" in the pictures and say who he is only in the cast.
    kept = []
    for member in document.get("cast") or []:
        if _is_holy({"look": "", **member}):
            gone.append(str(member.get("name") or ""))
        else:
            kept.append(member)
    if "cast" in document:
        document["cast"] = kept
    names = {g.casefold() for g in gone}
    _of_its_time(document)
    for scene in document.get("scenes") or []:
        # Without it the picture before it stays up, or a scene that starts with one shows its place.
        shown = scene.get("pictures") or []
        if _ANOTHERS.search(str(scene.get("place") or "")):
            scene["place"] = ""
        beat = scene.get("beat")
        heard = said[beat] if said and isinstance(beat, int) and 0 <= beat < len(said) else ""
        symbols = _symbols(shown, heard)
        if symbols:
            gone += [str(i["name"]) for i in symbols]
            for p in shown:
                if left := [i for i in p.get("items") or [] if not any(i is s for s in symbols)]:
                    if len(left) < 2 <= len(p["items"]):
                        p["how"] = "one"
                    p["items"] = left
                elif p.get("items"):
                    p["items"] = [] if p is shown[0] else None
            scene["pictures"] = [p for p in shown if p.get("items") is not None]
        if heard and scene.get("pictures"):
            scene["pictures"] = _nobody_beside_his_name(scene["pictures"], heard)
        for picture in [*(scene.get("pictures") or []), *(scene.get("figures") or [])]:
            left = []
            for item in picture.get("items") or []:
                words = item.get("kind") in ("words", "number")
                name = str(item.get("name") or item.get("icon") or "")
                if not words and (name.casefold() in names or _is_holy(item) or not _of_ours(item)):
                    gone.append(name)
                    if item.get("icon") and (item.get("label") or item.get("text")):
                        left.append({**item, "icon": ""})  # a label can stay without its drawing
                else:
                    left.append(item)
            if len(left) < len(picture.get("items") or []):
                picture["items"] = left
                if "contact" in picture:
                    picture["contact"] = ""
                if "how" in picture and len(left) < 2:
                    picture["how"] = "one"
            else:
                picture["items"] = left
        if "figures" in scene:
            scene["figures"] = [f for f in scene["figures"] if f.get("items") or f.get("kind") == "chart"]
    return list(dict.fromkeys(g for g in gone if g))


# ---- what the facts check is told ------------------------------------------------------------------

FIND = """

This reel is from a page about Islam. Here every line that says what Allah says or promises, what the Quran or a hadith
says or means, what the Prophet said, did or felt, what a prophet or companion did, or what Islam teaches is a claim, however
simply it is told, and it is always serious. So is every detail of a story told from the Quran or history: who was
there, what somebody thought, that nobody was watching. So are the source a line names and every event of Islamic history. Write the
claim with the words the English translation is likely to use, and with the surah and verse or hadith number if one is given.
Each detail from the Quran is a claim of its own. A hadith told in the reel's own words is one claim: what the reel makes of it.
How many verses a surah has, or what letter a verse ends in, is a claim, and a serious one.
How the narrator feels about it, and plain encouragement that puts no words in anybody's mouth, is not a claim."""

JUDGE = """

This reel is from a page about Islam. What Allah or the Quran says, and what any prophet said or did, is settled only by the
sources named Quran, Sahih al-Bukhari and Sahih Muslim, by what the passage says and never by your memory. True needs a passage
that says it: same meaning, nothing added, no promise made bigger, no condition left out. A plain retelling in everyday
English is fine. A hadith only has to be understood rightly: a claim that gives its general point in other words, leaves
details out or sums it up is true, and so is one with a harmless detail of how it happened. It is false or unsure only if
the point is another one, a promise, threat or ruling is added, or it goes against what the passage says. A source named
"Quran" and one number was counted in the Arabic by computer: it settles how many verses there are and how they end. A passage on the same subject that doesn't say it settles nothing: unsure. If one detail of a claim isn't in the passage, the claim is unsure, however true the rest is. A reference that belongs to another
passage is false. History can be settled by the other sources. A ruling or view on which Muslim scholars differ, told as the only
one, is unsure."""

FIX = """

This reel is from a page about Islam. Never put a verse or hadith right from memory: say what a passage in the sources says, or
take the claim out. When a passage tells the story but not one detail in the line ("he had no bucket"), keep the line and take
only that detail out, with nothing in its place. Quotation marks only around words copied exactly from one."""

#: Who says it: only their own words, never Wikipedia's, can settle this.
_SAID = re.compile(
    r"\b(?:allah|god|qur'?an|surah?|verse|ayah|prophet|messenger|muhammad|hadith|sunnah)\b", re.IGNORECASE
)
_SAYS = re.compile(
    r"\b(?:sa(?:y|ys|id|ying)|tell|tells|told|promis\w+|teach\w*|taught|command\w*|forb\w+|warn\w*|describ\w+|call(?:s|ed)|"
    r"lov(?:e|es|ed)|reward\w*|forgiv\w+|reveal\w*|mention\w*|according)\b",
    re.IGNORECASE,
)
_QUOTED = re.compile(r"[\"“]([^\"“”]{12,}?)[\"”]")


#: A prophet, whose story only the texts can tell: Wikipedia also has other faiths' versions, and legends.
_PROPHET = re.compile(
    r"\b(?:prophets?|messengers? of (?:allah|god)|allah['’]s messengers?|muhammad|mohammed|mohammad|adam|nuh|noah|ibrahim|"
    r"abraham|isma'?il|ishmael|ishaq|isaac|ya'?qub|jacob|yusuf|joseph|musa|moses|harun|aaron|dawu?d|david|sula[iy]man|"
    r"solomon|ayyub|yunus|jonah|yahya|zakariy\w+|zechariah|isa|jesus|shu'?ayb|salih|idris|ilyas|elijah)\b",
    re.IGNORECASE,
)
#: Named after them, or about somebody near them: ordinary history.
_THEIRS = re.compile(
    rf"(?:{_PROPHET.pattern}\s*)+['’]s?\s+(?:mosque|masjid|city|grave|tomb|time|era|birthday|uncles?|aunts?|wife|wives|"
    r"family|companions?|cousins?|daughters?|sons?|grandsons?|friends?)\b",
    re.IGNORECASE,
)


def _of_a_prophet(text: str) -> bool:
    return bool(_PROPHET.search(_THEIRS.sub(" ", text)))


#: Said with the Prophet's name, these don't make it somebody else's story.
_NOT_A_PROPHET = re.compile(
    r"^(?:allah|god|lord|prophets?|messengers? of|rasul\w*|muhammad|mohammed|mohammad|companions?|sahab\w*|angels?|jibr\w+|gabriel|"
    r"mika'?il|israfil|hawwa|abu bakr|umar|omar|uthman|othman|ali|khadija\w*|aisha|a'isha|fatima\w*|bilal|hamza|hasan|hussain|husayn|"
    r"abu hurair\w+|khalid|salman|maryam|virgin mary|caliphs?|khalifas?)$",
    re.IGNORECASE,
)


def other_prophets(text: str) -> set[str]:
    """Prophets named here who aren't Muhammad: "the Prophet" may then be one of them."""

    return {m[0].casefold() for m in _HOLY.finditer(text) if not _NOT_A_PROPHET.match(m[0])}


def about_allah(text: str) -> bool:
    """Whether this says what Allah is, does or gives, which gets no picture or sign."""

    return bool(_HIS.search(text))


def is_holy_word(text: str) -> bool:
    return bool(_SAID.search(text)) or _of_a_prophet(text)


def needs_text(claim: str) -> bool:
    """Whether a claim says what the Quran or a hadith says, or what a prophet did, so that only they can settle it."""

    return _of_a_prophet(claim) or bool(_SAID.search(claim) and _SAYS.search(claim)) or bool(_VERSE.search(claim) or _BOOK.search(claim))


def from_texts(source: str) -> bool:
    return source.startswith((QURAN + " ", BUKHARI + " ", MUSLIM + " "))


def link(source: str) -> str:
    book, _, number = source.rpartition(" ")
    if book == QURAN:
        return "https://quran.com/" + number.replace(":", "/")
    return f"https://sunnah.com/{'bukhari' if book == BUKHARI else 'muslim'}:{number}"


def bad_quotes(lines: list[str], known: Texts) -> list[tuple[str, str]]:
    """(line, what is wrong) for every quotation that is in none of the texts and every reference that
    doesn't exist. Found by looking, not by a model."""

    out = []
    for i, line in enumerate(lines):
        _, missing = known.references(line)
        out += [(line, f"There is no {m}.") for m in missing]
        near = " ".join(lines[max(0, i - 1) : i + 2])
        for quoted in _QUOTED.findall(line):
            if len(quoted.split()) >= 4 and _SAID.search(near) and not known.has(quoted):
                out.append((line, "These exact words aren't in the Quran, Bukhari or Muslim."))
    return out


#: "There was no bucket", "he had no rope", "without a cup", "nobody was watching": what a teller adds to a story.
_MISSING = re.compile(
    r"\b(?:there (?:was|were|wasn['’]t|weren['’]t)|(?:he|she|it|they|who|man|woman) (?:had|found|saw)|with|without)"
    r"(?P<no> no| not? an?y?|(?<=without)(?: an?y?)?|(?<=n['’]t)(?: an?y?)?)\s+(?P<what>[a-z]+(?:\s+[a-z]+)?)",
    re.IGNORECASE,
)
_NOBODY = re.compile(r"\b(?:nobody|no one|no-one)\s+(?:else\s+)?(?:was|were|had|saw|knew|came|helped|watched|noticed|could|would|around)\b", re.IGNORECASE)
_IDIOM = {"doubt", "matter", "wonder", "longer", "idea", "need", "choice", "hesitation", "question"}


def not_told(line: str, passage: str) -> list[str]:
    """The things a line says weren't there that its passage never mentions."""

    known = set(_terms(passage))
    out = []
    for m in _MISSING.finditer(line):
        words = [w for w in re.findall(r"[a-z]+", m["what"].casefold()) if len(w) > 2 and w not in _STOP]
        if words and not _IDIOM & set(words) and not known & {_stem(w) for w in words}:
            out.append(m[0].strip())
    if (m2 := _NOBODY.search(line)) and not re.search(r"\b(?:nobody|no one|no-one|none|alone)\b", passage, re.IGNORECASE):
        out.append(m2[0])
    return out


def sources_line(found: list[str]) -> str:
    """'Quran 94:5 (Saheeh International), Sahih Muslim 2664' for the caption."""

    names = list(dict.fromkeys(f for f in found if from_texts(f)))[:5]
    if not names:
        return ""
    translated = [i for i, n in enumerate(names) if n.startswith(QURAN) and ":" in n]
    if translated:
        last = translated[-1]
        names[last] += f" ({TRANSLATION})"
    return "Sources: " + ", ".join(names)


def uncredited(captions: list[str]) -> list[str]:
    return [c.split("\n\nSources:")[0] for c in captions]


def credit(captions: list[str], facts: Any) -> list[str]:
    """Where it is from, under every caption, from what the check found and not from the writer."""

    line = sources_line([f.source for f in (facts.facts if facts else []) if f.status == "confirmed"])
    return [f"{c.rstrip()}\n\n{line}" if line and line not in c else c for c in captions]
