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
_HADITH = f"{_RAW}hadith-api/df57907be35291c91ad6a6691180e22ca9920784/editions/"
#: file name: where it is, and its SHA-256
FILES = {
    "quran.json": (_QURAN, "2b151ae6829e1edff538189a5ec8b102e00eaae820bbc343df53a605ec5f463f"),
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


class Texts:
    """The Quran, Bukhari and Muslim in English, looked up by reference or by what they say."""

    def __init__(self, passages: list[Passage]) -> None:
        self.passages = passages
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
        return cls(out)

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
  looked up afterwards, and a reel with a verse or hadith that can't be found is thrown away. Never invent,
  improve, stretch or join them, add no detail they don't have (that nobody was watching, what somebody felt), and
  never promise a reward or punishment they don't.
- Quotation marks only around words copied exactly from a passage. Otherwise tell it in your own plain words
  ("the Quran says that with hardship comes ease"). Say which surah, or that it is a hadith.
- A verse or hadith keeps its meaning: never cut one so that it says something else.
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
    topic = " ".join(str(ctx.brief.get(k) or "") for k in ("topic", "angle")).strip()
    if topic and ctx.texts is not None:
        named, _ = ctx.texts.references(topic)
        found = list(dict.fromkeys([*named, *ctx.texts.search(topic, verses=5, hadiths=5)]))
        rows = [f"- {p.name}: {_short(p.text, topic, PASSAGE_CHARS)}" for p in found]
        if rows:
            out.append(
                "Passages found by searching for the topic's words. Exact wording; some won't fit, so use only"
                " what does:\n" + "\n".join(rows)
            )
    return ["\n\n".join(out)]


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
doesn't have, least of all one that spoils it: no bucket on the well when he has to use his shoe. No Arabic lettering and no writing on a Quran's pages: letters come out wrong."""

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
    r"trophies|crowns?|halos?|award|rosette|thumbs? up|light|light beam|beam of light|hands?)$",
    re.IGNORECASE,
)


#: What only Allah does or gives, as a narrator says it.
_HIS = re.compile(r"\b(?:allah|god|lord|forgiv\w+|forgave|merc(?:y|iful)|reward\w*|bless\w*|paradise)\b", re.IGNORECASE)


def _symbols(shown: list[dict[str, Any]], said: str) -> list[dict[str, Any]]:
    """The pictures with nothing but such a sign in them, up while it is about Allah. Stars that are talked
    about are stars, and so is a king's crown."""

    out = []
    low = " ".join(said.casefold().split())
    starts = [max(low.find(" ".join(str(p.get("from_words") or "").casefold().split())), 0) for p in shown]
    for n, p in enumerate(shown):
        items = p.get("items") or []
        names = [str(i.get("name") or "").replace("-", " ").strip() for i in items]
        if not items or not all(i.get("kind") == "thing" and _SYMBOL.match(name) for i, name in zip(items, names, strict=True)):
            continue
        end = next((s for s in starts[n + 1 :] if s > starts[n]), len(low))
        # A phrase may start just after His name: "Allah / thanked him for it".
        heard = low[max(starts[n] - 12, 0) : end]
        if _HIS.search(heard) and not any(re.search(rf"\b{re.escape(name.split()[-1].rstrip('s').casefold())}", heard) for name in names):
            out.append(p)
    return out


_FIGURE = re.compile(r"\b(?:man|woman|person|figure|silhouette|face|standing|holding|robed?|bearded|wings?|kneeling|praying)\b", re.IGNORECASE)


def _is_holy(item: dict[str, Any]) -> bool:
    words = " ".join(str(item.get(k) or "") for k in ("name", "looks", "look", "icon")).replace("-", " ")
    if not _HOLY.search(words):
        return False
    living = item.get("kind") in ("person", "animal") or "look" in item
    return living or not _THING.search(words) or bool(_FIGURE.search(words))


def shown_wrongly(plan: dict[str, Any]) -> str:
    """Somebody who may not be drawn, if the script's own picture notes ask for them. '' = nobody.

    Every way of drawing a reel starts from these notes, the fallbacks included. What is only named after
    them is fine: "the Prophet's Mosque", "the cave of Abu Bakr"."""

    notes = [str(plan.get("first_frame") or "")]
    for beat in plan.get("beats") or []:
        shot = beat.get("shot") or {}
        notes += [str(shot.get("action") or ""), *map(str, shot.get("cast_roles") or [])]
    for note in notes:
        rest = re.sub(rf"(?:{_HOLY.pattern})['’]s?\s+\w+", " ", note, flags=re.IGNORECASE)
        rest = re.sub(rf"{_THING.pattern}\s+of\s+(?:the\s+)?(?:{_HOLY.pattern})", " ", rest, flags=re.IGNORECASE)
        for m in _HOLY.finditer(rest):
            if m[0].casefold() not in ("allah", "god", "lord"):  # the word itself may be on screen
                return m[0]
    return ""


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


def set_right(document: dict[str, Any]) -> None:
    """The drawn desert is the American one: its cactus and its skull have no place in Arabia (REEL_0100)."""

    for scene in document.get("scenes") or []:
        made = (scene.get("background") or {}).get("made") or {}
        if made.get("set"):
            made["set"] = [
                {**t, "thing": "palm"} if t.get("thing") == "saguaro" else t for t in made["set"] if t.get("thing") != "skull"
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
    for scene in document.get("scenes") or []:
        # Without it the picture before it stays up, or a scene that starts with one shows its place.
        shown = scene.get("pictures") or []
        beat = scene.get("beat")
        heard = said[beat] if said and isinstance(beat, int) and 0 <= beat < len(said) else ""
        symbols = _symbols(shown, heard)
        gone += [str(i["name"]) for p in symbols for i in p["items"]]
        if symbols:
            if shown[0] in symbols:
                shown[0]["items"] = []
            scene["pictures"] = [p for p in shown if p not in symbols or p is shown[0]]
        for picture in [*(scene.get("pictures") or []), *(scene.get("figures") or [])]:
            left = []
            for item in picture.get("items") or []:
                words = item.get("kind") in ("words", "number")
                name = str(item.get("name") or item.get("icon") or "")
                if not words and (name.casefold() in names or _is_holy(item)):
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
simply it is told, and it is always serious. So is every detail of a story told from a hadith, the Quran or history: who was
there, what somebody thought, that nobody was watching. So are the source a line names and every event of Islamic history. Write the
claim with the words the English translation is likely to use, and with the surah and verse or hadith number if one is given.
How the narrator feels about it, and plain encouragement that puts no words in anybody's mouth, is not a claim."""

JUDGE = """

This reel is from a page about Islam. What Allah or the Quran says, and what any prophet said or did, is settled only by the
sources named Quran, Sahih al-Bukhari and Sahih Muslim, by what the passage says and never by your memory. True needs a passage
that says it: same meaning, nothing added, no promise made bigger, no condition left out. A plain retelling in everyday
English is fine. A passage on the same subject that doesn't say it settles nothing: unsure. A reference that belongs to another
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


def sources_line(found: list[str]) -> str:
    """'Quran 94:5 (Saheeh International), Sahih Muslim 2664' for the caption."""

    names = list(dict.fromkeys(f for f in found if from_texts(f)))[:5]
    if not names:
        return ""
    if any(n.startswith(QURAN) for n in names):
        last = max(i for i, n in enumerate(names) if n.startswith(QURAN))
        names[last] += f" ({TRANSLATION})"
    return "Sources: " + ", ".join(names)


def uncredited(captions: list[str]) -> list[str]:
    return [c.split("\n\nSources:")[0] for c in captions]


def credit(captions: list[str], facts: Any) -> list[str]:
    """Where it is from, under every caption, from what the check found and not from the writer."""

    line = sources_line([f.source for f in (facts.facts if facts else []) if f.status == "confirmed"])
    return [f"{c.rstrip()}\n\n{line}" if line and line not in c else c for c in captions]
