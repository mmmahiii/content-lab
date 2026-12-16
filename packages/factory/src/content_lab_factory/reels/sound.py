"""The sound director: hears each scene, decides music or no music, and mixes the reel.

1. **Hear** what is on screen. Each picture is looked at once by Claude (a fraction of a
   penny; the answer is remembered on the picture, so a reused picture costs nothing) and
   described in sound words from :data:`content_lab_factory.sounds.WORDS`: a pan of onions
   is ``sizzle``, a board of herbs is ``chop``, a plated dish is ``clink``. Without a key,
   the planner's own sound words or the scene's written description are used.
2. **Decide** the reel's sound. Every reel is scored, not templated: how much of it has
   real sound to carry it, what the text does (chat bubbles ping, notes type), how cuts
   come in (a whip pan gets a soft whoosh). Then a choice is made with a little chance in it,
   seeded by the reel, among the moves that fit:

   * *ASMR*: no music at all, the cooking is the soundtrack, over very quiet room air;
   * *music with the kitchen underneath*: a quiet track, real sounds poking through, the
     music dipping a little whenever something lands;
   * *cold open*: the first shot plays with only its real sound, the music enters on cut 2;
   * *drop*: the music falls away just before the payoff (the crunch, the plate) and comes
     back after it;
   * *button*: the music stops dead on the last hit.

3. **Mix** it: sounds are placed on the timeline (beds a touch before their cut, so the
   next scene's sound leads the picture as in film), chops fall in a rhythm on the music's
   beat, everything is levelled and the whole reel is brought to Instagram loudness.

Every decision is written into the reel's recipe in plain words, so a reel can always say
why it sounds the way it does.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel, Field

from content_lab_factory.providers.llm import ClaudeWriter, WriterUnavailable
from content_lab_factory.render.captions import Caption, _is_mine
from content_lab_factory.render.edit import Cut
from content_lab_factory.render.motion import is_animated
from content_lab_factory.render.music import style_for
from content_lab_factory.sounds import WORDS, SoundShelf, clean_words, hear_text
from content_lab_factory.spend import SpendBlocked

SR = 48_000
TARGET_LUFS = -14.0  # Instagram/TikTok playback loudness

# ---- 1. hearing ------------------------------------------------------------------------


class PictureSounds(BaseModel):
    sounds: list[str] = Field(
        description="0-3 sound words for this picture, from the allowed list only; [] if silent"
    )


class Heard(BaseModel):
    pictures: list[PictureSounds] = Field(description="One entry per picture, in order")


LISTEN_SYSTEM = (
    "You are a sound designer for short vertical videos. For each picture, imagine it is a "
    "moment of real video and list what you would HEAR, using only these words: "
    + ", ".join(f"'{w.name}' ({w.label})" for w in WORDS.values())
    + ". Only sounds that clearly fit what is happening in the picture: a finished plate on a "
    "table is 'clink' at most; a pan with food cooking is 'sizzle'; a knife on a board with "
    "food is 'chop'; a figure on a cliff at sunset is 'wind'; a skyline at night is 'city' "
    "or 'night'; a comic panel or open book can be 'page turn'. Give [] for a still scene "
    "with nothing making a sound."
)


def hear(
    beats: list[dict[str, Any]],
    *,
    writer: ClaudeWriter | None,
    bank: Any,
    reel_id: str,
    work: Path,
) -> list[tuple[list[str], str]]:
    """Sound words per beat, and how they were found (looked at / remembered / planned / read).

    ``beats``: one dict per beat with ``asset_id`` (the picture's bank id or None), ``image``
    (PIL image), ``planned`` (planner's sound words) and ``text`` (its written description).
    """

    out: list[tuple[list[str], str] | None] = [None] * len(beats)
    ask: list[int] = []
    seen: dict[str, int] = {}
    for i, b in enumerate(beats):
        aid = b.get("asset_id")
        if aid:
            cached = (bank.require(aid)["attrs"] or {}).get("hears")
            if isinstance(cached, list):
                out[i] = (clean_words(cached), "remembered")
                continue
            if aid in seen:
                continue
            seen[aid] = i
        ask.append(i)
    if ask and writer is not None and writer.enabled:
        pictures: list[Path] = []
        for n, i in enumerate(ask):
            p = work / f"listen-{n}.jpg"
            beats[i]["image"].convert("RGB").resize((384, 683)).save(p, "JPEG", quality=80)
            pictures.append(p)
        try:
            answer = writer.structured(
                purpose="hear_scenes",
                system=LISTEN_SYSTEM,
                prompt=f"{len(pictures)} pictures. One entry each, in order.",
                output=Heard,
                images=pictures,
                subject=reel_id,
                max_tokens=600 + 120 * len(pictures),
                effort="low",
                estimate_input_tokens=400,
            )
            for n, i in enumerate(ask):
                if n >= len(answer.pictures):
                    break
                words = clean_words(answer.pictures[n].sounds)
                out[i] = (words, "looked at")
                aid = beats[i].get("asset_id")
                if aid:
                    attrs = dict(bank.require(aid)["attrs"] or {})
                    bank.update(aid, attrs={**attrs, "hears": words})
        except (WriterUnavailable, SpendBlocked):
            pass
        except Exception:  # noqa: BLE001, S110 - an odd answer falls back to the plan's words
            pass
    for i, b in enumerate(beats):
        aid = b.get("asset_id")
        if out[i] is None and aid in seen and out[seen[aid]] is not None:
            # The same picture again in a later beat: what that beat says is happening wins
            # (the plan wrote it for this moment), else what the picture sounds like.
            own = clean_words(b.get("planned") or [])
            out[i] = (own, "planned") if own else out[seen[aid]]
        if out[i] is None:
            planned = clean_words(b.get("planned") or [])
            out[i] = (planned, "planned") if planned else (hear_text(b.get("text", "")), "read")
    return [o for o in out if o is not None]


# ---- 2. deciding -----------------------------------------------------------------------


@dataclass
class Layer:
    word: str
    start: float
    gain_db: float
    end: float | None = None  # beds only
    fade_in: float = 0.12
    fade_out: float = 0.2
    rate: float = 1.0  # playback speed (hits; nudges pitch so repeats differ)
    duck: float = 0.0  # how far music dips under it, dB


@dataclass
class Design:
    mode: str  # asmr | music_and_sounds | music | silent
    style: str = ""
    music_db: float = -3.0
    music_in: float = 0.0
    drops: list[tuple[float, float]] = field(default_factory=list)
    button: float | None = None
    room_db: float | None = None
    layers: list[Layer] = field(default_factory=list)
    why: list[str] = field(default_factory=list)


# Moods that suit cooking reels, and their near neighbours for variety.
_NEIGHBOURS = {
    "playful": ["playful", "playful", "lofi"],
    "lofi": ["lofi", "lofi", "soft", "playful"],
    "dreamy": ["lofi", "soft"],  # dreamy pads read as eerie under food: never on food
    "soft": ["soft", "lofi"],
    "cinematic": ["cinematic", "soft"],
}
# One-shots are peak-levelled; these bring each to a natural level against the beds.
_HIT_TRIM = {"clink": -9.0, "cutlery": -11.0, "crunch": -3.0, "egg crack": -6.0, "page turn": -7.0}
_NO_MUSIC_WORDS = ("no music", "asmr", "no track", "silent", "natural sound")


def choose_style(template: Any, plan_mood: str, reel_id: str) -> str:
    """The music style, chosen before the edit (the cuts follow its beat)."""

    base = template.sound.style or style_for(plan_mood or template.sound.mood)
    rng = random.Random(f"style|{reel_id}")
    options = _NEIGHBOURS.get(base, [base])
    if template.niche != "cooking" and base == "dreamy":
        options = ["dreamy", "soft"]
    return rng.choice(options)


def _ambience_for(template: Any, rng: random.Random) -> str:
    """A gentle outdoor bed that fits a drawn template's mood (night, morning or open air)."""
    text = " ".join(
        str(getattr(template, k, "") or "") for k in ("reel_type", "visual_style", "summary")
    ).lower()
    if any(w in text for w in ("night", "moon", "star", "dream", "sleep", "cosmic", "space")):
        return "night"
    if any(w in text for w in ("morning", "sunrise", "garden", "spring", "forest", "calm")):
        return "birds"
    if any(w in text for w in ("ocean", "sea", "beach", "wave")):
        return "waves"
    if any(w in text for w in ("city", "hustle", "office", "skyline", "street")):
        return "city"
    return rng.choice(["wind", "wind", "birds"])


def design(
    *,
    template: Any,
    plan_mood: str,
    heard: list[list[str]],
    beat_spans: list[tuple[float, float]],
    beat_roles: list[str],
    cuts: list[Cut],
    cut_starts: list[float],
    captions: list[Caption],
    style: str,
    beat: float,
    reel_id: str,
    music_available: bool = True,
    beat_peaks: list[list[float]] | None = None,
) -> Design:
    """``music_available``: a track from the bank fits. Without one there is no music at all
    (the computer-made music was judged not good enough to use)."""

    rng = random.Random(f"sound|{reel_id}")
    total = sum(c.duration for c in cuts)
    mode_spec = template.sound.mode
    if mode_spec == "none":
        return Design(mode="silent", why=["The template asks for no sound at all."])

    covered = sum((e - s) for (s, e), words in zip(beat_spans, heard, strict=True) if words) / max(
        total, 0.1
    )
    look = template.text.look
    text_led = look in ("chat", "note")
    wants_none = any(w in (plan_mood or "").lower() for w in _NO_MUSIC_WORDS)
    why: list[str] = []
    heard_desc = "; ".join(
        f"{role}: {', '.join(w) if w else 'quiet'}"
        for role, w in zip(beat_roles, heard, strict=True)
    )
    why.append(f"Heard on screen: {heard_desc}.")

    # -- music or not --
    if not music_available:
        mode = "asmr"
        why.append(
            "No music: only tracks added to the bank are used, and none fits this reel. "
            "The real sounds carry it."
        )
    elif mode_spec == "auto" and covered >= 0.5 and not text_led:
        r = rng.random()
        if wants_none or r < 0.45:
            mode = "asmr"
            why.append(
                f"{covered:.0%} of the reel has real cooking sound, so the cooking IS the "
                "soundtrack: no music."
            )
        else:
            mode = "music_and_sounds"
            why.append(
                f"{covered:.0%} of the reel has real cooking sound: a quiet track with the "
                "kitchen sounds poking through."
            )
    elif mode_spec == "auto" and wants_none and covered > 0.2:
        mode = "asmr"
        why.append("The plan asked for natural sound only.")
    else:
        mode = "music_and_sounds" if covered > 0 else "music"
        why.append(
            "Text-led reel: a soft track carries it, with the phone's own sounds on top."
            if text_led
            else (
                "Some real sound on screen: music with the sounds underneath."
                if covered > 0
                else "Nothing on screen makes much sound, so music carries it."
            )
        )
    d = Design(mode=mode, style=style if mode != "asmr" else "", why=why)

    # -- levels --
    if mode == "asmr":
        bed_db, hit_db = 0.0, 0.0
        d.room_db = -15.0
    elif mode == "music_and_sounds":
        bed_db, hit_db = -8.0, -3.0
        d.music_db = -4.0 if not text_led else -2.0
    else:
        bed_db, hit_db = -10.0, -5.0
        d.music_db = -1.0

    # -- real sounds, scene by scene --
    # A quiet shot between cooking shots keeps the pan going off-camera, softly.
    heard = [list(w) for w in heard]
    carried: list[str | None] = [None] * len(heard)
    for i, words in enumerate(heard):
        if any(WORDS[w].kind == "bed" for w in words):
            continue
        near = [j for j in (i - 1, i + 1) if 0 <= j < len(heard)]
        for j in near:
            beds = [w for w in heard[j] if WORDS[w].kind == "bed"]
            if beds:
                carried[i] = beds[0]
                break
    pace = beat if mode != "asmr" else 0.5
    chop_feel = rng.choice(["steady", "gallop", "rush"])
    peaks_by_beat = beat_peaks or [[] for _ in beat_spans]
    synced = False
    on_cut = False
    for (s, e), words, carry, moves in zip(beat_spans, heard, carried, peaks_by_beat, strict=True):
        length = e - s
        if carry:
            d.layers.append(Layer(carry, max(0.0, s - 0.12), bed_db - 9, end=min(total, e + 0.08)))
        for word in words:
            kind = WORDS[word].kind
            if kind == "bed":
                # The next scene's sound leads its picture by a hair, like film.
                d.layers.append(Layer(word, max(0.0, s - 0.12), bed_db, end=min(total, e + 0.08)))
            elif word == "chop" and len(moves) >= 2:
                # Real footage: the knife lands where the picture moves.
                synced = True
                for at in moves:
                    g = hit_db - 5 - rng.uniform(0, 3)
                    d.layers.append(Layer("chop", at, g, rate=rng.uniform(0.93, 1.08)))
            elif word == "chop":
                d.layers += _chops(s + 0.1, e - 0.15, pace, chop_feel, hit_db - 5, rng)
            elif word in ("pour", "whisk"):
                d.layers.append(Layer(word, s + 0.1, hit_db - 1, end=min(e - 0.05, s + 2.0)))
            else:
                # Footage: the first visible movement. A still: the punch-in to a closer
                # framing inside the beat is the moment the eye lands, so the hit goes there.
                inner = [c for c in cut_starts if s + 0.2 < c < e - 0.25]
                if moves:
                    at = moves[0]
                    synced = True
                elif inner:
                    at = inner[0]
                    on_cut = True
                else:
                    at = s + min(0.25, length / 3)
                g = hit_db + _HIT_TRIM.get(word, 0.0)
                d.layers.append(Layer(word, at, g, rate=rng.uniform(0.94, 1.06), duck=5.0))
                if word in ("crunch", "cutlery") and length > 1.6 and rng.random() < 0.6:
                    d.layers.append(
                        Layer(
                            word,
                            at + rng.uniform(0.7, 1.1),
                            g - 3,
                            rate=rng.uniform(0.9, 1.1),
                            duck=4.0,
                        )
                    )
    if synced:
        why.append("On real footage, hits land where the picture moves (the knife, the plate).")
    if on_cut:
        why.append("On stills, each hit lands on the cut in to a closer shot.")
    if chop_feel != "steady" and any("chop" in w for w in heard):
        why.append(f"Chopping played as a {chop_feel} rhythm on the beat.")

    # -- a drawn world with nothing making noise still gets an air of its own --
    quiet_world = not any(WORDS[w].kind == "bed" for words in heard for w in words)
    if mode == "asmr" and not text_led and quiet_world and is_animated(template):
        air = _ambience_for(template, rng)
        d.layers.append(Layer(air, 0.0, -7.0, end=total, fade_in=0.8, fade_out=1.0))
        why.append(f"A drawn scene with nothing making noise: soft {WORDS[air].label} under it.")

    # -- the edit: transitions and text --
    # Comic pages turn a page on each new beat, like flipping to the next panel.
    turns: set[float] = set()
    if str(getattr(template, "niche", "") or "").lower() == "comics":
        for start, _end in beat_spans[1:]:
            d.layers.append(Layer("page turn", start - 0.25, -12.0))
            turns.add(round(start, 2))
        if turns:
            why.append("A page turns on each new panel.")
    for cut, at in zip(cuts, cut_starts, strict=True):
        if at <= 0 or round(at, 2) in turns:
            continue
        gain = -13.0 if mode != "asmr" else -17.0
        if cut.transition == "whip":
            d.layers.append(Layer("whoosh", at - 0.1, gain))
        elif cut.transition == "punch" and mode != "asmr" and rng.random() < 0.6:
            d.layers.append(Layer("swish", at - 0.05, gain - 2))
        elif cut.transition == "flash" and mode != "asmr":
            d.layers.append(Layer("shimmer-short-soft", at - 0.05, gain - 1))
    pops = 0
    for j, cap in enumerate(captions):
        if look == "chat":
            mine = _is_mine(cap.who)
            d.layers.append(
                Layer("message out" if mine else "message in", cap.start + 0.05, -9.0, duck=3.0)
            )
        elif look == "note" and cap.motion == "type":
            dur = min((cap.end - cap.start) * 0.6, max(len(cap.text) / 24, 0.4))
            d.layers.append(Layer("typing", cap.start + 0.2, -12.0, end=cap.start + 0.2 + dur))
        elif j > 0 and cap.motion == "pop" and mode != "asmr" and rng.random() < 0.5 and pops < 3:
            d.layers.append(Layer("pop", cap.start, -15.0))
            pops += 1
    if look == "chat":
        why.append("Each text bubble gets a message ping.")
    elif look == "note":
        why.append("Typing sounds while the note types itself.")

    # -- creative moves with music --
    if d.mode in ("music_and_sounds", "music"):
        if heard and heard[0] and len(beat_spans) > 1 and rng.random() < 0.4:
            d.music_in = beat_spans[1][0]
            d.layers.append(Layer("whoosh-medium-soft", d.music_in - 0.3, -14.0))
            why.append(
                "Cold open: the first shot plays with only its own sound; music enters on cut 2."
            )
        payoff = _payoff_hit(d.layers, beat_spans, beat_roles)
        if payoff is not None and rng.random() < 0.5:
            d.drops.append((payoff - 0.15, payoff + 0.9))
            why.append("The music drops out for the payoff so you hear it land.")
        last_hit = max(
            (lay.start for lay in d.layers if lay.word in ("clink", "crunch") and lay.end is None),
            default=None,
        )
        if last_hit is not None and last_hit > total - 1.6 and rng.random() < 0.35:
            d.button = last_hit
            why.append("The music stops dead on the last hit.")
        why.append("Music: a track from the bank, kept under the real sounds.")
    elif d.mode == "asmr":
        why.append("Very quiet room air under everything so gaps never sound dead.")
    return d


def _chops(
    start: float, end: float, pace: float, feel: str, gain: float, rng: random.Random
) -> list[Layer]:
    out: list[Layer] = []
    step = pace / 2
    t = start
    k = 0
    while t < end:
        g = gain - rng.uniform(0, 3.5) - (2.5 if k % 2 else 0)
        out.append(Layer("chop", t + rng.uniform(-0.012, 0.012), g, rate=rng.uniform(0.93, 1.08)))
        if feel == "gallop":
            t += step / 2 if k % 3 == 1 else step
        elif feel == "rush":
            t += step * max(0.45, 1 - 0.08 * k)
        else:
            t += step
        # A breath now and then, like a real cook repositioning.
        if rng.random() < 0.12:
            t += step
        k += 1
    return out


def _payoff_hit(
    layers: list[Layer], spans: list[tuple[float, float]], roles: list[str]
) -> float | None:
    key = ("payoff", "reveal", "result", "final", "plate", "verdict", "after", "end")
    for (s, e), role in reversed(list(zip(spans, roles, strict=True))):
        if any(k in role.lower() for k in key):
            hits = [
                lay.start
                for lay in layers
                if lay.end is None
                and lay.word in ("crunch", "clink", "cutlery")
                and s <= lay.start < e
            ]
            if hits:
                return hits[0]
    return None


# ---- 3. mixing -------------------------------------------------------------------------


def _load(path: Path, ffmpeg: str, cache: dict[str, np.ndarray]) -> np.ndarray:
    key = str(path)
    if key not in cache:
        raw = subprocess.run(
            [
                ffmpeg,
                "-v",
                "error",
                "-i",
                str(path),
                "-f",
                "f32le",
                "-ac",
                "2",
                "-ar",
                str(SR),
                "-",
            ],
            check=True,
            capture_output=True,
            timeout=120,
        ).stdout
        cache[key] = np.frombuffer(raw, dtype="<f4").reshape(-1, 2).astype(np.float64)
    return cache[key]


def _rate(x: np.ndarray, rate: float) -> np.ndarray:
    if abs(rate - 1) < 1e-3:
        return x
    n = int(len(x) / rate)
    idx = np.arange(n) * rate
    return np.stack([np.interp(idx, np.arange(len(x)), x[:, c]) for c in range(2)], axis=1)


def _fit_bed(x: np.ndarray, n: int, offset: int) -> np.ndarray:
    if len(x) == 0:
        return np.zeros((n, 2))
    reps = math.ceil((n + offset) / len(x)) + 1
    return np.tile(x, (reps, 1))[offset : offset + n]


def _db(v: float) -> float:
    return 10 ** (v / 20)


def mix(
    d: Design,
    *,
    total: float,
    shelf: SoundShelf,
    music: Path | None,
    out: Path,
    page_id: str | None,
    reel_id: str,
    niche: str = "",
    ffmpeg: str = "ffmpeg",
) -> tuple[Path | None, list[dict[str, Any]]]:
    """Render the design to a levelled WAV. Returns it and the sounds used (for the record)."""

    if d.mode == "silent":
        return None, []
    n = int(total * SR)
    buf = np.zeros((n, 2))
    duck = np.zeros(n)  # dB the music dips, per sample
    cache: dict[str, np.ndarray] = {}
    used: list[dict[str, Any]] = []
    picked: dict[str, list[tuple[Path, dict[str, Any]]]] = {}
    seed = int(hashlib.sha256(reel_id.encode()).hexdigest(), 16) % 2**32
    rng = np.random.default_rng(seed)

    def sound_for(word: str, k: int) -> Path | None:
        # Up to 3 different takes per word in one reel (chops rotate through them).
        takes = picked.setdefault(word, [])
        if len(takes) < (3 if WORDS.get(word) and WORDS[word].kind == "hit" else 1):
            path, rec = shelf.get(
                word,
                page_id=page_id,
                reel_id=reel_id,
                avoid=[r["asset_id"] for _p, r in takes if r.get("asset_id")],
                niche=niche,
            )
            if path is not None:
                takes.append((path, rec))
                used.append(rec)
            elif not takes:
                return None
        return takes[k % len(takes)][0] if takes else None

    counts: dict[str, int] = {}
    layers = list(d.layers)
    if d.room_db is not None:
        layers.append(Layer("room", 0.0, d.room_db, end=total, fade_in=0.3, fade_out=0.6))
    for lay in layers:
        k = counts.get(lay.word, 0)
        counts[lay.word] = k + 1
        path = sound_for(lay.word, k)
        if path is None:
            continue
        x = _load(path, ffmpeg, cache)
        start = max(0, int(lay.start * SR))
        if start >= n:
            continue
        if lay.end is not None:
            length = max(int((lay.end - lay.start) * SR), 1)
            length = min(length, n - start)
            seg = _fit_bed(x, length, int(rng.integers(0, max(len(x) - 1, 1))))
            fi = min(int(lay.fade_in * SR), length // 2)
            fo = min(int(lay.fade_out * SR), length // 2)
            env = np.ones(length)
            if fi:
                env[:fi] = np.linspace(0, 1, fi) ** 1.5
            if fo:
                env[-fo:] = np.linspace(1, 0, fo) ** 1.5
            seg = seg * env[:, None]
        else:
            seg = _rate(x, lay.rate)
            seg = seg[: n - start]
        buf[start : start + len(seg)] += seg * _db(lay.gain_db)
        if lay.duck:
            a, b = start, min(n, start + int(0.45 * SR))
            duck[a:b] = np.maximum(duck[a:b], lay.duck)

    if music is not None and d.mode in ("music_and_sounds", "music"):
        m = _load(music, ffmpeg, cache)
        if len(m) < n:
            m = np.vstack([m, np.zeros((n - len(m), 2))])
        m = m[:n].copy()
        gain = np.full(n, d.music_db)
        if d.music_in > 0:
            i = int(d.music_in * SR)
            ramp = min(int(0.35 * SR), n - i)
            gain[:i] = -80
            gain[i : i + ramp] = np.linspace(-30, d.music_db, ramp)
            # Music starts from its own beginning when it enters, not mid-phrase.
            m[i:] = m[: n - i]
        for a, b in d.drops:
            ia, ib = int(a * SR), min(n, int(b * SR))
            if ia >= n:
                continue
            fall = min(int(0.08 * SR), ib - ia)
            rise = min(int(0.5 * SR), n - ib)
            gain[ia : ia + fall] = np.minimum(
                gain[ia : ia + fall], np.linspace(d.music_db, -22, fall)
            )
            gain[ia + fall : ib] = -22
            if rise > 0:
                gain[ib : ib + rise] = np.linspace(-22, d.music_db, rise)
        if d.button is not None:
            i = int(d.button * SR)
            fade = min(int(0.04 * SR), n - i)
            gain[i : i + fade] = np.linspace(d.music_db, -80, fade)
            gain[i + fade :] = -80
        tail = min(int(0.8 * SR), n)
        gain[n - tail :] = np.minimum(gain[n - tail :], np.linspace(d.music_db, -40, tail))
        # Ducking: a smooth dip under each hit and new line of text.
        smooth = int(0.06 * SR)
        kernel = np.ones(smooth) / smooth
        dip = np.convolve(duck, kernel, mode="same")
        buf += m * (10 ** ((gain - dip) / 20))[:, None]

    return _master(buf, out, ffmpeg), used


def _master(buf: np.ndarray, out: Path, ffmpeg: str) -> Path:
    """Gentle peak control, then level the whole reel to Instagram loudness (two passes)."""

    peak = float(np.max(np.abs(buf))) or 1.0
    if peak > 0.95:
        buf = np.tanh(buf / peak * 1.2) / np.tanh(1.2) * 0.95
    edge = min(int(0.01 * SR), len(buf))
    if edge:
        buf[-edge:] *= np.linspace(1, 0, edge)[:, None]
    raw = out.with_suffix(".mix.wav")
    data = (np.clip(buf, -1, 1) * 32767).astype("<i2")
    import wave

    with wave.open(str(raw), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    # A fast limiter first: sparse hits over a quiet bed would otherwise stop the linear
    # loudnorm pass from reaching the target (kitchen-only reels came out ~1.5 dB quiet).
    filt = (
        "alimiter=limit=0.5:attack=2:release=60:level=false,"
        f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11"
    )
    probe = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-i",
            str(raw),
            "-af",
            filt + ":print_format=json",
            "-f",
            "null",
            "-",
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=180,
    )
    measured: dict[str, Any] = {}
    text = probe.stderr
    if "{" in text:
        try:
            measured = json.loads(text[text.rindex("{") : text.rindex("}") + 1])
        except ValueError:
            measured = {}
    if measured.get("input_i") and measured["input_i"] not in ("-inf", "inf"):
        filt += (
            f":measured_I={measured['input_i']}:measured_TP={measured['input_tp']}"
            f":measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}"
            f":offset={measured['target_offset']}:linear=true"
        )
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-i",
            str(raw),
            "-af",
            filt,
            "-ar",
            str(SR),
            "-ac",
            "2",
            str(out),
        ],
        check=True,
        capture_output=True,
        timeout=180,
    )
    raw.unlink(missing_ok=True)
    return out


def describe(d: Design, used: list[dict[str, Any]], heard_by: list[str]) -> dict[str, Any]:
    """The recipe's plain-words record of the sound."""

    return {
        "mode": {
            "asmr": "no music: real sounds only",
            "music_and_sounds": "music with real sounds",
            "music": "music",
            "silent": "silent",
        }[d.mode],
        "music_style": d.style or None,
        "why": d.why,
        "heard_by": heard_by,
        "sounds": [
            {k: v for k, v in u.items() if k in ("word", "asset_id", "decision", "reason")}
            for u in used
        ],
        "layers": len(d.layers),
    }
