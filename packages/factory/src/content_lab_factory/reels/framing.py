"""Where each cut frames its picture: a quick look at the picture by Claude (a fraction of a
penny), remembered on the asset so the same framing is never paid for twice; without a key,
sensible rule-of-thumb framings.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from content_lab_factory.providers.llm import ClaudeWriter, WriterUnavailable
from content_lab_factory.spend import SpendBlocked

BoxT = tuple[float, float, float, float]

# Rule-of-thumb framings for portrait pictures of people (faces sit in the upper half).
_DEFAULTS: dict[str, BoxT] = {
    "wide": (0.0, 0.0, 1.0, 1.0),
    "medium": (0.08, 0.1, 0.92, 0.8),
    "close": (0.2, 0.1, 0.8, 0.52),
    "detail": (0.22, 0.45, 0.78, 0.85),
}
_LOW_WORDS = ("hand", "cup", "mug", "phone", "table", "plate", "food", "keys", "shoe", "ring")


class Box(BaseModel):
    x0: float = Field(ge=0, le=1, description="left edge, 0-1 of the picture width")
    y0: float = Field(ge=0, le=1, description="top edge, 0-1 of the picture height")
    x1: float = Field(ge=0, le=1, description="right edge")
    y1: float = Field(ge=0, le=1, description="bottom edge")


class Framings(BaseModel):
    boxes: list[Box] = Field(description="One box per requested framing, in the same order")


SYSTEM = (
    "You frame shots for a vertical video editor. Given a picture and a list of framings, "
    "return one box per framing as fractions of the picture (0-1). Sizes: wide = the whole "
    "picture; medium = 70-90% of the width, people from the waist up; close = 50-60% of the "
    "width around the face named; detail = about 50% of the width around the object or hands "
    "named. Centre each box on its focus. If the focus is not in the picture, frame the most "
    "relevant thing that is."
)


def heuristic_box(framing: str, focus: str) -> BoxT:
    box = _DEFAULTS.get(framing, _DEFAULTS["medium"])
    if framing == "close" and any(w in focus.lower() for w in _LOW_WORDS):
        return _DEFAULTS["detail"]
    return box


def _key(framing: str, focus: str) -> str:
    return f"{framing}|{' '.join(focus.lower().split())[:120]}"


def frame_cuts(
    wanted: list[tuple[str, str]],
    *,
    picture: Path | None,
    cache: dict[str, Any],
    writer: ClaudeWriter | None,
    subject: str | None,
) -> tuple[list[BoxT], dict[str, Any], str]:
    """Boxes for (framing, focus) pairs. Returns (boxes, new cache entries, source)."""

    boxes: list[BoxT | None] = []
    for framing, focus in wanted:
        if framing == "wide":
            boxes.append(_DEFAULTS["wide"])
            continue
        hit = cache.get(_key(framing, focus))
        boxes.append(tuple(hit) if hit and len(hit) == 4 else None)  # type: ignore[arg-type]
    missing = [i for i, b in enumerate(boxes) if b is None]
    fresh: dict[str, Any] = {}
    source = "remembered" if not missing else "rule of thumb"
    if missing and picture is not None and writer is not None and writer.enabled:
        asks = "\n".join(
            f"{n}. {wanted[i][0]}: {wanted[i][1]}" for n, i in enumerate(missing, start=1)
        )
        try:
            answer = writer.structured(
                purpose="frame_shots",
                system=SYSTEM,
                prompt=f"Framings needed:\n{asks}",
                output=Framings,
                images=[picture],
                subject=subject,
                max_tokens=1500 + 150 * len(missing),
                effort="low",
                estimate_input_tokens=300,
            )
            for n, i in enumerate(missing):
                if n >= len(answer.boxes):
                    break
                b = answer.boxes[n]
                x0, x1 = sorted((b.x0, b.x1))
                y0, y1 = sorted((b.y0, b.y1))
                if x1 - x0 < 0.05 or y1 - y0 < 0.05:
                    continue
                boxes[i] = (x0, y0, x1, y1)
                fresh[_key(*wanted[i])] = [round(v, 4) for v in (x0, y0, x1, y1)]
            source = "claude"
        except (WriterUnavailable, SpendBlocked):
            pass
        except Exception:  # noqa: BLE001, S110 - a cut-off or odd answer falls back to the rule of thumb
            pass
    out = [b or heuristic_box(*wanted[i]) for i, b in enumerate(boxes)]
    return out, fresh, source
