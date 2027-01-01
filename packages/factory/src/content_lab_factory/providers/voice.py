"""Narration: a natural voice reads a reel's spoken lines (Gemini text-to-speech).

One short request per beat, so each beat's audio length is known exactly and scenes can be
timed to the voice. Audio costs about 25 tokens a second, so a 30-second narration is
roughly 750 audio tokens: about 1p.
"""

from __future__ import annotations

import base64
import io
import re
import threading
import time
import wave
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from content_lab_factory.providers import connection, gemini
from content_lab_factory.providers.llm import NoConnection

# Newest first. A model the key can't use is skipped for the next one.
# Gemini 3.8 TTS is current (the 3.1 preview and 2.5 previews are being retired); the lite
# model is the cheaper fallback, the old preview the last resort.
MODELS = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview")
# USD per million tokens: (text in, audio out), from Google's price list on 2026-12-30. The 3.8 models
# are half price until the end of 2026.
PRICES = {
    "gemini-3.8-flash-tts": (1.00, 18.00),
    "gemini-3.8-flash-lite-tts": (1.00, 12.00),
    "gemini-3.1-flash-tts-preview": (1.00, 20.00),
}
HALF_PRICE_UNTIL = datetime(2027, 1, 1, tzinfo=UTC)


def prices(model: str, at: datetime | None = None) -> tuple[float, float]:
    """What a million tokens of text in and of audio out cost now."""

    text_in, audio_out = PRICES.get(model, PRICES["gemini-3.1-flash-tts-preview"])
    if model.startswith("gemini-3.8-") and (at or datetime.now(UTC)) < HALF_PRICE_UNTIL:
        return text_in / 2, audio_out / 2
    return text_in, audio_out


AUDIO_TOKENS_PER_S = 25
SAMPLE_RATE = 24000
# Reels are spoken at a brisk social pace (Mahi 2026-12-20: "the speech is really slow").
# A take slower than SLOWEST words a second is tightened towards TARGET, pitch kept.
PACE = "brisk, energetic social-video pace, about 3 words a second, no long pauses"
# The same pace for a quiet, low-key look: quick, without being told to sound excited.
CALM_PACE = "brisk pace, about 3 words a second, no long pauses"
# Words that land on screen as they are said drag at that pace: Mahi called REEL_0082 (2.9 words a
# second, a fifth of it silence) too slow, REEL_0085 (4.2) "a bit too fast", and liked REEL_0079 (3.2).
# Their own example is 3.2 as well. Listeners take in most at about 150 to 190 words a minute and trust
# a voice less once it is much faster (doi 10.1007/s10919-024-00477-6); 3.3 is 198.
QUICK_PACE = "quick and sure, about 3.3 words a second, only a short breath between sentences, never rushed"
QUICK_WPS = 3.3
QUICK_BAND = 0.05  # how far a take may be from it, either way
QUICK_PAUSE = 0.25
# What counts as silence in a take (dBFS), and how much of a silence next to a word is never touched.
SILENT_AT_LEAST, SILENT_AT_MOST, LEFT = -62.0, -46.0, 0.08
MAX_SLOWDOWN = 0.8
SLOWEST_WPS = 2.7
TARGET_WPS = 3.0
MAX_SPEEDUP = 1.35
# A dropped connection is common when several lines record at once. Without another go, one
# lost line silenced the whole reel (REEL_0039). A repeat costs about 0.2p at most.
DROPPED_WAITS_S = (1, 4)
# A line takes a few seconds, so one that is still out after this isn't coming. It is asked for once
# more; the lost request may be billed.
ANSWER_S = 45
# Google allows 100 lines a day for each voice model below its $100 tier, counted from midnight in
# California (ai.google.dev/gemini-api/docs/rate-limits). REEL_0090 and REEL_0091 ran into it, and the
# SDK slept on the "try again tomorrow" answer inside the call, so all the app saw was silence.
# Being refused costs nothing, so a full model is asked again after an hour.
FULL_FOR_S = 3600
FULL = "today's limit for recording voices is used up; it starts again at midnight in California (8am in the UK)"
_full_since: dict[str, float] = {}
# Its own workers: a line that hangs must not hold up the pictures, nor they the lines.
_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="gemini-voice")

# Prebuilt voices that suit a narrator, with the feel Google describes for each.
VOICES = {
    "Puck": "upbeat",
    "Achird": "friendly",
    "Sulafat": "warm",
    "Zubenelgenubi": "casual",
    "Sadachbia": "lively",
    "Charon": "informative",
    "Kore": "firm",
    "Aoede": "breezy",
    "Laomedeia": "upbeat",
    "Algieba": "smooth",
    "Iapetus": "clear",
    "Fenrir": "excitable",
}


class VoiceError(RuntimeError):
    """No narration could be made; the reel goes out with captions only."""


@dataclass
class Spoken:
    wav: bytes
    seconds: float
    model: str
    cost_usd: float
    input_tokens: int = 0


def estimate_usd(text: str, model: str | None = None) -> float:
    """A generous estimate: about 2.6 words a second of speech, plus the prompt.

    Without a model it is the dearest of them, since any may take over when another is full,
    and what is set aside for a line has to cover the one that ends up speaking it.
    """

    if model is None:
        return max(estimate_usd(text, one) for one in MODELS)
    words = max(1, len(text.split()))
    seconds = words / 2.6 + 0.6
    text_in, audio_out = prices(model)
    return (seconds * AUDIO_TOKENS_PER_S * audio_out + (words * 2 + 60) * text_in) / 1_000_000


class GeminiVoice:
    name = "gemini"

    def __init__(self, api_key: str, models: tuple[str, ...] = MODELS, client: Any = None):
        self._api_key = api_key
        self._client = client
        self.models = list(models)
        self._lock = threading.Lock()

    @property
    def client(self) -> Any:
        if self._client is None:
            from google import genai

            # The speech models are only served on the v1beta API (v1 answers 404).
            self._client = genai.Client(
                api_key=self._api_key,
                http_options={
                    "api_version": "v1beta",
                    "timeout": 90_000,
                    # Its own retries would sleep as long as the answer says, a whole day included.
                    "retry_options": {"attempts": 1},
                },
            )
        return self._client

    def speak(self, text: str, *, voice: str = "Puck", style: str = "") -> Spoken:
        text = " ".join(text.split())
        if not text:
            raise VoiceError("nothing to say")
        item: dict[str, Any] = {"type": "text", "text": text}
        if style:
            item["annotations"] = [{"type": "speech_metadata", "style": style[:200]}]
        last: Exception | None = None
        lost = 0
        # This call's own list: other calls may be pruning.
        candidates = [m for m in list(self.models) if not _full(m)]
        if not candidates:
            raise VoiceError(FULL)
        for n, model in enumerate(candidates):
            try:

                def ask(model: str = model) -> Any:
                    return connection.reach(lambda: _through_drops(
                        lambda: gemini.request(
                            lambda: self.client.interactions.create(
                                model=model,
                                input=[{"type": "user_input", "content": [item]}],
                                response_format={"type": "audio"},
                                generation_config={"speech_config": [{"voice": voice}]},
                                store=False,
                                timeout=ANSWER_S - 5,
                            ),
                            deadline=ANSWER_S,
                            pool=_pool,
                        )
                    ))

                try:
                    result = ask()
                except Exception as exc:
                    if not _no_answer(exc):
                        raise
                    lost += not isinstance(exc, gemini.SlotsBusy)  # that one was never sent
                    result = ask()
            except Exception as exc:  # try the next model, then give up
                last = exc
                if connection.never_left(exc):
                    raise NoConnection(connection.MESSAGE) from exc
                if gemini.is_used_up(exc):
                    _full_since[model] = time.monotonic()
                    if n + 1 < len(candidates):
                        continue  # each model has a limit of its own
                    raise VoiceError(FULL) from exc
                if _unknown_model(exc) and n + 1 < len(candidates):
                    with self._lock:  # don't ask for it again this session
                        if model in self.models and len(self.models) > 1:
                            self.models.remove(model)
                    continue
                raise VoiceError(f"narration failed: {str(exc)[:300] or type(exc).__name__}") from exc
            audio, mime = _audio(result)
            if audio is None:
                last = VoiceError("the voice model returned no audio")
                continue
            wav = audio if audio[:4] == b"RIFF" else _wav(audio, _rate(mime))
            seconds = wav_seconds(wav)
            used = _input_tokens(result)
            text_in, audio_out = prices(model)
            cost = (seconds * AUDIO_TOKENS_PER_S * audio_out + used * text_in) / 1_000_000
            return Spoken(wav=wav, seconds=seconds, model=model, cost_usd=cost * (1 + lost), input_tokens=used)
        raise VoiceError(f"narration failed: {last}")


def build_voice(config: Any) -> GeminiVoice | None:
    key = getattr(config, "gemini_key", None)
    return GeminiVoice(api_key=key) if key else None


def pick_voice(seed: str) -> str:
    """A stable narrator for a page (or reel) so a page keeps one recognisable voice."""

    import hashlib

    names = list(VOICES)
    return names[int(hashlib.sha256(seed.encode()).hexdigest(), 16) % len(names)]


def wav_seconds(wav: bytes) -> float:
    with wave.open(io.BytesIO(wav)) as w:
        return w.getnframes() / float(w.getframerate() or SAMPLE_RATE)


def _wav(pcm: bytes, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def _rate(mime: str | None) -> int:
    found = re.search(r"rate=(\d+)", mime or "")
    return int(found[1]) if found else SAMPLE_RATE


def _through_drops(call: Callable[[], Any]) -> Any:
    for wait in (*DROPPED_WAITS_S, None):
        try:
            return call()
        except Exception as exc:
            if wait is None or not _dropped(exc):
                raise
        time.sleep(wait)
    raise AssertionError("unreachable")


def _full(model: str) -> bool:
    since = _full_since.get(model)
    return since is not None and time.monotonic() - since < FULL_FOR_S


def _no_answer(exc: Exception) -> bool:
    return isinstance(exc, (TimeoutError, gemini.SlotsBusy)) or bool(
        re.search(r"time[d ]*out|timeout|deadline", f"{type(exc).__name__} {exc}", re.IGNORECASE)
    )


def _dropped(exc: Exception) -> bool:
    """The connection broke before an answer arrived (not a refusal, limit or timeout)."""

    if getattr(exc, "status_code", None):
        return False
    return bool(
        re.search(
            r"server disconnected|connection (?:error|reset|aborted|closed)|remoteprotocolerror"
            r"|forcibly closed|getaddrinfo",
            f"{type(exc).__name__} {exc} {exc.__cause__ or ''}",
            re.IGNORECASE,
        )
    )


def _unknown_model(exc: Exception) -> bool:
    status = str(getattr(exc, "status_code", "") or getattr(exc, "code", ""))
    return status == "404" or bool(
        re.search(r"not found|not supported|unknown model|invalid model", str(exc), re.IGNORECASE)
    )


def _audio(result: Any) -> tuple[bytes | None, str | None]:
    for step in reversed(getattr(result, "steps", None) or []):
        for item in getattr(step, "content", None) or []:
            if getattr(item, "type", None) == "audio" and getattr(item, "data", None):
                data = item.data
                raw = data if isinstance(data, bytes) else base64.b64decode(data)
                return raw, getattr(item, "mime_type", None)
    audio = getattr(result, "output_audio", None)
    if audio is not None and getattr(audio, "data", None):
        data = audio.data
        raw = data if isinstance(data, bytes) else base64.b64decode(data)
        return raw, getattr(audio, "mime_type", None)
    return None, None


def _input_tokens(result: Any) -> int:
    usage = getattr(result, "usage", None)
    return int(getattr(usage, "total_input_tokens", 0) or 0)


def without_dead_air(wav: bytes, *, pauses: float | None = None) -> bytes:
    """The take without the silence around it, and with no silence in it longer than ``pauses``.

    ffmpeg's silenceremove did this until 1 January 2027. Older ffmpegs cut into the words with it: a take began in the
    middle of its first sound, and words stopped dead with a click ("the prophetspth", Mahi on REEL_0114). Here only
    what is silent for long is touched, never the first or last ``LEFT`` of a silence, and every join is blended.
    """

    import numpy as np

    with wave.open(io.BytesIO(wav)) as w:
        rate, channels, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        frames = w.readframes(w.getnframes())
    if width != 2:
        return wav
    x = np.frombuffer(frames[: len(frames) // (2 * channels) * 2 * channels], dtype="<i2").astype(np.float64)
    if channels > 1:
        x = x.reshape(-1, channels).mean(axis=1)
    hop = max(1, rate // 100)
    n = len(x) // hop
    if n < 3:
        return wav
    loud = 10 * np.log10(np.mean((x[: n * hop] / 32768).reshape(n, hop) ** 2, axis=1) + 1e-9)
    # Silence is what is about as quiet as the quietest parts. An "f" or an "s" at the edge of a word is soft, not silent.
    limit = min(SILENT_AT_MOST, max(SILENT_AT_LEAST, float(np.percentile(loud, 5)) + 8))
    on = np.flatnonzero(loud > limit)
    if not len(on):
        return wav
    first, last = max(0, on[0] * hop - int(0.05 * rate)), min(len(x), (on[-1] + 1) * hop + int(0.08 * rate))
    parts, at = [], first
    if pauses:
        keep = max(int(pauses * rate / 2), int(LEFT * rate))
        for a, b in zip(on[:-1] + 1, on[1:], strict=True):  # a silence between two sounds
            if (b - a) * hop > 2 * keep + rate // 50:
                parts.append(x[at : a * hop + keep])
                at = b * hop - keep
    parts.append(x[at:last])
    blend = rate // 100
    out = parts[0].copy()
    for part in parts[1:]:
        up = np.linspace(0, 1, blend)
        out = np.concatenate([out[:-blend], out[-blend:] * (1 - up) + part[:blend] * up, part[blend:]])
    edge = min(rate // 200, len(out) // 2)
    out[:edge] *= np.linspace(0, 1, edge)
    out[len(out) - edge :] *= np.linspace(1, 0, edge)
    return _wav(np.clip(np.round(out), -32768, 32767).astype("<i2").tobytes(), rate)


def tighten(
    wav: bytes, text: str, *, ffmpeg: str = "ffmpeg", hurry: bool = True, pace: float | None = None,
    quick: bool = False,
) -> bytes:  # fmt: skip
    """Trim dead air at both ends and speed up a slow take (pitch unchanged).

    ``hurry`` off only trims: "no." takes as long as it takes. ``pace``: the words a second of the
    reel's own style, instead of the usual ones. ``quick`` also shortens the silences inside the
    take, and without a pace of its own brings it to about QUICK_WPS, whether it was slower or faster.

    Returns the take unchanged when it is already brisk or ffmpeg isn't there.
    """

    import subprocess

    words = len(re.findall(r"[\w'’]+", text))
    seconds = wav_seconds(wav)
    if not words or seconds <= 0:
        return wav
    # Measure the pace on the speech itself, not on leading/trailing silence.
    try:
        trimmed = without_dead_air(wav, pauses=QUICK_PAUSE if quick else None)
        speech = wav_seconds(trimmed)
    except (wave.Error, EOFError, ValueError):
        return wav
    if speech <= 0.3:
        return wav
    wps = words / speech
    slowest, target = (SLOWEST_WPS, TARGET_WPS)
    if pace:
        slowest, target = pace * 0.92, pace
    elif quick:
        slowest, target = QUICK_WPS * (1 - QUICK_BAND), QUICK_WPS
    factor = 1.0 if wps >= slowest or not hurry else min(MAX_SPEEDUP, target / wps)
    if quick and not pace and hurry and wps > QUICK_WPS * (1 + QUICK_BAND):
        factor = max(MAX_SLOWDOWN, target / wps)
    if abs(factor - 1) <= 0.001:
        return trimmed
    try:
        out = subprocess.run(
            [
                ffmpeg,
                "-v",
                "error",
                "-i",
                "pipe:0",
                "-af",
                f"atempo={factor:.3f}",
                "-ar",
                str(SAMPLE_RATE),
                "-ac",
                "1",
                "-f",
                "wav",
                "pipe:1",
            ],
            input=trimmed,
            capture_output=True,
            check=True,
            timeout=60,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return trimmed
    return _plain_wav(out) if out[:4] == b"RIFF" else trimmed


def _plain_wav(data: bytes) -> bytes:
    """ffmpeg writes streaming WAV headers (unknown size); rewrite as a normal file."""

    import numpy as np

    with wave.open(io.BytesIO(data)) as w:
        rate, channels, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        frames = w.readframes(w.getnframes())
    if width != 2:
        return data
    pcm = np.frombuffer(frames[: len(frames) // 2 * 2], dtype="<i2")
    return _wav(pcm.tobytes(), rate) if channels == 1 else data


def _samples(wav_path: Any) -> tuple[Any, int]:
    import numpy as np

    with wave.open(str(wav_path)) as w:
        rate = w.getframerate()
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float)
        if w.getnchannels() > 1:
            pcm = pcm.reshape(-1, w.getnchannels()).mean(axis=1)
    return pcm, rate


def pauses(wav_path: Any) -> list[tuple[float, float]]:
    """The silences in a take of 0.12 s or more, as (begin, end) in seconds."""

    import numpy as np

    pcm, rate = _samples(wav_path)
    hop = rate // 100
    count = len(pcm) // hop
    if count < 12:
        return []
    loud = np.sqrt((pcm[: count * hop].reshape(count, hop) ** 2).mean(axis=1))
    loud = np.convolve(loud, np.ones(3) / 3, "same")
    quiet = loud < max(np.percentile(loud, 90) * 0.08, np.percentile(loud, 5) * 1.6)
    edges = np.flatnonzero(np.diff(np.concatenate(([0], quiet.astype(int), [0]))))
    out: list[tuple[float, float]] = []
    for a, b in edges.reshape(-1, 2) / 100:
        # A click or a breath inside a pause doesn't end it.
        if out and a - out[-1][1] < 0.04:
            out[-1] = (out[-1][0], float(b))
        else:
            out.append((float(a), float(b)))
    return [(a, b) for a, b in out if b - a >= 0.12]


def mouth_envelope(
    wav_path: Any, *, seconds: float, offset: float = 0.15, fps: int = 30
) -> list[float]:
    """How open a speaking character's mouth is on each frame of its scene (0..1), from the
    narration's loudness: real lip movement instead of a looping flap."""

    import numpy as np

    pcm, rate = _samples(wav_path)
    frames = max(1, round(seconds * fps))
    hop = rate / fps
    out = []
    for f in range(frames):
        t = f / fps - offset
        if t < 0:
            out.append(0.0)
            continue
        a, b = int(t * rate), int(t * rate + hop)
        chunk = pcm[a:b]
        out.append(float(np.sqrt(np.mean(chunk**2))) if len(chunk) else 0.0)
    peak = max(out) or 1.0
    # Gentle curve so quiet syllables still move the lips; closed under a noise floor.
    return [round(min(1.0, (v / peak) ** 0.6), 2) if v / peak > 0.06 else 0.0 for v in out]
