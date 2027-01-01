"""What is heard when something pops up over a real clip.

Mahi, 1 January 2027: "If it had sound effects like the ones in the vid then Yh. These ones are some that I commonly
hear. I might add more later". In that video a sound is only heard when something extra comes up: a whoosh as an
icon rises, keys while a source is typed, a clock ticking. Nothing runs on under the words and a plain cut is silent.

"is it gonna be able to determine when is good to actually use each sound, like the riser": the sounds of the story wait
for their moment in the words. A riser ends on the reel's one big moment, or there is none.

Rules and the list are in assets/pops/sounds.txt. Sounds people add are known by their names alone, so adding one is
all there is to do. They live in the asset bank, not with the app's code: others made them.
"""

from __future__ import annotations

import hashlib
import io
import random
import re
import zipfile
from collections.abc import Iterator, Sequence
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Any, NamedTuple

from content_lab_factory.assets.bank import AssetBank
from content_lab_factory.reels import pops

AUDIO = (".mp3", ".wav", ".ogg", ".m4a", ".aac", ".flac")
#: A pack is a few small files: anything else isn't one.
MOST_FILES, BIGGEST = 300, 20 * 1024 * 1024
#: Loudness where it is strongest. The narrator is at about -14, and these dip a little more under words.
LEVEL = {"whoosh": -18.0, "down": -18.0, "pop": -18.0, "tap": -24.0, "typing": -21.0, "tick": -20.0, "slam": -17.0, "boom": -15.0, "impact": -15.0,
         "build": -21.0, "roll": -21.0, "back": -20.0, "ahead": -20.0, "bell": -21.0}
OWN = -18.0
#: When the thing is where it belongs, after it started to move (pops.frame).
ARRIVES = {"slam": 0.13, "card": 0.0, "type": 0.06}
LONGEST_MOVE = 0.9
#: The big moment needs something before it to build on, and something after it.
NOT_BEFORE, NOT_AFTER, BUILDS = 3.5, 1.5, 2.3
#: Other moments of the story with a sound of their own in one reel, and how far they keep from what pops up.
MOST, APART = 2, 1.0
#: Nothing small is heard this long before the big moment.
HUSH = 4.0
#: No boing, no record scratch and no party popper in a reel about any of this.
_SERIOUS = re.compile(r"\b(?:die[ds]?|dead|death|kill\w*|murder\w*|funeral|grief|griev\w*|mourn\w*|suicid\w*|cancer|war|abus\w*|assault\w*|crash victims|disaster|earthquake|tragedy|depress\w*|goodbye|orphan\w*|genocide|refugees?|miscarriage)\b")
_MOVES = {"~type": "a source being typed", "~card": "a big word on paper", "~slam": "a name landing", "~plus": "plus signs and ticks", "~count": "numbers",
          "!build": "building up to the big moment", "!hit": "the big moment", "!back": "going back in time", "!ahead": "skipping ahead in time",
          "!stop": "hold on, wait a minute", "!door": "a door shut in the story", "!typed": "the end of a typed source"}


class Kind(NamedTuple):
    what: str
    lands: str
    marks: frozenset[str]
    names: tuple[str, ...]
    stored: tuple[str, ...]
    goes_with: tuple[str, ...]


@lru_cache(maxsize=1)
def kinds() -> tuple[Kind, ...]:
    out = []
    for line in (pops.FOLDER / "sounds.txt").read_text(encoding="utf-8").splitlines():
        if not (m := re.match(r"^(\w+) \[(\w+)((?:, \w+)*)\] = ([^|]+)\|([^|]*)\|(.*)$", line)):
            continue
        lists = [tuple(x.strip() for x in m[n].split(",") if x.strip()) for n in (4, 5, 6)]
        out.append(Kind(m[1], m[2], frozenset(x.strip() for x in m[3].split(",") if x.strip()), *lists))
    return tuple(out)


@lru_cache(maxsize=1)
def _said() -> dict[str, list[tuple[str, ...]]]:
    lines = re.findall(r"^said (\w+) = (.+)$", (pops.FOLDER / "sounds.txt").read_text(encoding="utf-8"), re.MULTILINE)
    return {what: [tuple(x.split()) for x in said.split(", ")] for what, said in lines}


def _striking(number: str) -> bool:
    """Money, a share or a really big number. "Plugged in at 100" is none of them."""

    return bool(re.search(r"[£$€%]|illion", number)) or int(re.sub(r"\D", "", number.split(".")[0]) or 0) >= 1000


def moments(timed: Sequence[Sequence[tuple[str, float]]], seconds: Sequence[float], extras: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:  # fmt: skip
    """The moments of the story a sound goes with. At most one big one, built up to, and most reels have few or none."""

    ws, total = pops._word_list(timed, seconds), sum(seconds)
    words = [w["word"] for w in ws]
    found: dict[str, list[tuple[float, float]]] = {}  # from the first word; to the one after the last
    for n in range(len(ws)):
        for what, phrases in _said().items():
            for said in phrases:
                if tuple(words[n : n + len(said)]) == said and ws[n]["sentence"] == ws[n + len(said) - 1]["sentence"]:
                    after = ws[n + len(said)]["at"] if n + len(said) < len(ws) else total
                    found.setdefault(what, []).append((ws[n]["at"], after))
    out: list[dict[str, Any]] = []
    big = [(p["at"], p["kind"]) for p in extras if p["kind"] == "card"]
    big += [(after, "said") for _first, after in found.get("build", [])]
    big += [(p["at"] + pops.LEAD, "money" if p["name"][0] in "£$€" else "number") for p in extras if p["kind"] == "number" and _striking(p["name"])]
    # Where the story turns to what it was all for: "So cold water, a good pinch of salt".
    late = max(1, len(seconds) - 2)
    big += [(w["at"], "said") for k, w in enumerate(ws) if w["word"] == "so" and w["line"] >= late and (k == 0 or ws[k - 1]["line"] != w["line"])]
    names = [p for p in extras if p["kind"] == "name"]
    for at, why in big:
        # Nothing swells up under the Prophet's name.
        if NOT_BEFORE <= at <= total - NOT_AFTER and not any(p["at"] < at and p["until"] > at - BUILDS for p in names):
            out.append({"kind": "story", "name": "build", "move": "!build", "at": at, "until": at + 0.12})
            if why in ("card", "number"):  # money rings the till instead, and an answer is for listening to
                out.append({"kind": "story", "name": "hit", "move": "!hit", "at": at, "until": at + 2.0})
            break
    taken = [(p["at"], p["until"]) for p in [*extras, *({"at": p["at"] - BUILDS, "until": p["at"]} for p in out if p["name"] == "build")]]
    small = sorted((at, what) for what, spans in found.items() if what != "build" for at, _after in spans)
    for at, what in small:
        if len([p for p in out if p["name"] not in ("build", "hit")]) < MOST and not any(a - APART < at < b + APART for a, b in taken):
            out.append({"kind": "story", "name": what, "move": f"!{what}", "at": at, "until": at + 1.2})
            taken.append((at, at + 3.0))
    return out


def goes_with(title: str) -> tuple[str, ...]:
    """What a sound with this name is for: a kind from the list, or the icons its name has a word for."""

    name, _, more = title.partition(" - ")  # "Pop - when a word lands": the name comes first
    if more and (found := goes_with(name)):
        return found
    words = re.findall(r"[a-z']+", title.casefold().replace("_", " "))
    said = f" {' '.join(words)} "
    for k in kinds():
        if any(f" {name} " in said or f" {name}s " in said for name in k.names):
            return (k.what,)
    icons: list[str] = []
    for n in range(len(words)):
        if (got := pops._found(words, n)) and (icon := got[1][0]) not in icons:
            icons.append(icon)
    return tuple(icons)


def used_for(title: str) -> str:
    """The same for a person to read; nothing when no picture calls for it."""

    found = goes_with(title)
    kind = next((k for k in kinds() if found == (k.what,)), None)
    if kind:
        found = tuple(dict.fromkeys(_MOVES.get(x, "icons coming in") if x[0] in "~!" else x for x in kind.goes_with))
    return ", ".join(x.replace("-", " ") for x in found)


class _Heard(NamedTuple):
    """One thing that could be heard: the kinds that would do, when it lands, and whether it may be left out."""

    options: tuple[str, ...]
    lands: float
    must: bool = False


def _wanted(pop: dict[str, Any], light: bool) -> tuple[list[_Heard], list[_Heard], list[_Heard]]:
    """How it comes in, what it is, and the small things after that."""

    def fit(*things: str) -> tuple[str, ...]:
        return tuple(dict.fromkeys(k.what for thing in things for k in kinds() if thing in k.goes_with and (light or "light" not in k.marks)))

    move, at = pop["move"], pop["at"]
    if pop["kind"] == "story":
        return [], [_Heard(fit(move), at, True)], []
    if move == "type":
        return [], [_Heard(fit("~type"), at + ARRIVES[move], True)], [_Heard(fit("!typed"), at + 0.06 + len(pop["name"]) / 34)]
    if move in ("card", "slam"):
        return [], [_Heard(fit("~" + move), at + ARRIVES[move], True)], []
    if pop["kind"] == "number":
        money = re.match(r"[£$€]", pop["name"])
        return [], [_Heard(fit("money-bag") if money else fit("~count"), at + (0.5 if money else 0.1), True)], []
    pops_in = move in ("grow", "beat", "sprout", "spin-in")
    small = [_Heard(fit("~plus"), at + 0.5 + 0.09 * n) for n in range(3)] if pop.get("good") else []
    if pop["name"] == "calendar":
        small = [_Heard(fit("~plus"), at + 0.25 + 0.11 * n) for n in range(7)]
    comes = _Heard(fit("~" + move), at + (0.08 if pops_in else 0.2))
    return [comes], [_Heard((pop["name"], *fit(pop["name"])), at + (0.2 if pops_in else 0.34))], small


def choose(
    extras: Sequence[dict[str, Any]], bank: AssetBank, *, reel_id: str, page_id: str | None = None, faith: bool = False,
    said: str = "", lately: Sequence[str] = (),
) -> list[dict[str, Any]]:  # fmt: skip
    """Which sound is heard when, out of everything that would fit there.

    What decides: what is on screen, whether the reel is a light one (``said``), what this reel has played already,
    and what the page's last reels used (``lately``, asset ids). Some moments stay silent: the one right before
    the big moment, so that it stands out, and now and then a small one. The same reel always gets the same sounds.
    """

    added: dict[str, list[dict[str, Any]]] = {}
    stored: dict[str, dict[str, Any]] = {}
    for a in bank.list(kind="sound", status="approved", limit=1000):
        made_by = a["provenance"] or {}
        if made_by.get("provider") == "sfx-kit":
            stored[made_by.get("id", "")] = a
        elif made_by.get("provider") == "upload" and a.get("page_id") in (None, page_id):
            for what in goes_with(a["title"]):
                added.setdefault(what, []).append(a)
    known = {k.what: k for k in kinds()}
    light = not faith and not _SERIOUS.search(said.casefold())
    rng = random.Random(reel_id)
    times: dict[str, int] = {}  # how often a kind, or one sound, was heard in this reel
    out: list[dict[str, Any]] = []

    def takes(what: str) -> list[dict[str, Any]]:
        kind = known.get(what)
        if kind and "big" in kind.marks and times.get("big"):
            return []
        return added.get(what) or [stored[s] for s in (kind.stored if kind else ()) if s in stored]

    def play(pop: dict[str, Any], moment: _Heard, what: str, take: dict[str, Any]) -> None:
        kind = known.get(what)
        for key in (what, take["id"], *(("big",) if kind and "big" in kind.marks else ())):
            times[key] = times.get(key, 0) + 1
        until = pop["until"] + 0.15
        if what == "typing":
            until = min(until, pop["at"] + 0.06 + len(pop["name"]) / 34)
        elif what in ("whoosh", "down"):
            until = min(until, moment.lands + LONGEST_MOVE)
        out.append({
            "asset_id": take["id"], "title": take["title"], "what": what, "with": pop["name"], "at": round(moment.lands, 3),
            "until": round(until, 3), "lands": kind.lands if kind else "start", "level": LEVEL.get(what, OWN),
        })  # fmt: skip

    def pick(pop: dict[str, Any], moment: _Heard) -> bool:
        """One of everything that fits, mostly the best match, seldom what was just heard here or on the page."""

        choices = [
            (what, take, (1.0 if n == 0 else 0.55) * 0.3 ** times.get(what, 0) * 0.4 ** times.get(take["id"], 0) * (0.35 if take["id"] in lately else 1.0) / len(some))
            for n, what in enumerate(moment.options) if (some := sorted(takes(what), key=lambda a: a["id"])) for take in some
        ]  # fmt: skip
        if choices:
            what, take, _ = rng.choices(choices, weights=[c[2] for c in choices])[0]
            play(pop, moment, what, take)
        return bool(choices)

    builds = [p["at"] for p in extras if p["kind"] == "story" and p["name"] == "build"]
    loud = 0  # in a row, without a quiet one between
    for pop in sorted(extras, key=lambda p: p["at"]):
        comes, own, small = _wanted(pop, light)
        must = any(m.must for m in own)
        hushed = any(pop["at"] < b < pop["at"] + HUSH for b in builds)
        if not must and (hushed or (loud >= 2 and rng.random() < 0.5)):
            loud = 0
            continue
        loud += pop["kind"] != "story"
        # Its own sound, how it comes in, or both: an icon that only ever swooshes in is soon a habit.
        has_own = any(takes(what) for m in own for what in m.options)
        how = "both" if must else rng.choices(("own", "comes", "both"), weights=(4, 2, 4))[0] if has_own else "comes"
        for moment in [*(comes if how != "own" else []), *(own if how != "comes" else [])]:
            pick(pop, moment)
        row = next(((what, t) for m in small for what in m.options if (t := takes(what))), None)
        if row and (must or len(small) > 1):
            one = rng.choice(row[1])  # a row of little taps is one sound again and again
            for moment in small:
                play(pop, moment, row[0], one)
    return sorted(out, key=lambda s: s["at"])


def heard(sounds: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """For the reel's sound record: each one once."""

    once = {s["asset_id"]: s for s in reversed(sounds)}
    return [
        {"word": s["what"], "asset_id": s["asset_id"], "decision": "reuse", "reason": f"'{s['title']}' at {s['at']:.1f} s: {s['with'].replace('-', ' ')}"}
        for s in reversed(once.values())
    ]


# ---- adding more ----------------------------------------------------------------------------------


def _unpacked(name: str, data: bytes) -> Iterator[tuple[str, bytes]]:
    """The sounds in a file people add: itself, or what a zip holds. Names are only ever read, never used as a path."""

    if not name.casefold().endswith(".zip"):
        yield name, data
        return
    with zipfile.ZipFile(io.BytesIO(data)) as pack:
        inside = [i for i in pack.infolist() if not i.is_dir() and "__MACOSX" not in i.filename]
        for info in inside[:MOST_FILES]:
            if info.filename.casefold().endswith(AUDIO) and info.file_size <= BIGGEST:
                yield info.filename, pack.read(info)


def add(bank: AssetBank, files: Sequence[tuple[str, bytes]], work: Path) -> list[dict[str, Any]]:
    """Put sounds in the bank. Says for each what it will be heard with, and leaves out ones it already has."""

    have = {(a["provenance"] or {}).get("same_as") for a in bank.list(kind="sound", limit=1000)}
    out: list[dict[str, Any]] = []
    for name, data in files:
        for inner, sound in _unpacked(name, data):
            path = PurePosixPath(inner.replace("\\", "/"))
            if path.suffix.casefold() not in AUDIO or not sound or len(sound) > BIGGEST:
                out.append({"title": path.stem, "added": False, "why": "not a sound"})
                continue
            title = re.sub(r"^\d+[\s._-]+", "", path.stem).replace("_", " ").strip() or path.stem
            mark = hashlib.sha256(sound).hexdigest()
            if mark in have:
                out.append({"title": title, "added": False, "why": "already here", "used_for": used_for(title)})
                continue
            file = work / f"sound-{len(out)}{path.suffix.casefold()}"
            file.write_bytes(sound)
            try:
                asset = bank.create(
                    kind="sound", title=title, file=file, tags={}, rights={"source": "uploaded"}, status="approved",
                    provenance={"provider": "upload", "filename": path.name, "same_as": mark},
                )  # fmt: skip
            except ValueError as exc:
                out.append({"title": title, "added": False, "why": str(exc)})
                continue
            have.add(mark)
            out.append({"title": title, "added": True, "id": asset["id"], "used_for": used_for(title)})
    return out
