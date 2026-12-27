"""Who says what in a reel.

Mahi, again and again (20, 25 and 27 December): the scripts read "like a book". They did because of
how a reel was put together: one narrator spoke over every picture and said what was in it ("he
trimmed his beard, so I took my earrings off"), and the people in it never opened their mouths. That
is a picture book, whatever the wording. So a line can belong to somebody in the reel, who says it
in their own voice while it happens.

A scene's `say` is one line for each turn, "him: two minutes." or "him (from the shower): two
minutes."; words with no name are a voice over the picture.
"""

from __future__ import annotations

import hashlib
import io
import re
import wave
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from content_lab_factory.providers import voice

NARRATOR = {"narrator", "voice", "voiceover", "voice over", "vo", "v.o.", "voice-over"}
GAP = 0.12  # people answer each other faster than a narrator breathes
_NAME = r"[^\W\d_][\w'’ .-]{0,28}"
_TURN = re.compile(rf"^\s*[*_]*({_NAME}?)[*_]*\s*(?:\(([^)]{{1,80}})\))?\s*[*_]*:[*_]*\s*(.*)$")

_SHE = re.compile(
    r"\b(?:she|her|woman|girl|lady|female|mum|mom|mother|gran|grandma|nan|sister|wife|girlfriend|aunt"
    r"|auntie|daughter|queen|waitress|actress|bride|witch|feminine)\b"
)
_HE = re.compile(
    r"\b(?:he|him|his|man|boy|guy|bloke|lad|male|dad|father|grandad|grandpa|brother|husband|boyfriend"
    r"|uncle|son|king|waiter|groom|wizard|masculine)\b"
)
# Which way each prebuilt voice sounds, and the ages it can carry.
SHE = ("Leda", "Aoede", "Kore", "Laomedeia", "Zephyr", "Autonoe", "Despina", "Sulafat")
HE = ("Puck", "Achird", "Zubenelgenubi", "Fenrir", "Iapetus", "Orus", "Umbriel", "Sadachbia")
OLD = {"she": ("Gacrux", "Vindemiatrix"), "he": ("Algenib", "Charon")}
_OLD = re.compile(r"\b(?:old|older|elderly|gran|grandma|nan|grandad|grandpa|pensioner|[67]0s|seventies|sixties)\b")

# Caption colours for the second and third person to speak: (words, the word being said).
INKS = (("", ""), ("#a9ecff", "#ffffff"), ("#ffc9e6", "#ffffff"), ("#c9f7b0", "#ffffff"))


@dataclass
class Turn:
    who: str  # "" is a voice over the picture
    text: str
    how: str = ""  # "from the shower", "whispering"


def _same(name: str) -> str:
    return re.sub(r"[\s_-]+", " ", name.strip(" *_.")).casefold()


def speakers(plan: Any) -> list[str]:
    """Everybody a line can belong to, by the names the script gives them."""

    named = [v.who for v in getattr(plan, "voices", None) or []]
    named += [role for beat in plan.beats for role in getattr(getattr(beat, "shot", None), "cast_roles", None) or []]
    return list(dict.fromkeys(n for n in named if n.strip()))


def turns(say: str, known: Iterable[str]) -> list[Turn]:
    """The lines of one scene. A name nobody has ("step 1: salt") is part of the words."""

    names = {_same(n): n.strip() for n in known}
    out: list[Turn] = []
    for line in re.split(r"[\r\n]+", say or ""):
        if not line.strip():
            continue
        m = _TURN.match(line)
        who = _same(m[1]) if m else ""
        if m and (who in names or who in NARRATOR):
            turn = Turn("" if who in NARRATOR else names[who], m[3].strip(" \"“”"), (m[2] or "").strip())
        else:
            turn = Turn("", line.strip())
        if not turn.text:
            continue
        if out and out[-1].who == turn.who and out[-1].how == turn.how:
            out[-1].text += " " + turn.text  # one breath, one take
        else:
            out.append(turn)
    return out


def of(plan: Any, index: int) -> list[Turn]:
    return turns(plan.beats[index].say, speakers(plan)) if index < len(plan.beats) else []


def heard(plan: Any, index: int) -> str:
    """Only the words, as they are heard and shown."""

    return " ".join(t.text for t in of(plan, index))


def talks(plan: Any) -> bool:
    return any(t.who for i in range(len(plan.beats)) for t in of(plan, i))


def _luck(seed: str) -> int:
    return int(hashlib.sha256(seed.encode()).hexdigest(), 16)


def cast_voices(plan: Any, narrator: str, *, seed: str) -> dict[str, str]:
    """A voice for everybody who speaks, no two alike and none the narrator's."""

    sounds = {v.who.strip(): v.sounds for v in getattr(plan, "voices", None) or []}
    who = list(dict.fromkeys(t.who for i in range(len(plan.beats)) for t in of(plan, i) if t.who))
    taken = {narrator}
    out: dict[str, str] = {}
    for n, name in enumerate(who):
        about = f"{sounds.get(name, '')}".casefold()
        # The description decides; the name only when it says nothing ("her", "dad").
        sex = _sex(about) or _sex(name.casefold().replace("-", " ")) or ("she", "he")[(_luck(seed) + n) % 2]
        old = OLD[sex] if _OLD.search(f"{about} {name.casefold()}") else ()
        pool = SHE if sex == "she" else HE
        start = _luck(seed + sex) % len(pool)
        choices = [*old, *pool[start:], *pool[:start]]
        out[name] = next((c for c in choices if c not in taken), choices[0])
        taken.add(out[name])
    return out


def _sex(text: str) -> str:
    she, he = _SHE.search(text), _HE.search(text)
    if she and he:
        return "she" if she.start() < he.start() else "he"
    return "she" if she else "he" if he else ""


def join(takes: Sequence[bytes], who: Sequence[str]) -> tuple[bytes, list[tuple[float, float]]]:
    """One take of a scene from its turns, and where in it each turn is (start, seconds)."""

    import numpy as np

    rate = voice.SAMPLE_RATE
    parts: list[Any] = []
    spans: list[tuple[float, float]] = []
    at = 0
    for n, wav in enumerate(takes):
        with wave.open(io.BytesIO(wav)) as w:
            own, channels = w.getframerate(), w.getnchannels()
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32)
        if channels > 1:
            pcm = pcm.reshape(-1, channels).mean(axis=1)
        if own != rate and len(pcm):
            size = round(len(pcm) * rate / own)
            pcm = np.interp(np.linspace(0, len(pcm) - 1, size), np.arange(len(pcm)), pcm)
        if n:
            rest = np.zeros(int(rate * (GAP if who[n] != who[n - 1] else 0.2)))
            parts.append(rest)
            at += len(rest)
        parts.append(_level(pcm))
        spans.append((at / rate, len(pcm) / rate))
        at += len(pcm)
    whole = np.clip(np.concatenate(parts), -32767, 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(whole.tobytes())
    return buf.getvalue(), spans


def _level(pcm: Any) -> Any:
    """Two people in one room are as loud as each other, whichever voice was recorded hotter."""

    import numpy as np

    loud = float(np.sqrt(np.mean(pcm**2))) if len(pcm) else 0.0
    peak = float(np.abs(pcm).max()) if len(pcm) else 0.0
    if loud < 1:
        return pcm
    return pcm * min(3200 / loud, 30000 / max(1.0, peak), 3.0)


def mouth(envelope: Sequence[float], spans: Iterable[tuple[float, float]], *, offset: float = 0.15,
          fps: int = 30) -> list[float]:  # fmt: skip
    """The scene's loudness, only while this person is the one talking."""

    own = [(a + offset - 0.02, a + offset + s + 0.05) for a, s in spans]
    return [v if any(a <= f / fps <= b for a, b in own) else 0.0 for f, v in enumerate(envelope)]


_DRAWN_AS = {"her": "woman", "she": "woman", "him": "man", "he": "man", "they": "person", "them": "person"}


def layer_of(who: str, layers: Sequence[dict[str, Any]], speaking: Iterable[str]) -> dict[str, Any] | None:
    """Whoever this is in the drawn scene. None when they are heard from somewhere else."""

    def name(text: Any) -> str:
        return _same(str(text or ""))

    alive = [la for la in layers if la.get("kind") in ("character", "animal")]
    # The drawing calls "him" a man and "her" a woman (shorthand.py).
    for called in (name(who), name(_DRAWN_AS.get(name(who)))):
        for la in alive:
            if called and name(la.get("id")) == called:
                return la
    words = set(name(who).split())
    near = [la for la in alive if words & set(name(la.get("id")).split())]
    if len(near) == 1:
        return near[0]
    # The only one there, under a name nobody else who speaks has.
    others = {name(s) for s in speaking}
    if len(alive) == 1 and name(alive[0].get("id")) not in others:
        return alive[0]
    return None


#: Doing nothing in particular: whoever is like this when their line comes talks with their hands.
_FREE = {"idle", "stand", "listen", "look", "nod", "wait", "talk", "blink"}


def act_out(layer: dict[str, Any], spans: Sequence[tuple[float, float]], *, offset: float = 0.15) -> None:
    """Somebody with a line says it, and has stopped talking when it is over."""

    layer["speaks"] = True
    acts = sorted((dict(a) for a in layer.get("actions") or []), key=lambda a: float(a.get("at") or 0))
    own = [(a + offset, a + offset + s) for a, s in spans]
    for a in acts:
        at = float(a.get("at") or 0)
        if a.get("action") == "talk" and not any(s - 0.3 <= at < e for s, e in own):
            a["action"] = "idle"  # the mouth of somebody listening stays shut
    for start, end in own:
        cur = next((a for a in reversed(acts) if float(a.get("at") or 0) <= start + 0.05), None)
        if cur is not None and cur.get("action") not in _FREE:
            continue  # talking while they work
        if any(start < float(a.get("at") or 0) < min(end, start + 0.6) for a in acts):
            continue
        said = {"at": round(max(0.0, start - 0.1), 2), "action": "talk"}
        if cur is not None:
            said |= {k: cur[k] for k in ("target", "expression") if cur.get(k)}
            if float(cur.get("at") or 0) >= said["at"] - 0.05:
                cur["action"] = "talk"
                continue
        acts.append(said)
        acts.sort(key=lambda a: float(a.get("at") or 0))
    layer["actions"] = acts


def script_of(plan: Any, index: int, take: dict[str, Any] | None) -> list[dict[str, Any]]:
    """For the director: who is heard when, in seconds from the start of the scene."""

    told = of(plan, index)
    spans = [(t["start"], t["seconds"]) for t in (take or {}).get("turns") or []]
    if len(spans) != len(told):
        at, spans = 0.0, []
        for t in told:
            length = max(0.5, len(t.text.split()) / voice.TARGET_WPS)
            spans.append((at, length))
            at += length + GAP
    return [
        {"at": round(a + 0.15, 1), "until": round(a + s + 0.15, 1), "who": t.who, "words": t.text}
        | ({"how": t.how} if t.how else {})
        for t, (a, s) in zip(told, spans, strict=True)
    ]
