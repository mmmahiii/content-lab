"""Another reading of the same words, fitted to a picture that is finished.

No two readings fall at the same moments, and captions, icons and sounds were put on the words of the first one. So the
new one is taken apart in its own silences, never inside a word, and each piece goes where the first one said those
words: what changes is how long it is quiet in between. A piece that is read slower or faster than before may be a
little stretched, too little to hear.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from content_lab_factory.providers import voice

#: Quiet left between two pieces, in seconds.
GAP = 0.08
#: The most a piece is stretched or squeezed, and how far a word must be off before it is.
STRETCH, OFF = 0.06, 0.1


def pieces(path: Path, words: Sequence[float], then: Sequence[float]) -> list[dict[str, Any]]:
    """The take cut in the silences that come before a word. ``words``: when each starts in it, ``then``: when it has
    to be heard in the reel. Each piece: where it is cut (``cut``), where it is heard (``said``), and its words."""

    pcm, rate = voice._samples(path)
    total = len(pcm) / rate
    quiet = [(a, b) for a, b in voice.pauses(path) if b < total - 0.02]
    first = quiet[0][1] if quiet and quiet[0][0] <= 0.02 else 0.0
    between = [(a, b) for a, b in quiet if a > 0.02 and any(abs(w - b) < 0.1 for w in words[1:])]
    cuts = [0.0, *[(a + b) / 2 for a, b in between], total]
    said = [first, *[b for _, b in between]]
    ends = [*[a for a, _ in between], next((a for a, b in voice.pauses(path) if b >= total - 0.02), total)]
    out = []
    for n, start in enumerate(said):
        until = said[n + 1] if n + 1 < len(said) else total + 1
        mine = [k for k, w in enumerate(words) if (n == 0 or w >= start - 0.1) and w < until - 0.1]
        out.append({"path": path, "cut": (cuts[n], cuts[n + 1]), "said": (start, ends[n]), "now": [words[k] for k in mine], "then": [then[k] for k in mine]})
    return [p for p in out if p["now"]]


def place(parts: list[dict[str, Any]], total: float) -> list[dict[str, Any]]:
    """Adds to each piece where it ``starts`` in the reel, its ``stretch`` and how far ``off`` each word is then."""

    for p in parts:
        now, then = p["now"], p["then"]
        mid, goal = sum(now) / len(now), sum(then) / len(then)
        spread = sum((a - mid) ** 2 for a in now)
        k = 1.0
        if len(now) > 2 and max(abs((b - goal) - (a - mid)) for a, b in zip(now, then, strict=True)) > OFF:
            k = sum((a - mid) * (b - goal) for a, b in zip(now, then, strict=True)) / spread
            k = min(1 + STRETCH, max(1 - STRETCH, k))
        p["stretch"] = k if abs(k - 1) > 0.01 else 1.0
        p["wants"] = goal - p["stretch"] * (mid - p["said"][0])
        p["lasts"] = p["stretch"] * (p["said"][1] - p["said"][0])
    # As near as they can all be to where they want to be, one after the other: those that would meet share the way.
    before, blocks = 0.0, []
    for p in parts:
        p["before"] = before
        before += p["lasts"] + GAP
        blocks.append([p["wants"] - p["before"], len(p["now"])])
        blocks[-1].append([p])
        while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0]:
            at, weight, more = blocks.pop()
            was = blocks[-1]
            was[0] = (was[0] * was[1] + at * weight) / (was[1] + weight)
            was[1] += weight
            was[2] += more
    latest = total - 0.05 - (before - GAP)
    for at, _, mine in blocks:
        for p in mine:
            p["starts"] = max(0.02, min(at, latest)) + p["before"]
            p["off"] = [p["starts"] + p["stretch"] * (a - p["said"][0]) - b for a, b in zip(p["now"], p["then"], strict=True)]
    return parts


def cut(parts: Sequence[dict[str, Any]], folder: Path, ffmpeg: str = "ffmpeg") -> list[tuple[float, Path]]:
    """Each piece as a recording of its own, and when it starts in the reel."""

    import numpy as np

    out = []
    for n, p in enumerate(parts):
        pcm, rate = voice._samples(p["path"])
        a, b = (round(t * rate) for t in p["cut"])
        x = pcm[a:b].copy()
        lead = (p["said"][0] - p["cut"][0]) * p["stretch"]
        edge = min(rate // 200, len(x) // 2)
        x[:edge] *= np.linspace(0, 1, edge)
        x[len(x) - edge :] *= np.linspace(1, 0, edge)
        path = folder / f"piece-{n}.wav"
        path.write_bytes(voice._wav(np.clip(np.round(x), -32768, 32767).astype("<i2").tobytes(), rate))
        if p["stretch"] != 1:
            slow = path.with_name(f"piece-{n}-fitted.wav")
            subprocess.run([ffmpeg, "-y", "-v", "error", "-i", str(path), "-af", f"atempo={1 / p['stretch']:.5f}", "-c:a", "pcm_s16le", str(slow)], check=True)
            shutil.move(slow, path)
        at = p["starts"] - lead
        if at < 0:  # only silence goes
            pcm, rate = voice._samples(path)
            path.write_bytes(voice._wav(pcm[round(-at * rate) :].astype("<i2").tobytes(), rate))
            at = 0.0
        out.append((at, path))
    return out
