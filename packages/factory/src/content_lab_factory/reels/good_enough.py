"""Is a finished narrated reel fit to post? What anybody would see at a glance, and what a first-time
viewer said, in plain words. No model is asked anything here.

Seven reels whose first-time viewer only half got them were handed over as "ready", some with a list
of what was wrong with them in the same record ("a fried egg on a tray"). A reel with any of these is
kept, with its reasons, for a person to decide on; it is never offered as finished.
"""

from __future__ import annotations

import re
from collections import Counter
from itertools import pairwise
from typing import Any

from content_lab_factory.reels import intent, sheet, staging, stock

#: Seconds that one picture may stay up with nothing new in it.
TOO_LONG = 6.0
#: The very same picture this often is a slide show of it.
TOO_OFTEN = 4


def _pictures(design: dict[str, Any]) -> list[tuple[dict[str, Any], float]]:
    out = []
    for sc in design.get("scenes") or []:
        for la in sc.get("layers") or []:
            pictures = la.get("pictures") or []
            ends = [*(q["at"] for q in pictures[1:]), float(sc.get("seconds") or 0)] if pictures else []
            for p, end in zip(pictures, ends, strict=True):
                out.append((p, end - p["at"]))
    return out


def _still_for(p: dict[str, Any], seconds: float) -> float:
    """The longest stretch in which nothing arrives or happens."""

    beats = [0.0, seconds]
    for q in [*p["items"], *(p[k] for k in ("line", "contact") if p.get(k))]:
        beats += [q.get("at", p["at"]) - p["at"], *(m["at"] - p["at"] for m in q.get("does") or [])]
    beats = sorted(min(max(b, 0.0), seconds) for b in beats)
    return max(b - a for a, b in pairwise(beats))


def _said(name: str) -> str:
    return name.rstrip("0123456789").strip("-").replace("-", " ")


def faults(design: dict[str, Any], record: dict[str, Any]) -> list[str]:
    """Why it isn't good enough yet; empty when it is."""

    out = []
    seen = intent.last(record)
    if seen is not None and seen.get("lands") is None:
        out.append("Nobody could check whether a first-time viewer gets it.")
    elif seen is not None and seen["lands"] < 2:
        missing = re.split(r"(?<=[.!?])\s", " ".join(str(seen.get("missing") or "").split()))[0][:260]
        out.append("A first-time viewer only half got it." + (f" What was missing: {missing}" if missing else ""))
    if seen and seen.get("misdrawn"):
        n = len(seen["misdrawn"])
        out.append(f"{n} of its drawings {'was' if n == 1 else 'were'} taken for something else.")

    pictures = _pictures(design)
    things = [q for p, _ in pictures for it in p["items"] for q in (it, it.get("holds")) if q and q.get("is") == "thing"]
    typed = {_said(q["thing"]) for q in things if q.get("markup") and sheet.MARK not in q["markup"] and stock.MARK not in q["markup"]}  # fmt: skip
    if len(typed) > 2:
        out.append(f"These were drawn by the weakest AI: {', '.join(sorted(typed)[:6])}.")
    if bare := {_said(q["thing"]) for q in things if not q.get("markup") and not staging.thing_name(q["thing"])}:
        out.append(f"No drawing for: {', '.join(sorted(bare)[:6])}.")
    if slow := [s for p, s in pictures if _still_for(p, s) > TOO_LONG]:
        out.append(f"One picture stays up for {max(slow):.0f} seconds with nothing new in it.")
    alone = Counter(p["items"][0]["thing"] for p, _ in pictures if len(p["items"]) == 1 and p["items"][0].get("is") == "thing" and not p.get("zoom"))  # fmt: skip
    if alone and (most := alone.most_common(1)[0])[1] >= TOO_OFTEN:
        out.append(f"The same picture of the {_said(most[0])} comes back {most[1]} times.")
    return out


def warning(found: list[str]) -> str:
    return ("Not good enough to post yet. " + " ".join(found))[:700] if found else ""
