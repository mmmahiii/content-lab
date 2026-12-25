"""Script patterns grounded in Eyes readings and the page's own posted scripts.

The planner imports get_patterns(page, kind, n). It accepts a page row or ID,
or None for the whole library. Kinds are hook, pacing, payoff, retention, or
a balanced mix (all, text, animation). Examples are references, never copy.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from content_lab_factory import scrollers
from content_lab_factory.db import Database
from content_lab_factory.eyes import weight
from content_lab_factory.pilot.pages import page_niche
from content_lab_factory.studio.hookdrop import SHAPES, HookDrop, shape_of

Pattern = dict[str, Any]
Page = str | dict[str, Any] | None
KINDS = ("hook", "pacing", "payoff", "retention")
_GUIDES = {
    "pov": "Put the viewer inside one specific moment.",
    "secret": "Name a familiar subject and hint at the detail people usually miss.",
    "warning": "Lead with one mistake and its cost.",
    "how_to": "Promise a specific result and name the constraint.",
    "list": "State the number of entries and the rule for ranking them.",
    "question": "Ask a concrete question viewers can try to answer.",
    "before_after": "Show the starting state and promise a visible change.",
    "hot_take": "Challenge a familiar belief and give one reason.",
    "confession": "Admit a specific mistake in the first person.",
    "story": "Start at the moment an ordinary situation changed.",
    "relatable": "Describe a tiny behaviour the viewer will recognise.",
    "challenge": "Set a test with a clear condition for success.",
    "dialogue": "Open mid-conversation with two opposing viewpoints.",
}
_RULES = {
    "pacing:short": ("Short opening", "Land the first thought in seven words or fewer."),
    "pacing:setup": ("Scene setting", "Use one sentence of 8–14 words to set up the situation."),
    "pacing:quick": ("Quick beats", "Give each beat two seconds or less on average."),
    "pacing:hold": ("Room to read", "Hold each beat for over two seconds on average."),
    "payoff:answer": ("Answer the question", "Name the answer explicitly, then give one detail."),
    "payoff:fix": ("Mistake and fix", "End with the action that corrects the opening mistake."),
    "payoff:change": ("Transformation", "Return to the opening situation and show the change."),
    "payoff:winner": ("The winner", "Name the strongest entry and explain why it wins."),
    "retention:guess": ("Time to guess", "Let the viewer guess before revealing the answer."),
    "retention:countdown": ("Countdown", "Count down the entries and keep first place for last."),
    "retention:contrast": ("Contrast", "Keep the starting state in mind until the comparison."),
}
for _shape, _guide in _GUIDES.items():
    _RULES[f"hook:{_shape}"] = (SHAPES[_shape]["label"], _guide)


def _opening(hook: str, style: str = "") -> set[str]:
    shape = style if style in _GUIDES else shape_of(hook)
    ids = {f"hook:{shape}"} if shape in _GUIDES else set()
    words = len(hook.split())
    if 0 < words <= 7:
        ids.add("pacing:short")
    elif 8 <= words <= 14 and not re.search(r"[.!?]\s", hook):
        ids.add("pacing:setup")
    return ids


def _suggestions(reading: dict[str, Any]) -> set[str]:
    """Interpret a single still as a writing suggestion, never measured watch time."""
    hook = reading["hook_text"]
    ids = _opening(hook, reading.get("hook_style", ""))
    clues = " ".join(
        str(reading.get(k) or "")
        for k in ("hook_text", "why_it_works", "first_frame", "caption_excerpt")
    ).lower()
    if "hook:question" in ids or re.search(r"\b(guess|quiz|riddle)\b", clues):
        ids.update(["retention:guess", "payoff:answer"])
    if "hook:warning" in ids or re.search(r"\b(fix|instead|solution)\b", clues):
        ids.add("payoff:fix")
    if "hook:before_after" in ids or reading.get("format") == "then_vs_now":
        ids.update(["retention:contrast", "payoff:change"])
    if "hook:list" in ids or re.search(r"countdown|worst to best|ranked", clues):
        ids.update(["retention:countdown", "payoff:winner"])
    if "hook:secret" in ids or "reveal" in clues:
        ids.add("payoff:answer")
    return ids


def _in_script(plan: dict[str, Any]) -> dict[str, str]:
    """Require a visible cue in the actual script for each match."""
    hook = str(plan.get("hook") or "").strip()
    found = dict.fromkeys(_opening(hook), hook)
    beats = plan.get("beats") or []
    if len(beats) < 2:
        return found
    times = [b.get("seconds") for b in beats]
    if all(isinstance(t, int | float) and t > 0 for t in times):
        avg = sum(times) / len(times)
        found["pacing:quick" if avg <= 2 else "pacing:hold"] = f"{avg:.1f}s per beat"
    content = [b for b in beats[1:] if b.get("text") and b.get("role") != "cta"]
    if not content:
        return found
    last = content[-1]
    ending = last["text"]
    reveal = last.get("role") in ("reveal", "answer", "payoff") or bool(plan.get("payoff"))
    if reveal and "hook:question" in found and len(content) > 1:
        found["retention:guess"] = content[0]["text"]
    if reveal and ("hook:question" in found or "hook:secret" in found):
        found["payoff:answer"] = ending
    if "hook:warning" in found and (reveal or last.get("role") == "fix"):
        found["payoff:fix"] = ending
    if "hook:before_after" in found and (reveal or last.get("role") == "after"):
        found.update({"retention:contrast": hook, "payoff:change": ending})
    ranks = [
        int(m[1])
        for beat in content
        if (m := re.match(r"\s*#?(\d{1,2})(?:[.):]|\s+[-–])", beat["text"]))
    ]
    if len(ranks) >= 2 and ranks == list(range(len(ranks), 0, -1)):
        found.update({"retention:countdown": content[0]["text"], "payoff:winner": ending})
    return found


def _niche(db: Database, page: Page) -> str:
    if isinstance(page, dict):
        return str(
            page.get("niche")
            or page_niche(db, page.get("id"))
            or (page.get("dna") or {}).get("niche")
            or ""
        ).lower()
    return (page_niche(db, page) or "").lower()


def _observations(db: Database, page: Page) -> Iterator[tuple[set[str], str, str, float]]:
    niche = _niche(db, page)
    page_id = page.get("id") if isinstance(page, dict) else page
    if page and not niche:
        return
    npc = scrollers.owner(db, page_id) if page_id else None
    for row in HookDrop(db).rows([niche] if niche else None, npc=npc):
        reading = row["reading"]
        if reading.get("is_reel") is False:
            continue
        if (
            niche
            and reading.get("niche")
            and not re.search(rf"\b{re.escape(niche)}\b", reading["niche"], re.IGNORECASE)
        ):
            continue
        score = weight(reading, created_at=row["created_at"])
        if niche and not reading.get("niche"):
            score *= 0.4
        yield _suggestions(reading), reading["hook_text"], row["source"], score
    if isinstance(page, dict) and not page_id:
        return
    # Only use the latest reported retention per post, even if results were entered twice.
    rows = db.all(
        "SELECT r.plan, x.retention_pct FROM reels r JOIN results x ON x.id = "
        "(SELECT MAX(id) FROM results WHERE reel_id = r.id AND retention_pct IS NOT NULL) "
        "WHERE r.status='posted' "
        + ("AND r.page_id=? " if page_id else "")
        + "ORDER BY x.id DESC LIMIT 200",
        (page_id,) if page_id else (),
    )
    for row in rows:
        plan = row["plan"] or {}
        if not plan.get("hook"):
            continue
        for key, example in _in_script(plan).items():
            sample = f"{plan['hook']} — {example}" if example != plan["hook"] else example
            yield {key}, sample, "posted", 1 + min(100, max(0, row["retention_pct"])) / 50


def library(db: Database, page: Page) -> list[Pattern]:
    grouped: dict[str, Pattern] = {}
    seen: set[tuple[str, str]] = set()
    for ids, hook, source, score in _observations(db, page):
        for key in ids:
            identity = (key, " ".join(hook.casefold().split()))
            if identity in seen:
                continue
            seen.add(identity)
            label, guide = _RULES[key]
            item = grouped.setdefault(
                key,
                {
                    "id": key,
                    "kind": key.split(":")[0],
                    "label": label,
                    "guide": guide,
                    "examples": [],
                    "count": 0,
                    "score": 0.0,
                    "posted": 0,
                },
            )
            item["score"] += score
            item["count"] += 1
            item["posted"] += int(source == "posted")
            if len(item["examples"]) < 3:
                item["examples"].append(hook[:300])
    return sorted(grouped.values(), key=lambda p: (-p["score"], p["id"]))


@dataclass
class Selection:
    db: Database
    supplied: set[str] = field(default_factory=set)
    cache: dict[str, list[Pattern]] = field(default_factory=dict)

    def read(self, page: Page) -> list[Pattern]:
        key = (
            str(page.get("id") or page.get("niche") or page.get("dna"))
            if isinstance(page, dict)
            else str(page)
        )
        if key not in self.cache:
            self.cache[key] = library(self.db, page)
        return self.cache[key]

    def matches(self, page: Page, plan: dict[str, Any]) -> list[Pattern]:
        found = _in_script(plan)
        return [
            {**item, "cue": found[item["id"]], "supplied": item["id"] in self.supplied}
            for item in self.read(page)
            if item["id"] in found
        ]


_current: ContextVar[Selection | None] = ContextVar("script_patterns", default=None)


@contextmanager
def capture(db: Database) -> Iterator[Selection]:
    """Keep each worker's snapshot and planner selections separate, including on failure."""
    selection = Selection(db)
    token = _current.set(selection)
    try:
        yield selection
    finally:
        _current.reset(token)


def get_patterns(page: Page, kind: str, n: int) -> list[Pattern]:
    """Return up to n ranked examples and instructions. No API calls or prompt changes."""
    if n <= 0 or kind not in (*KINDS, "all", "animation", "text"):
        return []
    selection = _current.get()
    if selection is None:
        from content_lab_factory.server import factory

        selection = Selection(factory().db)
    rows = selection.read(page)
    groups = [[p for p in rows if p["kind"] == k] for k in KINDS if kind not in KINDS or k == kind]
    # Take one of each family before selecting a second of any one kind.
    picks = [group[i] for i in range(len(rows)) for group in groups if i < len(group)][:n]
    selection.supplied.update(p["id"] for p in picks)
    return picks
