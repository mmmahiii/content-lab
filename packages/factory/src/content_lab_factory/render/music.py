"""Free, generated background music: soft chords, a gentle arpeggio and room reverb.

Every reel gets a short piece in a major key, written fresh for its length and tempo, so
there is never a licence question and nothing is paid for. The tempo also sets the reel's
beat grid: cuts land on the beat (see :func:`beat_seconds`).

Styles are moods, not genres: each is a key, tempo, chord loop and a set of parts. Nothing
here is a drone or a minor-key sine wave (the old pad read as creepy).
"""

from __future__ import annotations

import hashlib
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SAMPLE_RATE = 48_000


@dataclass(frozen=True)
class Style:
    bpm: int
    key: int  # MIDI note of the key's root (around middle C)
    chords: tuple[tuple[int, ...], ...]  # semitones from the root, one chord per bar
    keys: float = 1.0  # electric-piano chords
    arp: float = 0.0  # soft bell arpeggio on eighths
    pad: float = 0.0  # warm sustained pad
    bass: float = 0.45
    drums: float = 0.0  # lo-fi kit
    vinyl: float = 0.0  # crackle
    brightness: float = 5200.0  # low-pass for the mix, Hz
    reverb: float = 0.28  # wet amount


_I = (0, 4, 7, 11, 14)  # maj9
_vi = (-3, 0, 4, 7, 11)  # m9
_IV = (-7, -3, 0, 4, 7)  # maj9 (inversion)
_V = (-5, 0, 2, 5, 9)  # sus / 11
_ii = (-10, -7, -3, 0, 4)  # m9
_iii = (-8, -5, -1, 2, 7)  # m7

STYLES: dict[str, Style] = {
    # Warm, romantic, unhurried: Rhodes chords with a quiet bell line.
    "soft": Style(bpm=78, key=62, chords=(_I, _vi, _IV, _V), keys=1.0, arp=0.35, pad=0.25),
    # Bedroom lo-fi: swung kit, vinyl, mellow keys.
    "lofi": Style(
        bpm=84,
        key=63,
        chords=(_ii, _V, _I, _vi),
        keys=1.0,
        arp=0.15,
        pad=0.15,
        drums=0.75,
        vinyl=0.5,
        brightness=4200,
        reverb=0.22,
    ),
    # Floaty and airy: pad-led with a slow bell arpeggio.
    "dreamy": Style(
        bpm=70,
        key=64,
        chords=(_I, _iii, _vi, _IV),
        keys=0.55,
        arp=0.55,
        pad=0.7,
        bass=0.45,
        brightness=6000,
        reverb=0.38,
    ),
    # Light and bouncy: brighter, quicker, soft kit.
    "playful": Style(
        bpm=100,
        key=65,
        chords=(_I, _V, _vi, _IV),
        keys=0.9,
        arp=0.6,
        pad=0.1,
        drums=0.55,
        brightness=7000,
        reverb=0.2,
    ),
    # Swelling and emotional: piano-like keys over strings-like pad, no drums.
    "cinematic": Style(
        bpm=72,
        key=60,
        chords=(_vi, _IV, _I, _V),
        keys=0.8,
        arp=0.3,
        pad=0.85,
        bass=0.7,
        brightness=5600,
        reverb=0.36,
    ),
}

_MOOD_WORDS: list[tuple[tuple[str, ...], str]] = [
    (("lofi", "lo-fi", "chill", "cosy", "cozy", "study", "rain", "night in"), "lofi"),
    (("dream", "airy", "float", "ethereal", "morning", "soft light"), "dreamy"),
    (("playful", "fun", "upbeat", "happy", "bright", "funny", "cheeky", "energetic"), "playful"),
    (("cinematic", "emotional", "epic", "nostalgic", "memory", "sentimental"), "cinematic"),
]


def style_for(mood: str) -> str:
    """The style name for a mood phrase (soft is the default for anything romantic/calm)."""

    words = mood.lower().strip()
    if words in STYLES:
        return words
    for keys, name in _MOOD_WORDS:
        if any(k in words for k in keys):
            return name
    return "soft"


def beat_seconds(style: str) -> float:
    return 60.0 / STYLES[style_for(style)].bpm


def _midi_hz(note: float) -> float:
    return 440.0 * 2 ** ((note - 69) / 12)


def _env(n: int, attack: float, decay: float) -> np.ndarray:
    t = np.arange(n) / SAMPLE_RATE
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-t / max(decay, 1e-4))


def _keys_note(freq: float, seconds: float, rng: np.random.Generator) -> np.ndarray:
    """Electric-piano-ish tone: soft fundamental, quickly fading upper partials, slow tremolo."""

    n = int(seconds * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    out = np.zeros(n)
    for k, (amp, dec) in enumerate(
        ((1.0, 1.6), (0.45, 0.8), (0.22, 0.4), (0.1, 0.25), (0.05, 0.15)), start=1
    ):
        detune = 1 + rng.uniform(-0.0012, 0.0012)
        out += amp * np.sin(2 * np.pi * freq * k * detune * t) * np.exp(-t / dec)
    out *= np.clip(t / 0.012, 0, 1)
    out *= 1 + 0.08 * np.sin(2 * np.pi * 4.6 * t)
    tail = min(int(0.08 * SAMPLE_RATE), n)
    out[-tail:] *= np.linspace(1, 0, tail)
    return out


def _bell_note(freq: float, seconds: float) -> np.ndarray:
    n = int(seconds * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    tone = np.sin(2 * np.pi * freq * t) + 0.18 * np.sin(2 * np.pi * freq * 3.01 * t) * np.exp(
        -t / 0.15
    )
    return tone * _env(n, 0.004, 0.55)


def _pad_chord(freqs: list[float], seconds: float) -> np.ndarray:
    n = int(seconds * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    out = np.zeros(n)
    for f in freqs:
        for det in (-0.004, 0.0, 0.004):
            # A few odd/even harmonics: warm, string-like, never buzzy.
            for h, amp in ((1, 1.0), (2, 0.28), (3, 0.12), (4, 0.05)):
                out += amp * np.sin(2 * np.pi * f * h * (1 + det) * t + h * det * 50)
    attack = np.clip(t / min(0.9, seconds / 2), 0, 1) ** 2
    release = np.clip((seconds - t) / min(0.9, seconds / 2), 0, 1)
    return out * attack * release / (len(freqs) * 3)


def _kick(seconds: float = 0.4) -> np.ndarray:
    n = int(seconds * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    freq = 45 + 70 * np.exp(-t / 0.04)
    phase = 2 * np.pi * np.cumsum(freq) / SAMPLE_RATE
    return np.sin(phase) * np.exp(-t / 0.16)


def _noise_hit(rng: np.random.Generator, seconds: float, decay: float, cutoff: float) -> np.ndarray:
    n = int(seconds * SAMPLE_RATE)
    noise = _lowpass(rng.standard_normal(n), cutoff)
    return noise * _env(n, 0.002, decay)


def _lowpass(x: np.ndarray, cutoff: float, *, high: float = 0.0) -> np.ndarray:
    """Smooth spectral low-pass (and optional high-pass) for a whole signal."""

    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1 / SAMPLE_RATE)
    gain = 1 / np.sqrt(1 + (freqs / max(cutoff, 1)) ** 4)
    if high:
        gain *= 1 - 1 / np.sqrt(1 + (freqs / high) ** 4)
    return np.fft.irfft(spec * gain, n=len(x))


def _reverb(x: np.ndarray, rng: np.random.Generator, seconds: float = 2.2) -> np.ndarray:
    n = int(seconds * SAMPLE_RATE)
    t = np.arange(n) / SAMPLE_RATE
    ir = rng.standard_normal(n) * np.exp(-t / (seconds / 6.9))
    ir = _lowpass(ir, 3200)
    ir[: int(0.012 * SAMPLE_RATE)] = 0  # a little pre-delay
    ir /= np.sqrt(np.sum(ir**2)) + 1e-9
    size = len(x) + n
    wet = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[: len(x)]
    return wet


def _add(buf: np.ndarray, sound: np.ndarray, at: float, gain: float) -> None:
    i = int(at * SAMPLE_RATE)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(sound))
    buf[i:j] += gain * sound[: j - i]


def compose(style_name: str, duration: float, *, seed: str = "") -> np.ndarray:
    """A stereo piece (n x 2 float array, about -1..1) of exactly ``duration`` seconds."""

    style = STYLES[style_for(style_name)]
    rng = np.random.default_rng(
        int(hashlib.sha256(f"{seed}|{style_name}".encode()).hexdigest(), 16) % 2**32
    )
    beat = 60.0 / style.bpm
    bar = 4 * beat
    tail = 1.6
    n = int((duration + tail) * SAMPLE_RATE)
    keys = np.zeros(n)
    arp = np.zeros(n)
    pad = np.zeros(n)
    bass = np.zeros(n)
    drums = np.zeros(n)
    # Start part-way into the loop sometimes, so reels on the same style differ.
    offset = int(rng.integers(0, len(style.chords)))
    bars = int(np.ceil(duration / bar)) + 1
    for b in range(bars):
        start = b * bar
        chord = style.chords[(b + offset) % len(style.chords)]
        notes = [style.key + s for s in chord]
        # Keys: chord on the one (lightly strummed), a softer re-hit on beat 3.
        for hit, gain in ((0.0, 1.0), (2.0, 0.55)):
            for i, note in enumerate(notes[1:] if hit else notes):
                _add(
                    keys,
                    _keys_note(_midi_hz(note), bar * 0.9, rng),
                    start + hit * beat + i * 0.018,
                    gain * 0.16,
                )
        # Bass: root an octave or two down on 1 and the and-of-3.
        root = _midi_hz(style.key + chord[0] - 24 + (12 if chord[0] < -6 else 0))
        for at, length, gain in ((0, 2.3, 1.0), (2.5, 1.3, 0.6)):
            n_b = int(length * beat * SAMPLE_RATE)
            tb = np.arange(n_b) / SAMPLE_RATE
            tone = np.sin(2 * np.pi * root * tb) + 0.15 * np.sin(4 * np.pi * root * tb)
            _add(bass, tone * _env(n_b, 0.02, length * beat * 0.7), start + at * beat, gain * 0.32)
        # Pad: the chord held for the bar, an octave down for warmth.
        if style.pad:
            _add(pad, _pad_chord([_midi_hz(x - 12) for x in notes[:4]], bar + 0.6), start, 0.55)
        # Arpeggio: chord tones up an octave on eighths, sparse and gentle.
        if style.arp:
            pattern = [notes[i % len(notes)] + 12 for i in (0, 2, 3, 4, 2, 3, 1, 4)]
            for e, note in enumerate(pattern):
                if rng.random() < 0.72:
                    swing = 0.06 * beat if e % 2 else 0.0
                    _add(
                        arp,
                        _bell_note(_midi_hz(note), beat * 1.5),
                        start + e * beat / 2 + swing,
                        0.07 + 0.03 * rng.random(),
                    )
        if style.drums:
            k = _kick()
            for at in (0, 2.5) if b % 2 else (0, 1.75, 2.5):
                _add(drums, k, start + at * beat, 0.55)
            for at in (1, 3):
                snare = _noise_hit(rng, 0.25, 0.07, 2600)
                snare[: int(0.12 * SAMPLE_RATE)] += 0.3 * _keys_note(185, 0.12, rng)
                _add(drums, snare, start + at * beat + 0.02, 0.22)
            for e in range(8):
                hat = _noise_hit(rng, 0.06, 0.018, 9000)
                hat = _lowpass(hat, 12000, high=6000)
                swing = 0.08 * beat if e % 2 else 0.0
                _add(drums, hat, start + e * beat / 2 + swing, 0.09 if e % 2 else 0.13)
    dry = (
        style.keys * keys
        + style.arp * 2.4 * arp
        + style.pad * pad
        + style.bass * bass
        + style.drums * _lowpass(drums, 7000)
    )
    left_rng, right_rng = (
        np.random.default_rng(rng.integers(1 << 30)),
        np.random.default_rng(rng.integers(1 << 30)),
    )
    music_l = dry + style.reverb * 2.2 * _reverb(dry - style.drums * drums * 0.6, left_rng)
    music_r = dry + style.reverb * 2.2 * _reverb(dry - style.drums * drums * 0.6, right_rng)
    # Slight stereo width: arp and keys lean opposite ways.
    music_l += 0.15 * style.arp * arp
    music_r += 0.15 * style.keys * keys * 0.5
    out = np.stack([music_l, music_r], axis=1)
    if style.vinyl:
        crackle = np.zeros(n)
        pops = rng.random(n) < 7 / SAMPLE_RATE
        crackle[pops] = rng.uniform(-1, 1, pops.sum())
        hiss = _lowpass(rng.standard_normal(n), 2500, high=300) * 0.02
        noise = (_lowpass(crackle, 5000) * 0.35 + hiss) * style.vinyl
        out += noise[:, None]
    for ch in range(2):
        out[:, ch] = _lowpass(out[:, ch], style.brightness, high=35)
    out = out[: int(duration * SAMPLE_RATE)]
    # Fade in over a beat, out over the last 1.2s.
    m = len(out)
    fade_in = min(int(beat * SAMPLE_RATE * 0.5), m)
    out[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
    fade_out = min(int(1.2 * SAMPLE_RATE), m)
    out[m - fade_out :] *= np.linspace(1, 0, fade_out)[:, None] ** 1.5
    peak = np.max(np.abs(out)) or 1.0
    out = np.tanh(out / peak * 1.1) / np.tanh(1.1) * 0.89
    return out


def write_wav(samples: np.ndarray, out: Path) -> Path:
    data = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(data.tobytes())
    return out


def generated_music(
    mood: str, duration: float, out: Path, *, seed: str = "", ffmpeg: str = "ffmpeg"
) -> Path:
    """Compose, then level to streaming loudness with ffmpeg (same as bank tracks)."""

    import subprocess

    raw = write_wav(compose(mood, duration, seed=seed), out.with_suffix(".raw.wav"))
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-i",
            str(raw),
            "-af",
            "loudnorm=I=-17:TP=-1.5:LRA=9",
            "-ar",
            str(SAMPLE_RATE),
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
