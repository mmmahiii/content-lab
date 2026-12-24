"""What one reel needs to know when it belongs to an ongoing storyline on its page.

A storyline is only a reason to come back (a returning character, a running joke, an object
with a history, an argument that never ends). It never decides a reel's form: the writer gets
who returns, what viewers have already seen and what moves this time, then a blank canvas.
Planning storylines lives in :mod:`content_lab_factory.studio.routine`.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

# Reels a viewer may have seen. A killed or failed reel never happened in the storyline.
SEEN = ("ready", "needs_look", "approved", "posted")
_LOOK = (
    "age", "hair", "hair_color", "skin", "beard", "top_color", "bottom_color", "shoe_color",
    "accessory", "outfit", "build",
)  # fmt: skip


def reels_of(db: Any, storyline_id: str, *, before: str = "") -> list[dict[str, Any]]:
    """Every reel made for a storyline, oldest first (``before`` leaves out that reel)."""

    return db.all(
        "SELECT r.id, r.status, r.plan, p.topic, p.this_time FROM planned_posts p"
        " JOIN reels r ON r.id = p.reel_id WHERE p.storyline_id = ? AND r.id != ?"
        " ORDER BY r.created_at, r.id",
        (storyline_id, before),
    )


def happened(row: dict[str, Any]) -> str:
    """One line on what a finished reel really showed, from its script rather than the plan."""

    plan = row["plan"] if isinstance(row["plan"], dict) else {}
    hook = str(plan.get("hook") or "").strip()
    what = str(plan.get("concept") or plan.get("intention") or "").strip()
    return " | ".join(x for x in (hook, what or row["topic"]) if x)[:280]


def with_history(db: Any, brief: dict[str, Any], reel_id: str) -> dict[str, Any]:
    """The brief plus what viewers have seen so far, read when the reel is written, so an
    earlier reel that was killed while this one waited is not treated as having happened."""

    story = brief.get("storyline")
    if not isinstance(story, dict):
        return brief
    seen = [r for r in reels_of(db, str(story.get("id")), before=reel_id) if r["status"] in SEEN]
    return {**brief, "storyline": {**story, "seen_so_far": [happened(r) for r in seen[-6:]]}}


def lines(brief: dict[str, Any]) -> list[str]:
    """The storyline, for whoever writes the reel."""

    out = []
    if brief.get("first_picture"):
        out.append(
            "A possible opening picture (use a better one if you have it):"
            f" {brief['first_picture']}"
        )
    story = brief.get("storyline")
    if not isinstance(story, dict):
        return out
    seen = story.get("seen_so_far") or []
    parts = [
        (
            f"THIS REEL IS PART OF SOMETHING THE PAGE KEEPS RETURNING TO: {story.get('name', '')}."
            f" {story.get('premise', '')}"
        ),
        f"Who or what returns, always recognisably the same: {story['who']}"
        if story.get("who")
        else "",
        f"What is new this time: {story['this_time']}" if story.get("this_time") else "",
        "Already seen by viewers, oldest first (never contradict or retell it; a small nod is"
        " welcome): " + " || ".join(seen)
        if seen
        else "Viewers have seen nothing of this yet, so never refer to an earlier reel.",
        (
            "It must work completely for a stranger who has seen none of it; a follower only gets"
            " something extra. This decides nothing about form: no recap, 'part 2', 'last time' or"
            " cliffhanger unless that really is the best idea. Make it a different kind of reel"
            " from the earlier ones."
        ),
    ]
    return [*out, "\n".join(p for p in parts if p)]


def drawn_before(db: Any, files_dir: Path, brief: dict[str, Any], reel_id: str) -> str:
    """How the returning characters were drawn last time, so they look like themselves again."""

    story = brief.get("storyline")
    if not isinstance(story, dict) or not story.get("who"):
        return ""
    head = f"RETURNING, and must be recognisable from earlier reels: {story['who']}"
    for row in reversed(reels_of(db, str(story.get("id")), before=reel_id)):
        if row["status"] not in SEEN:
            continue
        try:
            path = files_dir / "reels" / row["id"] / "design.json"
            design = json.loads(path.read_text(encoding="utf-8"))
            looks = Counter(
                json.dumps({k: la[k] for k in _LOOK if la.get(k)}, sort_keys=True)
                for scene in design.get("scenes") or []
                for la in scene.get("layers") or []
                if la.get("kind") == "character"
            )
        except (OSError, ValueError, AttributeError, TypeError):
            continue
        looks.pop("{}", None)
        if looks:
            return (
                f"{head}\nCharacters as drawn in the last reel (reuse these exact values for the"
                " one who returns, unless the story changes them): "
                + " ; ".join(look for look, _ in looks.most_common(3))
            )
    return head
