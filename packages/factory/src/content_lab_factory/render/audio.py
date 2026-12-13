"""The reel's soundtrack: a track from the bank (trimmed, faded, levelled) or a generated pad."""

from __future__ import annotations

import subprocess
from pathlib import Path

SAMPLE_RATE = 48_000

# Root frequency and chord (semitones) per mood word.
_MOODS: list[tuple[tuple[str, ...], float, tuple[int, ...]]] = [
    (("dramatic", "dark", "tense", "mysterious", "secret"), 146.83, (0, 3, 7, 10)),
    (("upbeat", "energetic", "happy", "playful", "fun"), 196.0, (0, 4, 7, 12)),
    (("sad", "melancholy", "nostalgic"), 164.81, (0, 3, 7, 14)),
]
_DEFAULT = (220.0, (0, 4, 7, 11))  # soft, romantic, warm, luxury


def pad_chord(mood: str) -> tuple[float, tuple[int, ...]]:
    words = mood.lower()
    for keys, root, chord in _MOODS:
        if any(k in words for k in keys):
            return root, chord
    return _DEFAULT


def generated_pad(mood: str, duration: float, out: Path, ffmpeg: str = "ffmpeg") -> Path:
    root, chord = pad_chord(mood)
    voices = [
        f"{0.11 / (1 + i * 0.35):.3f}*sin(2*PI*{root * 2 ** (s / 12):.3f}*t)"
        for i, s in enumerate(chord)
    ]
    shimmer = f"0.02*sin(2*PI*{root * 4:.3f}*t)*(0.5+0.5*sin(2*PI*0.25*t))"
    expr = "(" + "+".join(voices) + f"+{shimmer})*(0.75+0.25*sin(2*PI*0.18*t))"
    fade_out = max(duration - 1.2, 0.1)
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"aevalsrc={expr}|{expr}:s={SAMPLE_RATE}:d={duration:.3f}",
            "-af",
            f"lowpass=f=2400,afade=t=in:d=0.8,afade=t=out:st={fade_out:.3f}:d=1.2,volume=1.6",
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "2",
            str(out),
        ],
        check=True,
        capture_output=True,
        timeout=120,
    )
    return out


def fit_track(
    track: Path,
    duration: float,
    out: Path,
    *,
    section: str = "start",
    track_length: float | None = None,
    ffmpeg: str = "ffmpeg",
) -> Path:
    start = 0.0
    if track_length and track_length > duration:
        if section == "middle":
            start = (track_length - duration) / 2
        elif section == "end":
            start = track_length - duration
    fade_out = max(duration - 0.9, 0.1)
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-ss",
            f"{start:.3f}",
            "-stream_loop",
            "-1",
            "-i",
            str(track),
            "-t",
            f"{duration:.3f}",
            "-af",
            f"afade=t=in:d=0.25,afade=t=out:st={fade_out:.3f}:d=0.9,loudnorm=I=-16:TP=-1.5",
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
    return out
