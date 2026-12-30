"""Sounds in the asset bank: what each one is, where it comes from, how it's found again.

Sounds are bank assets like pictures (kind ``sound``), tagged ``sound:<word>`` so the
resolver finds them, reused across reels, and made only when the bank lacks them:

* a starter pack of 76 effects (whooshes, pops, typing, message pings, clinks, doors,
  thuds, coins, a timer ding...) from SFX Kit by Wyzowl, CC0, shipped with the app and
  added to the bank once;
* real-world sounds (sizzle, chop, pour, simmer, crunch, rain...) generated for free by
  :mod:`content_lab_factory.render.foley` the first time a scene needs them. A few
  variants of each are made over the first reels, so reels don't all sound the same;
  after that they are reused.

A track or effect Mahi adds to the bank by hand (any licence-safe file, tagged with a
sound word) is used the same way and preferred over a generated one.
"""

from __future__ import annotations

import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from content_lab_factory.assets.bank import AssetBank
from content_lab_factory.assets.resolve import STRONG_MATCH, AssetResolver, Slot
from content_lab_factory.db import Database
from content_lab_factory.render import foley

PACK_DIR = Path(__file__).parent / "sfx_kit"
PACK_SETTING = "sound_pack:sfx_kit_v1"  # how many of the pack the bank already has
# Generated variants made per sound word before the bank's ones are simply reused.
VARIANTS = 3


@dataclass(frozen=True)
class Word:
    """A sound the director can ask for, and the words in a scene that suggest it."""

    name: str
    kind: str  # bed (runs under a scene) or hit (lands on a moment)
    hints: tuple[str, ...]
    label: str


# The vocabulary scenes are heard in. Vision and the planner pick from these names.
WORDS: dict[str, Word] = {
    w.name: w
    for w in (
        Word(
            "sizzle",
            "bed",
            (
                "sizzl",
                "fry",
                "frying",
                "fried",
                "sear",
                "pan-fr",
                "saute",
                "sauté",
                "bacon",
                "oil",
                "butter melt",
                "wok",
                "stir-fry",
                "stir fry",
                "crisping",
                "browning",
                "griddle",
                "omelette",
                "pancake",
                "halloumi",
                "skillet",
            ),
            "oil sizzling in a pan",
        ),
        Word(
            "simmer",
            "bed",
            ("simmer", "sauce", "saucepan", "stew", "curry", "soup", "gravy", "bubbling", "chilli"),
            "a pot simmering",
        ),
        Word(
            "boil", "bed", ("boil", "pasta water", "noodles in", "pot of water"), "a rolling boil"
        ),
        Word("stir", "bed", ("stir", "spatula", "wooden spoon", "toss", "mixing in"), "stirring"),
        Word(
            "running water",
            "bed",
            ("rins", "tap", "sink", "running water", "wash", "drain"),
            "a tap running",
        ),
        Word(
            "fire",
            "bed",
            ("fireplace", "campfire", "bonfire", "candle", "candlelit", "log fire"),
            "a fire",
        ),
        Word("rain", "bed", ("rain", "storm", "drizzly", "wet window"), "rain"),
        Word(
            "wind",
            "bed",
            (
                "windy",
                "windswept",
                "gust",
                "breeze",
                "cliff",
                "mountain",
                "hilltop",
                "desert",
                "field",
                "rooftop",
            ),
            "a breeze outside",
        ),
        Word(
            "waves",
            "bed",
            ("beach", "ocean", "seaside", "the sea", "at sea", "shore", "waves", "coast"),
            "waves on a shore",
        ),
        Word(
            "birds",
            "bed",
            (
                "garden",
                "forest",
                "the park",
                "park bench",
                "meadow",
                "sunrise",
                "morning outside",
                "woods",
            ),
            "birds outside",
        ),
        Word(
            "night",
            "bed",
            ("night sky", "stars", "starry", "moonlit", "campsite", "summer night"),
            "crickets at night",
        ),
        Word(
            "city",
            "bed",
            (
                "city",
                "street",
                "traffic",
                "skyline",
                "downtown",
                "new york",
                "gotham",
                "metropolis",
            ),
            "a city street",
        ),
        Word(
            "crowd",
            "bed",
            ("cafe", "café", "restaurant", "crowd", "audience", "party", "office", "market"),
            "people murmuring",
        ),
        Word("clock", "bed", ("ticking", "clock on the wall"), "a clock ticking"),
        Word(
            "page turn",
            "hit",
            ("comic", "page", "book", "journal", "notebook", "panel"),
            "a page turning",
        ),
        Word(
            "chop",
            "hit",
            ("chop", "slic", "dice", "dicing", "knife", "cutting board", "chopping", "mince"),
            "knife chopping on a board",
        ),
        Word(
            "crunch",
            "hit",
            ("crunch", "crispy", "crisp", "bite", "toast", "crackling"),
            "a crispy bite",
        ),
        Word(
            "clink",
            "hit",
            ("plate", "plating", "serv", "bowl", "dish up", "on the table", "dinner is"),
            "a plate set down",
        ),
        Word("cutlery", "hit", ("fork", "cutlery", "spoon in", "eating"), "a fork on a plate"),
        Word("whisk", "hit", ("whisk", "beat the egg", "batter", "beaten"), "whisking"),
        Word(
            "pour",
            "hit",
            ("pour", "drizzl", "splash of", "milk", "cream in", "glug", "over the top"),
            "pouring",
        ),
        Word(
            "egg crack",
            "hit",
            ("crack an egg", "crack the egg", "cracking egg", "egg in"),
            "an egg cracking",
        ),
    )
}


# What may follow a hint: "chop" is also chopped, but "batter" isn't batteries or "sear" search.
_ENDING = r"(?:e|es|ed|s|d|y|ied|ying|[a-z]?ing|[a-z]ed)?"


def hear_text(*texts: str) -> list[str]:
    """Sound words suggested by a scene's written description (the free fallback)."""

    blob = " ".join(t.lower() for t in texts if t)
    found: list[str] = []
    for word in WORDS.values():
        if any(re.search(rf"\b{re.escape(h)}{_ENDING}\b", blob) for h in word.hints):
            found.append(word.name)
    # A bed per scene at most from text (the loudest-sounding first), plus any hits.
    beds = [w for w in found if WORDS[w].kind == "bed"]
    hits = [w for w in found if WORDS[w].kind == "hit"]
    return beds[:1] + hits[:2]


def clean_words(raw: list[str]) -> list[str]:
    """Keep only known sound words (vision and the planner may write them loosely)."""

    out: list[str] = []
    for item in raw:
        word = " ".join(re.sub(r"[^a-z ]", " ", str(item).lower()).split())
        if word in WORDS and word not in out:
            out.append(word)
        elif word and word not in out:
            guess = hear_text(word)
            for g in guess:
                if g not in out:
                    out.append(g)
    return out[:3]


def pack_sounds() -> list[dict[str, Any]]:
    """The shipped effects' details (from the pack's sounds.json)."""

    path = PACK_DIR / "sounds.json"
    if not path.exists():
        return []
    return list(json.loads(path.read_text(encoding="utf-8"))["sounds"])


def ensure_pack(bank: AssetBank, db: Database) -> int:
    """Put the shipped CC0 effects into the bank, each of them once (an update that ships more
    adds only the new ones). Returns how many were added."""

    if not (PACK_DIR / "sounds.json").exists():
        return 0
    meta = json.loads((PACK_DIR / "sounds.json").read_text(encoding="utf-8"))
    before = int(db.get_setting(PACK_SETTING) or 0)
    if before >= len(meta["sounds"]):
        return 0
    rows = db.all("SELECT provenance FROM assets WHERE provenance LIKE '%sfx-kit%'")
    have = {(row["provenance"] or {}).get("id") for row in rows}
    added = 0
    for s in meta["sounds"]:
        if s["id"] in have:
            continue
        path = PACK_DIR / f"{s['id']}.ogg"
        if not path.exists():
            continue
        words = {s["id"], *_pack_words(s)}
        bank.create(
            kind="sound",
            title=s["name"],
            file=path,
            tags={"sound": sorted(words), "style": [s["category"]]},
            rights={"source": meta["source"], "licence": meta["license"], "credit": "none needed"},
            provenance={"provider": "sfx-kit", "id": s["id"]},
            attrs={
                "role": "hit",
                "duration": s["duration"],
                "sync_at": s["sync_at"],
                "description": s["description"],
                "use_for": s["use_for"],
            },
        )
        added += 1
    db.set_setting(PACK_SETTING, len(meta["sounds"]))
    return added


def _pack_words(s: dict[str, Any]) -> set[str]:
    sid = s["id"]
    words: set[str] = set()
    for key, word in (
        ("whoosh", "whoosh"),
        ("swish", "swish"),
        ("zip-in", "zip"),
        ("pop-", "pop"),
        ("typing", "typing"),
        ("return", "key return"),
        ("message-in", "message in"),
        ("message-out", "message out"),
        ("success", "success"),
        ("shimmer", "shimmer"),
        ("vibrate", "phone buzz"),
        ("glass", "glass"),
        ("wood-touch", "knock"),
        ("paper", "paper"),
        ("card", "card"),
        ("drip", "drip"),
        ("splash", "splash"),
        ("page-turn", "page turn"),
        ("timer", "timer ding"),
        ("stopwatch", "stopwatch"),
        ("ding", "ding"),
        ("impact-light-firm", "set down"),
        ("impact-medium-firm", "set down"),
        ("impact-light-soft", "land"),
        ("impact-medium-soft", "thud"),
        ("impact-heavy", "crash"),
        ("wood-slide", "slide"),
        ("card-slide", "slide"),
        ("fabric", "rustle"),
        ("fabric-slide", "flap"),
        ("latch-light", "door"),
        ("latch-heavy", "door shut"),
        ("switch", "switch"),
        ("shutter", "camera"),
        ("box-open", "box open"),
        ("doorbell", "doorbell"),
        ("shop-bell", "shop bell"),
        ("book-close", "book shut"),
        ("props-zip", "zip up"),
        ("coin-drop", "coin"),
        ("coins-pour", "coins"),
        ("register", "till"),
        ("tap-soft", "tap"),
        ("plastic-touch", "press"),
        ("chalk", "chalk"),
        ("marker", "marker"),
        ("eraser", "rub out"),
        ("alarm", "alarm"),
        ("phone-ring", "phone ring"),
        ("applause", "applause"),
        ("popper", "party popper"),
        ("thunder", "thunder"),
        ("poof", "poof"),
        ("whoosh-slow-medium", "pass"),
        ("writing", "writing"),
    ):
        if key in sid:
            words.add(word)
    return words


class SoundShelf:
    """Finds a sound in the bank for a word, or makes one (free) and files it for reuse."""

    def __init__(self, bank: AssetBank, resolver: AssetResolver, *, ffmpeg: str = "ffmpeg") -> None:
        self.bank = bank
        self.resolver = resolver
        self.ffmpeg = ffmpeg

    def get(
        self,
        word: str,
        *,
        page_id: str | None,
        reel_id: str,
        avoid: list[str] | None = None,
        niche: str = "",
    ) -> tuple[Path | None, dict[str, Any]]:
        res = self.resolver.resolve(
            Slot(
                role=f"sound: {word}",
                kind="sound",
                tags={"sound": [word]},
                page_id=page_id,
                avoid_ids=list(avoid or []),
            ),
            seed=reel_id,
        )
        strong = res.asset_id is not None and any(
            c.asset_id == res.asset_id and c.match >= STRONG_MATCH for c in res.candidates
        )
        have = sum(
            1
            for c in res.candidates
            if c.rejected in (None, "already used in this reel") and c.match >= STRONG_MATCH
        )
        if word in foley.RECIPES and (not strong or have < VARIANTS):
            # Too few takes of this sound yet: make a new one (free) so reels vary.
            asset = self._make(word, variant=have + 1, niche=niche)
            return self.bank.file_path(asset["id"]), {
                "word": word,
                "asset_id": asset["id"],
                "decision": "create",
                "reason": f"generated take {have + 1} of '{word}' (free) and saved for reuse",
            }
        if strong and res.asset_id:
            return self.bank.file_path(res.asset_id), {
                "word": word,
                "asset_id": res.asset_id,
                "decision": "reuse",
                "reason": res.reason,
            }
        return None, {"word": word, "decision": "none", "reason": "no such sound in the bank"}

    def _make(self, word: str, *, variant: int, niche: str) -> dict[str, Any]:
        recipe = foley.RECIPES[word]
        samples = foley.make(word, f"take{variant}")
        with tempfile.TemporaryDirectory(prefix="sound-") as tmp:
            raw = foley.write_wav(samples, Path(tmp) / f"{word.replace(' ', '-')}.wav")
            return self.bank.create(
                kind="sound",
                title=f"{recipe.title} (take {variant})",
                file=raw,
                tags={
                    "sound": [word],
                    "style": [recipe.kind],
                    **({"niche": [niche]} if niche else {}),
                },
                rights={"source": "generated", "licence": "own"},
                provenance={"provider": "foley", "recipe": word, "take": variant},
                attrs={
                    "role": recipe.kind,
                    "duration": round(len(samples) / foley.SR, 3),
                    "loop": recipe.kind == "bed",
                },
            )
