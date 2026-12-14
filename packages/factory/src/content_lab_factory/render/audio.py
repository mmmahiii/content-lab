"""Fitting a music track from the bank to a reel: trimmed, faded and levelled.

When the bank has nothing that fits, :mod:`content_lab_factory.render.music` writes one."""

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
