"""What is heard when something pops up over a real clip.

Mahi, 1 January 2027: "If it had sound effects like the ones in the vid then Yh. These ones are some that I commonly
hear. I might add more later". A whoosh as an icon rises, keys while a source is typed, a clock ticking.

Then, on the first real reel (112): "It barely used any icons or sound effects ... the timing of the riser was trash. Not
just the timing, but the length. Did they even consider the length of the sound effects", and "surely there should be a
hook, sound effect, or multiple hook sound effects that the system chooses for that specific reel". So:
- every reel opens with one to three sounds that go with its own hook;
- each file is measured (``sound.shape``), and one that doesn't fit the time there is, is seldom picked;
- a riser is long enough to build, is heard whole, and ends on something that comes up on screen, or there is none;
- where nothing pops up for a while, what the clip shows is heard, or the cut is. Never anything that runs on.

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
from content_lab_factory.reels import pops, sound

AUDIO = (".mp3", ".wav", ".ogg", ".m4a", ".aac", ".flac")
#: A pack is a few small files: anything else isn't one.
MOST_FILES, BIGGEST = 300, 20 * 1024 * 1024
#: Loudness where it is strongest. The narrator is at about -14, and these dip a little more under words.
LEVEL = {"whoosh": -18.0, "down": -18.0, "pop": -18.0, "tap": -24.0, "typing": -21.0, "tick": -20.0, "slam": -17.0, "boom": -16.5, "impact": -16.5, "bass": -16.5, "meme": -17.0, "deep": -16.0,
         "build": -18.0, "roll": -19.0, "back": -20.0, "ahead": -20.0, "bell": -21.0}
OWN = -18.0
#: When the thing is where it belongs, after it started to move (pops.frame).
ARRIVES = {"slam": 0.13, "card": 0.0, "type": 0.06, "flip": 0.06}
LONGEST_MOVE = 0.9
#: The big moment needs something before it to build on, and something after it.
NOT_BEFORE, NOT_AFTER, BUILDS = 3.5, 1.0, 2.3
#: What builds up has to be heard building for this long, and be strongest at its end.
BUILD_LASTS, STRONGEST_AFTER = 1.0, 0.6
#: Other moments of the story with a sound of their own in one reel, and how far they keep from what pops up.
MOST, APART = 2, 1.0
#: The opening is over by then, and a cut is heard only where nothing else was for so long.
OPENING, QUIET, CLOSE = 2.2, 2.6, 1.5
#: No boing, no record scratch and no party popper in a reel about any of this.
_SERIOUS = re.compile(r"\b(?:die[ds]?|dead|death|kill\w*|murder\w*|funeral|grief|griev\w*|mourn\w*|suicid\w*|cancer|war|abus\w*|assault\w*|crash victims|disaster|earthquake|tragedy|depress\w*|goodbye|orphan\w*|genocide|refugees?|miscarriage)\b")
_MOVES = {"~type": "a source being typed", "~card": "a big word on paper", "~slam": "a name landing", "~plus": "plus signs and ticks", "~count": "numbers",
          "!build": "building up to the big moment", "!hit": "the big moment", "!back": "going back in time", "!ahead": "skipping ahead in time",
          "!open": "the opening", "!cut": "a new clip", "~flip": "a calendar page", "!stop": "hold on, wait a minute", "!door": "a door shut in the story", "!typed": "the end of a typed source"}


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


@lru_cache(maxsize=1)
def _listed() -> tuple[dict[str, tuple[tuple[str, ...], tuple[str, ...], frozenset[str]]], dict[str, frozenset[str]]]:
    """How each kind of hook may open, and what a clip shows that can be heard."""

    text = (pops.FOLDER / "sounds.txt").read_text(encoding="utf-8")
    first, second, third = (lambda m: tuple(m[2].split(", "))), (lambda m: tuple(m[3].split(", "))), (lambda m: frozenset(x for x in m[4].strip().split(", ") if x))
    opens = {m[1]: (first(m), second(m), third(m)) for m in re.finditer(r"^open (\w+) = (.+?) / (.+?) \|(.*)$", text, re.MULTILINE)}
    seen = {m[1]: frozenset(m[2].split(", ")) for m in re.finditer(r"^seen (\w+) = (.+)$", text, re.MULTILINE)}
    return opens, seen


def grave(said: str, faith: bool) -> bool:
    """Islam, or something sad or serious: nothing silly."""

    return faith or bool(_SERIOUS.search(said.casefold()))


def opening(words: Sequence[dict[str, Any]], *, calm: bool = False) -> tuple[str, float]:
    """Which kind of hook this is, and when its telling word is said."""

    hook = [w for w in words if w["at"] < 4.0 and w["sentence"] <= 1]
    told = [w for w in hook if w["at"] < OPENING and len(w["word"]) > 3] or hook
    last = told[-1]["at"] if told else 0.6
    if calm:
        return "calm", last
    for tone, (_first, _second, known) in _listed()[0].items():
        for w in hook:
            if w["word"] in known or tone == "money" and w["word"][:1] in "£$€":
                return tone, w["at"] if 0.4 <= w["at"] < OPENING else last
    return "plain", last


def _striking(number: str) -> bool:
    """Money, a share or a really big number. "Plugged in at 100" is none of them."""

    return bool(re.search(r"[£$€%]|illion", number)) or int(re.sub(r"\D", "", number.split(".")[0]) or 0) >= 1000


def moments(
    timed: Sequence[Sequence[tuple[str, float]]], seconds: Sequence[float], extras: Sequence[dict[str, Any]],
    shots: Sequence[dict[str, Any]] = (), *, calm: bool = False,
) -> list[dict[str, Any]]:  # fmt: skip
    """The moments with a sound of their own: the opening, at most one big one that is built up to, a few turns of the
    story, and what is seen in a clip or a cut where it would be quiet for long."""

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
    # Built up to only what can be seen coming up: a big word, what "here's why" is about, a striking number, or what
    # the last line is about.
    seen = [(_lands(p), p) for p in sorted(extras, key=lambda p: p["at"]) if p["kind"] not in ("name", "typed")]
    big = [(at, p) for at, p in seen if p["kind"] == "card"]
    big += [(at, p) for _first, after in found.get("build", []) for at, p in seen if after - 0.4 <= at <= after + 2.0]
    big += [(at, p) for at, p in seen if p["kind"] == "number" and _striking(p["name"])]
    big += [(at, p) for at, p in seen if at >= total - seconds[-1] - 0.3] if len(seconds) > 1 else []
    names = [p for p in extras if p["kind"] == "name"]
    for at, p in big:
        # Nothing swells up under the Prophet's name.
        if NOT_BEFORE <= at <= total - NOT_AFTER and not any(n["at"] < at and n["until"] > at - BUILDS for n in names):
            out.append({"kind": "story", "name": "build", "move": "!build", "at": at, "until": at + 0.12})
            if p["kind"] != "number" or p["name"][0] not in "£$€":  # money rings the till instead
                out.append({"kind": "story", "name": "hit", "move": "!hit", "at": at, "until": at + 1.8})
            break
    taken = [(p["at"], p["until"]) for p in [*extras, *({"at": p["at"] - BUILDS, "until": p["at"]} for p in out if p["name"] == "build")]]
    small = sorted((at, what) for what, spans in found.items() if what != "build" for at, _after in spans)
    for at, what in small:
        if len([p for p in out if p["name"] not in ("build", "hit")]) < MOST and not any(a - APART < at < b + APART for a, b in taken):
            out.append({"kind": "story", "name": what, "move": f"!{what}", "at": at, "until": at + 1.2})
            taken.append((at, at + 3.0))
    # The hook: one sound with the first picture, one on its telling word. What pops up there brings its own.
    if ws:
        tone, when = opening(ws, calm=calm)
        alone = not any(p["at"] < OPENING for p in extras)
        out.append({"kind": "open", "name": tone, "move": "!open", "at": 0.0, "until": 1.3, **({"then": round(max(0.45, when), 3)} if alone else {})})
    # Then where nothing is heard: what the clip shows, or the cut itself.
    _opens, can = _listed()
    lasts = total - 0.8
    for shot in sorted(shots, key=lambda x: x["at"]):
        at, near = shot["at"], [*(_lands(p) for p in extras), *(p["at"] for p in out), *(p["then"] for p in out if "then" in p)]
        before = max((a for a in near if a <= at + 0.05), default=0.0)
        after = min((a for a in near if a > at + 0.05), default=total)
        if at < 1.0 or at > lasts or at - before < QUIET or after - at < 0.7 or any(p["name"] == "build" and p["at"] - BUILDS < at < p["at"] for p in out):
            continue
        in_it = set(re.findall(r"[a-z]+", str(shot.get("seen") or shot.get("see") or "").casefold()))
        what = next((k for k, known in can.items() if known & in_it), "")
        out.append({"kind": "clip" if what else "cut", "name": what or "the cut", "move": "!cut", "at": at, "until": min(after, at + (1.3 if what else 0.9))})
    return out


def _lands(pop: dict[str, Any]) -> float:
    """When what pops up has arrived."""

    return pop["at"] + (0.0 if pop["kind"] == "card" else pops.LEAD)


def goes_with(title: str) -> tuple[str, ...]:
    """What a sound with this name is for: a kind from the list, or the icons its name has a word for."""

    name, more, _ = (*re.split(r" - |\(", title, maxsplit=1), "")[:3] if re.search(r" - |\(", title) else (title, "", "")
    if more and (found := goes_with(name)):  # "Pop - when a word lands": the name comes first
        return found
    words = re.findall(r"[a-z']+", title.casefold().replace("_", " "))
    said = f" {' '.join(words)} "
    for k in kinds():
        if any(f" {n} " in said or f" {n}s " in said if n[0] != "=" else said == f" {n[1:]} " for n in k.names):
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
    lasts: float = 0.0  # how long it may be heard, when that isn't for as long as the picture is up


def _wanted(pop: dict[str, Any], light: bool) -> tuple[list[_Heard], list[_Heard], list[_Heard]]:
    """How it comes in, what it is, and the small things after that."""

    def fit(*things: str) -> tuple[str, ...]:
        return tuple(dict.fromkeys(k.what for thing in things for k in kinds() if thing in k.goes_with and (light or "light" not in k.marks)))

    move, at = pop["move"], pop["at"]
    if pop["kind"] == "open":
        first, then, _known = _listed()[0][pop["name"]]
        ok = {k.what for k in kinds() if light or "light" not in k.marks}
        return [], [_Heard(tuple(x for x in first if x in ok), 0.0, True, 1.1)], [_Heard(tuple(x for x in then if x in ok), pop["then"], True, 1.0)] if "then" in pop else []
    if pop["kind"] == "clip":
        return [], [_Heard((pop["name"],), pop["at"] + 0.1)], []
    if pop["kind"] == "cut":
        return [_Heard(("whoosh", "deep", "camera"), pop["at"])], [], []
    if pop["kind"] == "story":
        return [], [_Heard(fit(move), at, True)], []
    if move == "flip":
        return [], [_Heard(fit("~flip"), at + ARRIVES[move], True)], []
    if move == "type":
        return [], [_Heard(fit("~type"), at + ARRIVES[move], True)], [_Heard(fit("!typed"), at + 0.06 + len(pop["name"]) / pops.TYPED)]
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
    said: str = "", lately: Sequence[str] = (), ffmpeg: str = "ffmpeg",
) -> list[dict[str, Any]]:  # fmt: skip
    """Which sound is heard when, out of everything that would fit there.

    What decides: what is on screen, whether the reel is a light one (``said``), what this reel has played already,
    and what the page's last reels used (``lately``, asset ids). Some moments stay silent: the one right before
    the big moment, so that it stands out, and now and then a small one. The same reel always gets the same sounds.
    """

    added: dict[str, list[dict[str, Any]]] = {}
    stored: dict[str, dict[str, Any]] = {}
    everything = bank.list(kind="sound", status="approved", limit=1000)
    for a in everything:
        made_by = a["provenance"] or {}
        if made_by.get("provider") == "sfx-kit":
            stored[made_by.get("id", "")] = a
        elif made_by.get("provider") == "upload" and a.get("page_id") in (None, page_id):
            for what in goes_with(a["title"]):
                added.setdefault(what, []).append(a)
    shapes: dict[str, tuple[float, float, float] | None] = {}

    def shape(take: dict[str, Any]) -> tuple[float, float, float] | None:
        """Measured once. None when it can't be read: then it is only its name that counts."""

        if take["id"] not in shapes:
            file = bank.file_path(take["id"])
            try:
                shapes[take["id"]] = sound.shape(sound._load(file, ffmpeg, {})) if file else None
            except Exception:  # noqa: BLE001 - one broken file must not cost the reel its sounds
                shapes[take["id"]] = None
        return shapes[take["id"]]

    def fits(what: str, take: dict[str, Any], room: float) -> float:
        """How well its length suits the time there is, 0 to 1."""

        if (got := shape(take)) is None:
            return 1.0
        begins, strongest, over = got
        lasts = over - begins
        if what in ("build", "roll"):
            rises = lasts >= BUILD_LASTS and lasts <= room and (what == "roll" or strongest - begins >= STRONGEST_AFTER * lasts)
            return 1.0 if rises else 0.0
        if what == "typing":
            return min(1.0, lasts / max(room, 0.1)) ** 2  # the keys mustn't stop before the letters do
        return min(1.0, max(room, 0.1) / max(lasts, 0.05)) ** 2

    known = {k.what: k for k in kinds()}
    light = not grave(said, faith)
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
        until = moment.lands + moment.lasts if moment.lasts else pop["until"] + 0.15
        lands, at = kind.lands if kind else "start", moment.lands
        if pop["kind"] == "open" and lands == "peak" and at < 0.5 and (got := shape(take)):
            at = min(0.5, got[1] - got[0])  # heard from its beginning, with the first picture
        if what == "typing":
            until = min(until, pop["at"] + 0.06 + len(pop["name"]) / pops.TYPED)
        elif what in ("whoosh", "down"):
            until = min(until, moment.lands + LONGEST_MOVE)
        out.append({
            "asset_id": take["id"], "title": take["title"], "what": what, "with": "opening" if pop["kind"] == "open" else pop["name"], "at": round(at, 3),
            "until": round(until, 3), "lands": lands, "level": LEVEL.get(what, OWN),
        })  # fmt: skip

    def pick(pop: dict[str, Any], moment: _Heard) -> bool:
        """One of everything that fits, mostly the best match, seldom what was just heard here or on the page."""

        ends = pop["at"] + 0.06 + len(pop["name"]) / pops.TYPED if pop["kind"] == "typed" else pop["until"] + 0.15
        room = pop["at"] - 0.3 if pop["kind"] == "story" and pop["name"] == "build" else moment.lasts or max(0.3, ends - moment.lands)
        choices = [
            (what, take, (1.0 if n == 0 else 0.55) * 0.3 ** times.get(what, 0) * 0.4 ** times.get(take["id"], 0) * (0.35 if take["id"] in lately else 1.0) * good / len(some))
            for n, what in enumerate(moment.options) if (some := sorted(takes(what), key=lambda a: a["id"])) for take in some if (good := fits(what, take, room)) > 0.02
        ]  # fmt: skip
        if choices:
            what, take, _ = rng.choices(choices, weights=[c[2] for c in choices])[0]
            play(pop, moment, what, take)
        return bool(choices)

    builds: list[tuple[float, float]] = []
    loud = 0  # in a row, without a quiet one between
    hits = [p["at"] for p in extras if p["move"] == "!hit"]
    # The big moment is picked first: nothing small is heard while it builds, and the opening doesn't use up its hit.
    for pop in sorted(extras, key=lambda p: (p["move"] not in ("!build", "!hit"), p["at"])):
        if pop["kind"] not in ("story", "card", "open") and any(abs(_lands(pop) - h) < 0.05 for h in hits):
            continue  # the hit is its sound
        comes, own, small = _wanted(pop, light)
        must = any(m.must for m in own)
        # Left out only where another was just heard: reel 113 was silent for five seconds around a scroll.
        close = any(0 <= pop["at"] - s["at"] < CLOSE for s in out)
        hushed = pop["move"] != "!build" and any(a - 0.2 < pop["at"] < b - 0.25 for a, b in builds)
        if (hushed and pop["kind"] not in ("typed", "name", "open")) or (not must and loud >= 4 and close and rng.random() < 0.5):
            loud = 0
            continue
        loud += pop["kind"] != "story"
        # Its own sound, how it comes in, or both: an icon that only ever swooshes in is soon a habit.
        has_own = any(takes(what) for m in own for what in m.options)
        how = "both" if must else rng.choices(("own", "comes", "both"), weights=(4, 2, 4))[0] if has_own else "comes"
        for moment in [*(comes if how != "own" else []), *(own if how != "comes" else [])]:
            if pick(pop, moment) and pop["move"] == "!build" and (got := shape(next(a for a in everything if a["id"] == out[-1]["asset_id"]))):
                builds.append((pop["at"] - (got[2] - got[0]), pop["at"]))
        if pop["kind"] == "open":
            for moment in small:
                pick(pop, moment)
            continue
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
        for inner, held in _unpacked(name, data):
            path = PurePosixPath(inner.replace("\\", "/"))
            if path.suffix.casefold() not in AUDIO or not held or len(held) > BIGGEST:
                out.append({"title": path.stem, "added": False, "why": "not a sound"})
                continue
            title = re.sub(r"^\d+[\s._-]+", "", path.stem).replace("_", " ").strip() or path.stem
            mark = hashlib.sha256(held).hexdigest()
            if mark in have:
                out.append({"title": title, "added": False, "why": "already here", "used_for": used_for(title)})
                continue
            file = work / f"sound-{len(out)}{path.suffix.casefold()}"
            file.write_bytes(held)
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
