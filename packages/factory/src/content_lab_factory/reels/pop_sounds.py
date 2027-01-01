"""What is heard when something pops up over a real clip.

Mahi, 1 January 2027: "If it had sound effects like the ones in the vid then Yh. These ones are some that I commonly
hear. I might add more later". In that video a sound is only heard when something extra comes up: a whoosh as an
icon rises, keys while a source is typed, a clock ticking. Nothing runs on under the words and a plain cut is silent.

Rules and the list are in assets/pops/sounds.txt. Sounds people add are known by their names alone, so adding one is
all there is to do. They live in the asset bank, not with the app's code: others made them.
"""

from __future__ import annotations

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
LEVEL = {"whoosh": -18.0, "down": -18.0, "pop": -18.0, "tap": -24.0, "typing": -21.0, "tick": -20.0, "slam": -17.0, "boom": -15.0}
OWN = -18.0
#: When the thing is where it belongs, after it started to move (pops.frame).
ARRIVES = {"slam": 0.13, "card": 0.0, "type": 0.06}
LONGEST_MOVE = 0.9
_MOVES = {"~type": "a source being typed", "~card": "a big word on paper", "~slam": "a name landing", "~plus": "plus signs and ticks", "~count": "numbers"}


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
        if "saved" in kind.marks:
            return ""
        found = tuple(dict.fromkeys(_MOVES.get(x, "icons coming in") if x[0] == "~" else x for x in kind.goes_with))
    return ", ".join(x.replace("-", " ") for x in found)


def _wanted(pop: dict[str, Any], faith: bool) -> list[tuple[tuple[str, ...], float]]:
    """What should be heard for one of them: the kinds that would do, and when it lands."""

    def allowed(*things: str) -> tuple[str, ...]:
        return tuple(k.what for thing in things for k in kinds() if thing in k.goes_with and not (faith and "worldly" in k.marks))

    move, at = pop["move"], pop["at"]
    if move in ("type", "card", "slam"):
        return [(allowed("~" + move), at + ARRIVES[move])]
    if pop["kind"] == "number":
        money = re.match(r"[£$€]", pop["name"])
        return [(allowed("money-bag") if money else allowed("~" + move), at + (0.5 if money else 0.1))]
    own = (pop["name"], *allowed(pop["name"]))
    pops_in = move in ("grow", "beat", "sprout", "spin-in")
    out = [(allowed("~" + move), at + (0.08 if pops_in else 0.2)), (own, at + (0.2 if pops_in else 0.34))]
    if pop.get("good"):
        out += [(allowed("~plus"), at + 0.5 + 0.09 * n) for n in range(3)]
    if pop["name"] == "calendar":
        out += [(allowed("~plus"), at + 0.25 + 0.11 * n) for n in range(7)]
    return out


def choose(extras: Sequence[dict[str, Any]], bank: AssetBank, *, reel_id: str, page_id: str | None = None, faith: bool = False) -> list[dict[str, Any]]:  # fmt: skip
    """Which sound is heard when. The same reel always gets the same ones."""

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
    rng, last, big = random.Random(reel_id), {}, False
    out: list[dict[str, Any]] = []
    for pop in extras:
        for options, lands in _wanted(pop, faith):
            for what in options:
                kind = known.get(what)
                takes = added.get(what) or [stored[s] for s in (kind.stored if kind else ()) if s in stored]
                if not takes or (kind and "big" in kind.marks and big):
                    continue
                big |= bool(kind and "big" in kind.marks)
                repeats = what == "tap" and last.get(what)  # a row of the same little taps is one sound
                take = last[what] if repeats else rng.choice([a for a in sorted(takes, key=lambda a: a["id"]) if a is not last.get(what)] or takes)
                last[what] = take
                until = pop["until"] + 0.15
                if what == "typing":
                    until = min(until, pop["at"] + 0.06 + len(pop["name"]) / 34)
                elif what in ("whoosh", "down"):
                    until = min(until, lands + LONGEST_MOVE)
                out.append({
                    "asset_id": take["id"], "title": take["title"], "what": what, "with": pop["name"], "at": round(lands, 3),
                    "until": round(until, 3), "lands": kind.lands if kind else "start", "level": LEVEL.get(what, OWN),
                })  # fmt: skip
                break
    return out


def heard(sounds: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """For the reel's sound record: each one once."""

    once = {s["asset_id"]: s for s in reversed(sounds)}
    return [
        {"word": s["what"], "asset_id": s["asset_id"], "decision": "reuse", "reason": f"'{s['title']}' as {s['with'].replace('-', ' ')} comes up"}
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
            mark = f"{title.casefold()}:{len(sound)}"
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
