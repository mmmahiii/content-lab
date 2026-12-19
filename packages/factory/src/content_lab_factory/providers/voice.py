"""Narration: a natural voice reads a reel's spoken lines (Gemini text-to-speech).

One short request per beat, so each beat's audio length is known exactly and scenes can be
timed to the voice. Audio costs about 25 tokens a second, so a 30-second narration is
roughly 750 audio tokens: about 1.5p at preview prices, well inside the 10p reel limit.
"""

from __future__ import annotations

import base64
import io
import re
import threading
import wave
from dataclasses import dataclass
from typing import Any

from content_lab_factory.providers import gemini

# Newest first. A model the key can't use is skipped for the next one.
# Gemini 3.8 TTS is current (the 3.1 preview and 2.5 previews are being retired); the lite
# model is the cheaper fallback, the old preview the last resort.
MODELS = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview")
# USD per million tokens: (text in, audio out). Google hasn't published 3.8 TTS prices yet:
# use the 3.1 preview's, which is the safe (higher) side for the spending limits.
PRICES = {
    "gemini-3.8-flash-tts": (1.00, 20.00),
    "gemini-3.8-flash-lite-tts": (1.00, 20.00),
    "gemini-3.1-flash-tts-preview": (1.00, 20.00),
}
AUDIO_TOKENS_PER_S = 25
SAMPLE_RATE = 24000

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


def estimate_usd(text: str, model: str = MODELS[0]) -> float:
    """A generous estimate: about 2.6 words a second of speech, plus the prompt."""

    words = max(1, len(text.split()))
    seconds = words / 2.6 + 0.6
    text_in, audio_out = PRICES.get(model, PRICES[MODELS[0]])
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
                http_options={"api_version": "v1beta", "timeout": 90_000},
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
        candidates = list(self.models)  # this call's own list: other calls may be pruning
        for n, model in enumerate(candidates):
            try:
                result = gemini.request(
                    lambda model=model: self.client.interactions.create(
                        model=model,
                        input=[{"type": "user_input", "content": [item]}],
                        response_format={"type": "audio"},
                        generation_config={"speech_config": [{"voice": voice}]},
                        store=False,
                        timeout=60,
                    ),
                    deadline=90,
                )
            except Exception as exc:  # try the next model, then give up
                last = exc
                if _unknown_model(exc) and n + 1 < len(candidates):
                    with self._lock:  # don't ask for it again this session
                        if model in self.models and len(self.models) > 1:
                            self.models.remove(model)
                    continue
                raise VoiceError(f"narration failed: {str(exc)[:300]}") from exc
            audio, mime = _audio(result)
            if audio is None:
                last = VoiceError("the voice model returned no audio")
                continue
            wav = audio if audio[:4] == b"RIFF" else _wav(audio, _rate(mime))
            seconds = wav_seconds(wav)
            used = _input_tokens(result)
            text_in, audio_out = PRICES.get(model, PRICES[MODELS[0]])
            cost = (seconds * AUDIO_TOKENS_PER_S * audio_out + used * text_in) / 1_000_000
            return Spoken(wav=wav, seconds=seconds, model=model, cost_usd=cost, input_tokens=used)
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


def mouth_envelope(
    wav_path: Any, *, seconds: float, offset: float = 0.15, fps: int = 30
) -> list[float]:
    """How open a speaking character's mouth is on each frame of its scene (0..1), from the
    narration's loudness: real lip movement instead of a looping flap."""

    import numpy as np

    with wave.open(str(wav_path)) as w:
        rate = w.getframerate()
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float)
        if w.getnchannels() > 1:
            pcm = pcm.reshape(-1, w.getnchannels()).mean(axis=1)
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
