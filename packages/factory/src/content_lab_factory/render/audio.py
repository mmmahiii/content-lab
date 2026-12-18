"""Fitting a music track from the bank to a reel: trimmed, faded and levelled.

When no track fits, the reel uses sound effects alone."""

from __future__ import annotations

import subprocess
from pathlib import Path

SAMPLE_RATE = 48_000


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


def remux(video: Path, sound: Path, out: Path, duration: float, ffmpeg: str) -> None:
    """Retry the audio stage, copying the encoded picture without any quality loss."""
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-i",
            str(video),
            "-i",
            str(sound),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-t",
            f"{duration:.3f}",
            "-movflags",
            "+faststart",
            str(out),
        ],
        check=True,
        capture_output=True,
        timeout=120,
    )
