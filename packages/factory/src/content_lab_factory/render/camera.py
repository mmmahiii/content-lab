"""Camera moves from a fixed menu, as smooth functions of time.

Each move returns (zoom, offset_x, offset_y, rotation_degrees) for 0 <= t <= duration.
Offsets are fractions of the frame; zoom 1.0 means the still just covers the frame.
"""

from __future__ import annotations

import math

MOVES = ("locked", "push_in", "pull_out", "pan_left", "pan_right", "drift_up", "handheld")


def _ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def camera_at(move: str, t: float, duration: float) -> tuple[float, float, float, float]:
    p = _ease(t / duration) if duration > 0 else 0.0
    if move == "push_in":
        return 1.04 + 0.10 * p, 0.0, 0.0, 0.0
    if move == "pull_out":
        return 1.14 - 0.10 * p, 0.0, 0.0, 0.0
    if move == "pan_left":
        return 1.12, 0.035 - 0.07 * p, 0.0, 0.0
    if move == "pan_right":
        return 1.12, -0.035 + 0.07 * p, 0.0, 0.0
    if move == "drift_up":
        return 1.1, 0.0, 0.03 - 0.06 * p, 0.0
    if move == "handheld":
        wob = 2 * math.pi * t
        return (
            1.08 + 0.01 * math.sin(wob * 0.31),
            0.006 * math.sin(wob * 0.53) + 0.003 * math.sin(wob * 1.7),
            0.005 * math.cos(wob * 0.41) + 0.002 * math.sin(wob * 2.3),
            0.25 * math.sin(wob * 0.37),
        )
    return 1.02, 0.0, 0.0, 0.0
