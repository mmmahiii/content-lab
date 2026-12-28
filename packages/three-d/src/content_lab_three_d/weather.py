"""Rain and snow, falling round wherever the camera is."""

from __future__ import annotations

import math
import random

from . import paint
from .places import put
from .shapes import Shape, ball, join, tube
from .stage import Stage

HIGH = 4.2  # metres before a drop comes round again
WIDE = 5.0


def _drops(kind: str, n: int, seed: int) -> Shape:
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        x, y = rng.uniform(-WIDE / 2, WIDE / 2), rng.uniform(-0.9, 3.4)
        z = rng.uniform(0, HIGH)
        if kind == "rain":
            long = rng.uniform(0.14, 0.26)
            out.append(tube([(x, y, z), (x + long * 0.12, y, z + long)], 0.0045, around=4, round_ends=False))
        else:
            out.append(ball(rng.uniform(0.018, 0.034), (x, y, z), rows=5, around=6))
    return join(*out)


def fall(stage: Stage, name: str, kind: str, much: float, x: float, t: float, night: bool) -> None:
    """Draw it at this moment. The same drops come round, so nothing is made twice."""
    if kind not in ("rain", "snow"):
        return
    speed = 5.2 if kind == "rain" else 0.55
    colour = paint.light("#cfe0f2" if kind == "rain" else "#ffffff", 0.35 if night else 0.8)
    layers = 2 if much < 0.5 else 3
    for n in range(layers):
        down = (t * speed * (1 + 0.13 * n)) % HIGH
        drift = 0.12 * math.sin(t * 0.9 + n * 2) if kind == "snow" else 0.0
        near = round(x / WIDE)
        for col in (near - 1, near, near + 1):
            for row in (0, 1):
                key = f"{name} {kind} {n} {col % 3} {row}"
                stage.put(
                    key,
                    None if stage.has(key) else _drops(kind, 70 if kind == "rain" else 55, n),
                    colour,
                    put(col * WIDE + drift, 0, row * HIGH - down),
                )
