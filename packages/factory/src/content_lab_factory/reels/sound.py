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
import math
import random
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel, Field

from content_lab_factory.providers.llm import ClaudeWriter, WriterUnavailable
from content_lab_factory.reels import ambience
from content_lab_factory.render import foley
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
        if b.get("drawn"):
            continue  # nothing painted yet: the script's own words are all there is to go on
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
                    with bank.db.tx():
                        bank.update(aid, attrs={"hears": words})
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
    air: bool = False  # background air (room tone, a world's bed): never sets the level
    top_hz: float = 0.0  # muffled above this (heard through a wall, or a hushed look); 0 = open
    act: bool = (
        False  # something that happens in the picture: heard at its own level, not the bed's
    )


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
        d.layers.append(Layer(air, 0.0, -7.0, end=total, fade_in=0.8, fade_out=1.0, air=True))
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


def _muffled(x: np.ndarray, path: Path, top_hz: float, cache: dict[str, np.ndarray]) -> np.ndarray:
    key = f"{path}|{top_hz:.0f}"
    if key not in cache:
        cache[key] = np.stack([foley.low_pass(x[:, c], top_hz) for c in range(2)], axis=1)
    return cache[key]


def _strength(x: np.ndarray) -> float:
    """How strong a one-shot is where it is strongest (dBFS over 80 ms): recorded and made
    sounds come at very different levels, and a door should not be louder than a smash."""

    win = int(0.08 * SR)
    power = np.cumsum(np.pad(np.mean(x**2, axis=1), (win, win)))
    best = float(np.max(power[win:] - power[:-win])) / win
    return 10 * math.log10(max(best, 1e-9))


def shape(x: np.ndarray) -> tuple[float, float, float]:
    """When a sound can first be heard, when it is strongest and when it is over, in seconds into its file."""

    size = np.abs(x).max(axis=1)
    hop = max(1, int(0.01 * SR))
    steps = np.array([size[i : i + hop].max() for i in range(0, len(size), hop)])
    first = int(np.argmax(steps > steps.max() * 0.05))  # files often begin with silence
    over = len(steps) - int(np.argmax(steps[::-1] > steps.max() * 0.25))
    return first * hop / SR, int(np.argmax(steps)) * hop / SR, over * hop / SR


def _landed(x: np.ndarray, e: dict[str, Any]) -> tuple[int, np.ndarray]:
    """A sound at its level, moved so that its loudest moment, its beginning or its end is heard at ``at``,
    and faded out by ``until``. Returns its first sample in the reel."""

    if not len(x):
        return 0, x
    begins, strongest, over = shape(x)
    first = round(begins * SR)
    meets = round({"peak": strongest, "end": over}.get(e["lands"], begins) * SR)
    start = int(e["at"] * SR) - (meets - first)
    strong = _strength(x)
    if e["lands"] == "start":  # only the part that is heard counts: a minute of typing may begin softly
        strong = max(strong - 8, _strength(x[first : first + max(1, int((e["until"] - e["at"]) * SR))]))
    seg = x[first:] * _db(e["level"] - strong)
    if start < 0:
        seg, start = seg[-start:], 0
    seg = seg[: max(0, int(e["until"] * SR) - start)].copy()
    fade = min(int(0.15 * SR), len(seg) // 2)
    if fade:
        seg[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return start, seg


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


EDGE_FADE = 0.01  # just enough that the reel's first and last sample don't click


def _joined(x: np.ndarray, seg: np.ndarray, offset: int) -> np.ndarray:
    """A bed that runs the whole reel, its last moment melting into what comes right before its
    first, so the restart can't be heard."""

    k = min(int(0.6 * SR), len(seg) // 3)
    if len(x) == 0 or k < 2:
        return seg
    before = x[np.arange(offset - k, offset) % len(x)]
    up = np.sqrt(np.linspace(0, 1, k))[:, None]
    down = np.sqrt(np.linspace(1, 0, k))[:, None]
    seg = seg.copy()
    seg[-k:] = seg[-k:] * down + before * up
    return seg


def _db(v: float) -> float:
    return 10 ** (v / 20)


# 29 Dec: "every reel has some annoying wind sounds in the background". It was three things,
# all of them soft noise: room air under every gap, a background for every place (a street, a
# crowd, a breeze), and the airy swish on each change of picture. None of it is played now.
BACKGROUND = {"room", "wind", "birds", "night", "waves", "city", "crowd", "rain", "clock"}
AIRY = ("whoosh", "swish", "shimmer")


def nothing_blowing(d: Design, *, voiced: bool = False) -> Design:
    """The design without anything that is heard as wind. Under a narrator nothing runs on at all:
    only short sounds of something happening are left."""

    def stays(la: Layer) -> bool:
        if la.air or la.word in BACKGROUND or la.word.startswith(AIRY):
            return False
        lasting = la.word in WORDS and WORDS[la.word].kind == "bed"
        return la.act or not (voiced and lasting)

    return replace(d, layers=[la for la in d.layers if stays(la)], room_db=None)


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
    voice: list[tuple[float, Path]] | None = None,
    extras: Sequence[dict[str, Any]] = (),
) -> tuple[Path | None, list[dict[str, Any]]]:
    """Render the design to a levelled WAV. Returns it and the sounds used (for the record).

    ``voice``: narration clips and where each starts. The narrator then sets the level and
    everything else sits well under it. ``extras``: sounds already chosen for what pops up over
    a clip (pop_sounds), each with its file and the moment it lands."""

    if d.mode == "silent" and not voice:
        return None, []
    if d.mode == "silent":
        d = replace(d, layers=[], room_db=None, music_db=-80.0)
    d = nothing_blowing(d, voiced=bool(voice))
    n = int(total * SR)
    buf = np.zeros((n, 2))
    air_buf = np.zeros((n, 2))  # room tone and world beds: heard, but never set the level
    act_buf = np.zeros((n, 2))  # what happens in the picture: a smash, a door, shoes
    duck = np.zeros(n)  # dB the music dips, per sample
    cache: dict[str, np.ndarray] = {}
    used: list[dict[str, Any]] = []
    picked: dict[str, list[tuple[Path, dict[str, Any]]]] = {}
    seed = int(hashlib.sha256(reel_id.encode()).hexdigest(), 16) % 2**32
    rng = np.random.default_rng(seed)

    def sound_for(word: str, k: int) -> Path | None:
        # Up to 3 different takes per word in one reel (chops rotate through them).
        takes = picked.setdefault(word, [])
        made = (
            WORDS[word].kind
            if word in WORDS
            else foley.RECIPES[word].kind
            if word in foley.RECIPES
            else ""
        )
        if len(takes) < (3 if made == "hit" else 1):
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
        layers.append(Layer("room", 0.0, d.room_db, end=total, fade_in=0.3, fade_out=0.6, air=True))
    for lay in layers:
        k = counts.get(lay.word, 0)
        counts[lay.word] = k + 1
        path = sound_for(lay.word, k)
        if path is None:
            continue
        x = _load(path, ffmpeg, cache)
        if lay.top_hz:
            x = _muffled(x, path, lay.top_hz, cache)
        start = max(0, int(lay.start * SR))
        if start >= n:
            continue
        if lay.end is not None:
            length = max(int((lay.end - lay.start) * SR), 1)
            length = min(length, n - start)
            offset = int(rng.integers(0, max(len(x) - 1, 1)))
            seg = _fit_bed(x, length, offset)
            # The reel plays round and round: air that is there at the very start or the very
            # end doesn't swell up out of nothing or die away, which tells people it's over.
            opens, closes = start == 0, start + length >= n - int(0.05 * SR)
            if opens and closes:
                seg = _joined(x, seg, offset)
            fi = min(int((EDGE_FADE if opens else lay.fade_in) * SR), length // 2)
            fo = min(int((EDGE_FADE if closes else lay.fade_out) * SR), length // 2)
            env = np.ones(length)
            if fi:
                env[:fi] = np.linspace(0, 1, fi) ** 1.5
            if fo:
                env[-fo:] = np.linspace(1, 0, fo) ** 1.5
            seg = seg * env[:, None]
        else:
            seg = _rate(x, lay.rate)
            seg = seg[: n - start]
        target = act_buf if lay.act else air_buf if lay.air else buf
        level = lay.gain_db - _strength(x) if lay.act else lay.gain_db
        target[start : start + len(seg)] += seg * _db(level)
        if lay.duck:
            a, b = start, min(n, start + int(0.45 * SR))
            duck[a:b] = np.maximum(duck[a:b], lay.duck)

    for e in extras:
        start, seg = _landed(_load(e["file"], ffmpeg, cache), e)
        seg = seg[: max(0, n - start)]
        act_buf[start : start + len(seg)] += seg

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
        dip = _smooth(duck, smooth)
        buf += m * (10 ** ((gain - dip) / 20))[:, None]

    if voice:
        vbuf = np.zeros((n, 2))
        for start_s, path in voice:
            x = _load(path, ffmpeg, cache)
            start = max(0, int(start_s * SR))
            if start >= n:
                continue
            seg = x[: n - start]
            vbuf[start : start + len(seg)] += seg
        return _master_voiced(vbuf, buf, air_buf, out, ffmpeg, acts=act_buf), used
    # Without a narrator the sounds are all there is: level them as before (a quieter
    # target left sparse sound designs near silent).
    return _master(buf + act_buf, out, ffmpeg, air=air_buf), used


def _smooth(x: np.ndarray, win: int) -> np.ndarray:
    """A moving average over ``win`` samples, the same length as ``x``.

    A running sum: ``np.convolve`` gives the same answer but took nearly two minutes a mix.
    """

    win = max(1, min(win, len(x)))
    total = np.concatenate([[0.0], np.cumsum(x)])
    end = np.arange(len(x)) + (win - 1) // 2 + 1
    return (total[np.minimum(end, len(x))] - total[np.clip(end - win, 0, None)]) / win


def _loudness(buf: np.ndarray, work: Path, ffmpeg: str) -> float | None:
    """Integrated loudness (LUFS, gated as EBU R128 does) of a buffer; None when silent."""

    if not np.any(np.abs(buf) > 1e-5):
        return None
    _write(buf, work)
    probe = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-i",
            str(work),
            "-af",
            "ebur128",
            "-f",
            "null",
            "-",
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=180,
    )
    work.unlink(missing_ok=True)
    if probe.returncode != 0:
        # A failed measurement still prints a summary reading "I: 0.0 LUFS". Believing it
        # turned every reel down 14 dB on a laptop with an older ffmpeg (2026-12-22).
        return None
    found = re.findall(r"I:\s*(-?[\d.]+) LUFS", probe.stderr)
    if not found:
        return None
    value = float(found[-1])
    return value if value > -69 else None


def _write(buf: np.ndarray, path: Path) -> None:
    import wave

    data = (np.clip(buf, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


# How far the level may be raised: enough for sparse real sounds, never so far that room
# tone turns into hiss.
MAX_LIFT_DB = 12.0
AIR_LIFT_DB = 3.0


# Real sounds alone sit well below normal loudness; under a narrator they sit lower still.
QUIET_LUFS = -24.0
BED_UNDER_VOICE_LU = 17.0  # how far below the narrator the sounds and music sit
DUCK_UNDER_SPEECH_DB = 7.0  # and the extra dip while words are being spoken
ACTS_UNDER_SPEECH_DB = 3.0  # what happens in the picture dips less: it is part of the story
ACT_PEAK_DB = -15.0  # the loudest thing that can happen, over 80 ms (the narrator sits near -14)


def _master_voiced(
    voice: np.ndarray,
    bed: np.ndarray,
    air: np.ndarray,
    out: Path,
    ffmpeg: str,
    *,
    acts: np.ndarray | None = None,
) -> Path:
    """The narrator at normal loudness; music and sounds far under it, dipping further while
    words are spoken, then the usual peak catch. What happens in the picture (``acts``) is
    already at its own level and only makes a little room for the words."""

    measured_v = _loudness(voice, out.with_suffix(".v.wav"), ffmpeg)
    gain_v = 0.0 if measured_v is None else max(-20.0, min(TARGET_LUFS - measured_v, 20.0))
    voice = voice * (10 ** (gain_v / 20))
    rest = bed + air
    measured_b = _loudness(rest, out.with_suffix(".b.wav"), ffmpeg)
    # Speech envelope: 1 while talking, easing in and out over ~0.25 s.
    level = np.abs(voice).max(axis=1)
    env = np.clip(_smooth((level > 0.02).astype(float), max(1, int(0.25 * SR))), 0, 1)
    if measured_b is not None:
        gain_b = min(TARGET_LUFS - BED_UNDER_VOICE_LU - measured_b, 6.0)
        # Background air is only ever turned down: on its own it stays as faint as designed.
        rest = bed * (10 ** (gain_b / 20)) + air * (10 ** (min(gain_b, 0.0) / 20))
        rest = rest * (10 ** (-DUCK_UNDER_SPEECH_DB * env / 20))[:, None]
    if acts is not None:
        rest = rest + acts * (10 ** (-ACTS_UNDER_SPEECH_DB * env / 20))[:, None]
    return _master(voice + rest, out, ffmpeg, target=TARGET_LUFS, lift=0.0)


def _master(
    buf: np.ndarray,
    out: Path,
    ffmpeg: str,
    *,
    air: np.ndarray | None = None,
    target: float = TARGET_LUFS,
    lift: float | None = None,
) -> Path:
    """Level the reel by what you're meant to hear, then catch the peaks.

    ``buf`` is the foreground (the scene's sounds, the edit's sounds, music); ``air`` is room
    tone and world beds. The level is set from the foreground only, and the air is never
    lifted past what the design asked for (at most +3 dB): levelling a quiet reel by its
    whole mix used to raise the room air to full loudness, which is where the hiss came
    from. A limiter then keeps the loudest moments clean.
    """

    measured = _loudness(buf, out.with_suffix(".fg.wav"), ffmpeg)
    if measured is None and air is not None:
        measured = _loudness(air, out.with_suffix(".air.wav"), ffmpeg)
    if lift == 0.0:
        gain_db = 0.0  # already levelled by the caller
    else:
        gain_db = 0.0 if measured is None else min(target - measured, MAX_LIFT_DB)
    buf = buf * (10 ** (gain_db / 20))
    if air is not None:
        buf = buf + air * (10 ** (min(gain_db, AIR_LIFT_DB) / 20))
    edge = min(int(0.01 * SR), len(buf))
    if edge:
        buf[-edge:] *= np.linspace(1, 0, edge)[:, None]
    # Soft-clip anything far over, then a look-ahead limiter at -2.5 dBFS (room for the AAC encode).
    peak = float(np.max(np.abs(buf))) or 1.0
    if peak > 1.4:
        buf = np.tanh(buf / peak * 1.4) / np.tanh(1.4) * 1.4
    raw = out.with_suffix(".mix.wav")
    _write(np.clip(buf / 1.4, -1, 1), raw)  # headroom for the limiter: +2.9 dB back in
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-i",
            str(raw),
            "-af",
            "volume=2.92dB,alimiter=limit=0.75:attack=1.5:release=80:level=false",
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
        "why": [
            w for w in d.why
            if not w.startswith(("Very quiet room air", "A drawn scene with nothing", "Each drawn world"))
        ] + ["No background noise: only what happens on screen makes a sound."],
        "heard_by": heard_by,
        "sounds": [
            {k: v for k, v in u.items() if k in ("word", "asset_id", "decision", "reason")}
            for u in used
        ],
        "layers": len(nothing_blowing(d).layers),
    }


# ---- designed reels: sound that follows the design itself ----------------------------
#
# A designed reel is drawn by the art director after the first mix was made from the
# classic edit. Its scenes put text, chats, lists, counters, stickers and characters on
# screen at their own moments, in drawn worlds. ``score_design`` re-scores the reel from
# that document so every sound has something on screen making it: the edit's pings and
# whooshes are replaced by ones on the design's own transitions and entrances, and each
# drawn world gets the air it would have (a cafe murmurs, a park has birds).

# Sounds the classic edit adds for its own cuts and captions (they don't exist on screen
# in a designed reel).
EDIT_WORDS = {
    "whoosh",
    "swish",
    "shimmer-short-soft",
    "message in",
    "message out",
    "typing",
    "pop",
    "page turn",
    "whoosh-medium-soft",
}
AIR_WORDS = {"wind", "birds", "night", "waves", "city", "crowd", "rain", "fire", "clock"}

# Transitions between scenes: (sound, level). Soft ones fade in silence.
TRANSITION_SOUND: dict[str, tuple[str, float]] = {
    "whip": ("whoosh-fast-medium", -12.0),
    "zoom-blur": ("whoosh-fast-medium", -13.0),
    "spin": ("whoosh-medium-medium", -14.0),
    "swing": ("whoosh-medium-soft", -14.0),
    "flip": ("whoosh-medium-soft", -14.0),
    "cube": ("whoosh-medium-soft", -14.0),
    "fold": ("whoosh-medium-soft", -15.0),
    "slide-left": ("whoosh-fast-soft", -15.0),
    "slide-up": ("whoosh-fast-soft", -15.0),
    "push-left": ("whoosh-fast-soft", -14.0),
    "wipe": ("swish-soft", -15.0),
    "blinds": ("swish-soft", -15.0),
    "diagonal": ("swish-soft", -15.0),
    "stripes": ("swish-soft", -15.0),
    "squash": ("swish-medium", -14.0),
    "zoom-in": ("whoosh-slow-soft", -17.0),
    "zoom-out": ("whoosh-slow-soft", -17.0),
    "flash": ("impact-light-firm", -15.0),
    "glitch": ("impact-light-firm", -16.0),
    "shutter": ("impact-light-firm", -15.0),
    "circle-burst": ("pop-medium-bubble", -15.0),
    "bubbles": ("pop-small-bubble", -15.0),
}

# Text entrances: (sound, level, when it lands as a share of the entrance).
TEXT_SOUND: dict[str, tuple[str, float, float]] = {
    "slam": ("impact-medium-firm", -11.0, 0.8),
    "word-slam": ("impact-medium-firm", -12.0, 0.3),
    "stamp": ("impact-medium-firm", -11.0, 0.7),
    "pop": ("pop-small-in", -13.0, 0.4),
    "word-pop": ("pop-small-in", -14.0, 0.2),
    "bounce": ("pop-medium-in", -14.0, 0.5),
    "elastic": ("pop-medium-in", -14.0, 0.5),
    "spin-in": ("swish-soft", -15.0, 0.2),
    "letter-cascade": ("zip-in-soft", -16.0, 0.1),
    "letter-rain": ("zip-in-soft", -16.0, 0.1),
    "letter-flip": ("swish-soft", -16.0, 0.1),
    "scramble": ("zip-in-soft", -16.0, 0.1),
    "glitch": ("impact-light-firm", -16.0, 0.3),
    "slide-left": ("whoosh-fast-soft", -17.0, 0.1),
    "slide-right": ("whoosh-fast-soft", -17.0, 0.1),
    "skew-in": ("whoosh-fast-soft", -17.0, 0.1),
    "wipe-right": ("swish-soft", -17.0, 0.1),
    "wipe-up": ("swish-soft", -17.0, 0.1),
}
CARD_SOUND = {
    "notify": ("notification-message-in-soft", -11.0),
    "post": ("pop-small-in", -14.0),
    "comments": ("pop-small-bubble", -14.0),
    "search": ("keyboard-return-soft", -12.0),
    "headline": ("foley-paper-touch", -12.0),
    "poll": ("swish-soft", -15.0),
    "review": ("pop-small-in", -14.0),
}
_PICTURE_BACKGROUNDS = {"media", "split", "grid"}
_MAX_PER_SCENE = 5
_MIN_GAP = 0.14


def _shows_picture(scene: dict[str, Any]) -> bool:
    if (scene.get("background") or {}).get("kind") in _PICTURE_BACKGROUNDS:
        return True
    return any(la.get("kind") == "media" for la in scene.get("layers") or [])


def _wordwall_rows(text: str, row_chars: int = 11) -> list[str]:
    """The rows WordWall.tsx sets a line in (1-3 words, short words kept together)."""

    rows: list[str] = []
    cur: list[str] = []
    for w in text.split():
        nxt = " ".join([*cur, w])
        if cur and (len(nxt) > row_chars or len(cur) >= 3):
            rows.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
    if cur:
        rows.append(" ".join(cur))
    return rows


# What the stage says happened (toon/cues.ts), as a sound word and a trim in dB.
ACT_SOUND: dict[str, tuple[str, float]] = {
    "smash": ("smash", 0.0),
    "splat": ("splat", -2.0),
    "crash": ("crash", 0.0),
    "thud": ("thud", -1.0),
    "land": ("land", -2.0),
    "knock": ("knock", -3.0),
    "clap": ("clap", -3.0),
    "slap": ("slap", -6.0),
    "door": ("door", -3.0),
    "door shut": ("door shut", -2.0),
    "switch": ("switch", -6.0),
    "box open": ("box open", -5.0),
    "alarm": ("alarm", -4.0),
    "phone buzz": ("phone buzz", -4.0),
    "coin": ("coin", -4.0),
    "glass": ("glass", -5.0),
    "set down": ("set down", -4.0),
    "paper": ("paper", -4.0),
    "slide": ("slide", -6.0),
    "rustle": ("rustle", -6.0),
    "throw": ("swish-soft", -6.0),
    "pass": ("pass", -4.0),
    "pop": ("pop-small-in", -6.0),
    "poof": ("poof", -5.0),
    "flap": ("flap", -4.0),
    "tap": ("tap", -8.0),
    "press": ("press", -6.0),
    "crunch": ("crunch", -4.0),
    "chop": ("chop", -4.0),
    "chalk": ("chalk", -6.0),
    "marker": ("marker", -6.0),
    "writing": ("writing", -6.0),
    "step": ("step", -5.0),
    "soft step": ("soft step", -6.0),
    "fire": ("fire", -9.0),
    "catch fire": ("whoosh-medium-soft", -4.0),
    "zap": ("zap", -7.0),
    "boom": ("boom", 0.0),
    "drip": ("drip", -7.0),
    "splash": ("splash", -3.0),
    "phone ring": ("phone ring", -6.0),
    "doorbell": ("doorbell", -5.0),
    "ding": ("tone-ding-mid", -8.0),
    "twinkle": ("shimmer-short-soft", -7.0),
    "party popper": ("party popper", -3.0),
    "camera": ("camera", -5.0),
    "hammer": ("impact-medium-firm", -4.0),
    "punch": ("impact-medium-soft", -4.0),
    "brush": ("foley-paper-slide", -7.0),
    "whisk": ("whisk", -6.0),
    "pour": ("pour", -6.0),
    "spray": ("spray", -8.0),
}
_STEPS = {"step", "soft step"}
_ACTS_PER_SECOND = 2.2  # beyond this a scene is a racket; shoes don't count


def _act_events(cues: list[dict[str, Any]], start: float, seconds: float) -> list[Layer]:
    """What happens in a drawn scene, on the frame it happens."""

    known = [c for c in cues if c.get("what") in ACT_SOUND and 0 <= float(c["at"]) < seconds]
    lasting = [c for c in known if c.get("until")]
    known = [c for c in known if not c.get("until")]
    big = sorted((c for c in known if c["what"] not in _STEPS), key=lambda c: -float(c["loud"]))
    kept: list[dict[str, Any]] = []
    for c in big:
        if len(kept) >= max(2, round(seconds * _ACTS_PER_SECOND)):
            break
        # Two things at once: the louder one is the one you hear.
        if all(abs(float(c["at"]) - float(k["at"])) >= 0.09 for k in kept):
            kept.append(c)
    kept += [c for c in known if c["what"] in _STEPS]
    out: list[Layer] = []
    for word in dict.fromkeys(c["what"] for c in lasting):  # ten candles are one fire
        same = [c for c in lasting if c["what"] == word]
        name, trim = ACT_SOUND[word]
        gain = ACT_PEAK_DB + trim + 20 * math.log10(max(0.05, max(float(c["loud"]) for c in same)))
        first = start + min(float(c["at"]) for c in same)
        last = start + min(seconds, max(float(c["until"]) for c in same))
        if last - first >= 0.2:
            out.append(Layer(name, first, gain, end=last, act=True))
    for c in sorted(kept, key=lambda c: float(c["at"])):
        word, trim = ACT_SOUND[c["what"]]
        gain = ACT_PEAK_DB + trim + 20 * math.log10(max(0.05, min(1.0, float(c["loud"]))))
        # No two shoes, claps or knocks sound quite the same.
        rate = 1.0 + 0.05 * math.sin(len(out) * 2.4 + float(c["at"]) * 7)
        out.append(
            Layer(
                word,
                start + float(c["at"]),
                gain,
                rate=rate,
                act=True,
                duck=3.0 if trim > -4 else 0.0,
            )
        )
    return out


def _scene_events(
    scene: dict[str, Any], start: float, mode: str, *, acted: bool = False
) -> list[Layer]:
    """What the scene's own pieces sound like as they appear, in time order. ``acted``: what
    the people in it do is heard already (``_act_events``)."""

    seconds = float(scene.get("seconds") or 0)
    end = start + seconds
    soft = -3.0 if mode != "asmr" else 0.0  # under music, the UI sounds sit lower
    out: list[Layer] = []
    stickers = 0
    for la in scene.get("layers") or []:
        kind = la.get("kind")
        at0 = start + float(la.get("delay") or 0)
        dur = float(la.get("duration") or 0.5)
        if kind == "text":
            hit = TEXT_SOUND.get(str(la.get("effect") or ""))
            if hit:
                out.append(Layer(hit[0], at0 + hit[2] * dur, hit[1] + soft))
            elif la.get("effect") == "typewriter":
                length = min(max(len(str(la.get("text") or "")) / 22, 0.4), end - at0 - 0.1)
                if length > 0.2:
                    out.append(Layer("typing", at0, -13.0 + soft, end=at0 + length))
        elif kind == "chat":
            msgs = la.get("messages") or []
            span = max(0.6, seconds - float(la.get("delay") or 0) - 0.6)
            for i, m in enumerate(msgs):
                at = m.get("at")
                at = (
                    float(at) if at is not None else (0 if i == 0 else span * i / max(1, len(msgs)))
                )
                if at < 0:
                    continue  # already in the thread when the scene starts
                word = "message out" if m.get("from") == "me" else "message in"
                out.append(Layer(word, at0 + at + 0.03, -10.0 + soft, duck=3.0))
        elif kind == "note":
            if la.get("typing", True) is not False:
                chars = sum(len(str(s)) for s in la.get("lines") or [])
                avail = seconds - float(la.get("delay") or 0)
                cps = max(16.0, chars / max(0.6, avail * 0.6))
                length = min(chars / cps, end - at0 - 0.35)
                if length > 0.3:
                    out.append(Layer("typing", at0 + 0.25, -12.0 + soft, end=at0 + 0.25 + length))
        elif kind == "list":
            items = la.get("items") or []
            avail = seconds - float(la.get("delay") or 0) - 0.5
            stagger = float(la.get("stagger") or max(0.3, avail / max(1, len(items))))
            for i in range(len(items)):
                out.append(Layer("pop-small-in", at0 + i * stagger + 0.1, -14.0 + soft))
        elif kind == "counter":
            length = min(max(dur, 0.6), end - at0 - 0.2)
            if length > 0.3:
                out.append(Layer("time-stopwatch", at0, -16.0 + soft, end=at0 + length))
                out.append(Layer("tone-ding-mid", at0 + length, -13.0 + soft))
        elif kind == "chart":
            out.append(Layer("zip-in-soft", at0 + 0.3, -15.0 + soft))
        elif kind == "card":
            hit = CARD_SOUND.get(str(la.get("skin") or ""))
            if hit:
                out.append(Layer(hit[0], at0 + 0.05, hit[1] + soft))
        elif kind == "sticker" and stickers < 2:
            stickers += 1
            out.append(Layer("pop-small-in", at0 + 0.12, -16.0 + soft))
        elif kind == "wordwall":
            style = str(la.get("style") or "slam")
            rows = _wordwall_rows(str(la.get("text") or ""), int(la.get("row_chars") or 11))
            if style == "flash" and rows:
                # WordWall.tsx: one chunk at a time, spread over the scene unless told otherwise.
                span = max(0.25, (seconds - float(la.get("delay") or 0) - 0.3) / len(rows))
                given = float(la.get("interval") or 0)
                every = given if given > 0.25 else span
            else:
                every = float(la.get("interval") or 0.22)
            word = "impact-light-firm" if style == "slam" else "pop-small-in"
            for i in range(min(len(rows), 6)):  # one hit as each row lands or lights
                out.append(Layer(word, at0 + i * max(every, 0.18), -16.0 + soft))
        elif kind == "character" and not acted:
            for act in la.get("actions") or []:
                at = start + float(act.get("at") or 0)
                if act.get("action") == "type":
                    out.append(Layer("typing", at, -14.0 + soft, end=min(end - 0.1, at + 1.5)))
                elif act.get("action") in ("jump", "spin"):
                    out.append(Layer("swish-soft", at + 0.1, -16.0 + soft))
    # The editor's cuts inside the scene land on a soft swish, like a jump cut in CapCut.
    for c in scene.get("cuts") or []:
        out.append(Layer("swish-soft", start + float(c) - 0.03, -20.0 + soft))
    # Keep it clean: in time order, inside the scene, never two hits on top of each other,
    # and only the first few (one sound per idea, not per pixel).
    out = sorted((lay for lay in out if start <= lay.start < end - 0.05), key=lambda x: x.start)
    kept: list[Layer] = []
    for lay in out:
        if lay.end is None and kept and lay.start - kept[-1].start < _MIN_GAP:
            continue
        kept.append(lay)
    return kept[:_MAX_PER_SCENE] if len(kept) > _MAX_PER_SCENE else kept


def score_design(
    d: Design,
    doc: dict[str, Any],
    total: float,
    story: list[str] | None = None,
    cues: list[list[dict[str, Any]]] | None = None,
) -> Design:
    """The first mix's design, re-scored to the art director's scenes (see above).

    ``story``: what the script says happens in each scene, and where. With the scene's drawn
    place and hour and the reel's visual style it decides the background (reels/ambience.py).
    ``cues``: what happens in each drawn scene and when, from the drawing itself."""

    if d.mode == "silent":
        return d
    scenes = list(doc.get("scenes") or [])
    starts: list[float] = []
    t = 0.0
    for sc in scenes:
        starts.append(t)
        t += float(sc.get("seconds") or 0)
    spans = [(s, s + float(sc.get("seconds") or 0)) for s, sc in zip(starts, scenes, strict=True)]
    style = (doc.get("direction") or {}).get("style")
    look = ambience.look_of(style)
    layers: list[Layer] = []
    heard: dict[int, list[str]] = {}  # background sounds chosen before the scenes were drawn
    for lay in d.layers:
        if lay.word in EDIT_WORDS:
            continue
        if lay.word in AIR_WORDS and lay.start <= 0.01 and (lay.end or 0) >= total - 0.05:
            continue  # the reel-long air chosen before the worlds were known
        # A scene sound whose picture isn't on screen is heard further off.
        at = next((i for i, (s, e) in enumerate(spans) if s <= lay.start + 0.13 < e), None)
        if at is not None and not _shows_picture(scenes[at]):
            if lay.word in AIR_WORDS:
                heard.setdefault(at, []).append(lay.word)
                continue
            lay = replace(lay, gain_db=lay.gain_db - 7.0)
        layers.append(lay)
    why = [w for w in d.why if not w.startswith(("Each text bubble", "Typing sounds", "A page"))]
    worlds: list[str] = []
    heard_acts: list[str] = []
    events = 0
    bed: Layer | None = None
    given = list(layers)  # sounds the scenes came with, before any background is added
    for i, (sc, (s, e)) in enumerate(zip(scenes, spans, strict=True)):
        if i and sc.get("transition") in TRANSITION_SOUND:
            word, gain = TRANSITION_SOUND[sc["transition"]]
            if ambience.papery(style) and word.startswith(("whoosh", "swish")):
                word, gain = "page turn", -14.0
            layers.append(Layer(word, max(0.0, s - 0.12), gain))
            events += 1
        air = None
        if not _shows_picture(sc) or not any(
            la.air or la.word in AIR_WORDS for la in given if la.end and la.start < e and la.end > s
        ):
            air = ambience.scene_air(
                sc,
                story=story[i] if story and i < len(story) else "",
                style=style,
                heard=heard.get(i),
            )
        if air:
            gain = air.gain_db + (0.0 if d.mode == "asmr" else -4.0)
            until = min(total, e + 0.3)
            if bed and (bed.word, bed.gain_db, bed.top_hz) == (air.word, gain, air.top_hz):
                # The same place carries on: one unbroken background, not a new start per cut.
                bed.end = until
            else:
                # Beds lead their scene by a hair and run under the next transition.
                bed = Layer(
                    air.word,
                    max(0.0, s - 0.12),
                    gain,
                    end=until,
                    fade_in=look["fade"],
                    fade_out=look["fade"] + 0.1,
                    air=True,
                    top_hz=air.top_hz,
                )
                layers.append(bed)
            place = (sc.get("background") or {}).get("world") or "scene"
            worlds.append(f"{place}: {WORDS[air.word].label}")
        else:
            bed = None
        if any(
            a.get("kind") in ("confetti", "sparks", "stars", "hearts")
            for a in sc.get("atmosphere") or []
        ):
            layers.append(Layer("shimmer-short-soft", s + 0.15, -18.0))
        happens = cues[i] if cues and i < len(cues) else []
        scene_events = _scene_events(sc, s, d.mode, acted=bool(happens))
        events += len(scene_events)
        layers += scene_events
        acts = _act_events(happens, s, e - s)
        heard_acts += [la.word for la in acts]
        layers += acts
    why.append(
        f"Scored to the design: {events} sounds land on what appears on screen "
        "(transitions, words arriving, messages, lists, counters)."
    )
    if heard_acts:
        why.append(
            "What happens in the picture is heard as it happens: "
            + ", ".join(dict.fromkeys(heard_acts))
            + "."
        )
    if worlds:
        why.append("Each drawn world has its own air: " + "; ".join(dict.fromkeys(worlds)) + ".")
    if style:
        why.append(
            f"Mixed for the look '{style.get('name')}': background "
            f"{ambience.HEARD_AS[style.get('sound') or 'natural']}."
        )
        layers = [
            la
            if la.air or la.act or la.word in WORDS
            else replace(la, gain_db=la.gain_db + look["hits"], top_hz=look["hits_top"])
            for la in layers
        ]
    return replace(d, layers=layers, why=why)
