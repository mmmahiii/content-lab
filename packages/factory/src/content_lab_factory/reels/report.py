"""Evidence for the reel detail. A missing measurement is never a pass."""

from __future__ import annotations

from collections.abc import Callable
from time import perf_counter
from typing import Any, TypeVar

from content_lab_factory.db import Database
from content_lab_factory.reels import intent
from content_lab_factory.reels.facts import FactCheck

T = TypeVar("T")

# Attribute charges by their recorded purpose. Clock intervals overlap during
# narration and picture work, so subtraction of running totals double counts.
STAGES = {
    "Script and review": (
        "reel_ideas",
        "pick_idea",
        "plan_reel",
        "rewrite_script",
        "sharpen_script",
        "review_script",
        "blind_read",
        "template_copy",
    ),
    "Facts": ("find_facts", "check_facts", "recall_facts", "fix_facts"),
    "Pictures and clips": ("make_asset", "pick_clip", "ai_video"),
    "Narration": ("narration",),
    "Editing": ("frame_shots",),
    "Sound": ("hear_scenes",),
    "Design": ("design_reel", "design_more", "draw_props"),
    "Preview": ("watch_reel", "intention_check"),
    "Filming": ("film_reel",),
    "Drawing in 3D": (),
    "Rendering": (),
    "Video checks": ("check_frames",),
    "Packaging": (),
    "Other": (),
}


class StepTimer:
    def __init__(self, db: Database, reel_id: str):
        self.db = db
        self.reel_id = reel_id

    def run(self, stage: str, operation: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        start = perf_counter()
        completed = False
        try:
            result = operation(*args, **kwargs)
            completed = True
            return result
        finally:
            self.db.log_event(
                self.reel_id,
                "reel_step",
                {
                    "stage": stage,
                    "seconds": perf_counter() - start,
                    "completed": completed,
                },
            )


def _checks(row: dict[str, Any]) -> dict[str, str]:
    plan = row.get("plan") or {}
    review = plan.get("review") or {}
    qa = row.get("qa") or {}
    frames = qa.get("frames") or {}
    # What the finished drawing gives a first-time viewer beats the script's own score.
    drawn = intent.last((row.get("recipe") or {}).get("design") or {})
    issues = {f["check"] for f in qa.get("findings", [])}
    # Offline drafts fill in default scores. A local rejection also fills every
    # field with zero, even when no independent reviewer saw the script.
    if plan.get("source") in ("built-in", "builder") or not any(
        review.get(k)
        for k in (
            "makes_sense",
            "voice",
            "hook_clear",
            "payoff",
            "beats_follow",
            "clear_subject",
            "scroll_stop",
            "density",
            "sendable",
        )
    ):
        review = {}
    ratings = {0: "Failed", 1: "Weak", 2: "Passed"}
    checks = {
        label: ratings.get(review.get(key), "Not checked")
        for label, key in (
            ("Subject clear early", "clear_subject"),
            ("Stops the scroll", "scroll_stop"),
            ("New detail every 2s", "density"),
            ("Worth sharing", "sendable"),
            ("Point comes across", "lands"),
        )
    }
    if drawn is not None:
        checks["Point comes across"] = ratings.get(drawn.get("lands"), "Not checked")
    if (
        "subject" in issues
        or "subject not shown" in str((plan.get("review") or {}).get("problem", "")).lower()
    ):
        checks["Subject clear early"] = "Failed"
    elif frames.get("vision") and checks["Subject clear early"] == "Not checked":
        checks["Subject clear early"] = "Passed"
    checks["Facts"] = FactCheck.model_validate(plan.get("facts") or {"checked": False}).rating
    checks["Text contrast"] = (
        "Failed"
        if "busy" in issues
        else {"clear": "Passed", "poor": "Failed", "no_text": "No text"}.get(
            frames.get("contrast"), "Not checked"
        )
    )
    return checks


def detail(db: Database, row: dict[str, Any]) -> dict[str, Any]:
    seconds: dict[str, float] = {}
    interrupted = set()
    for event in db.all(
        "SELECT detail FROM events WHERE subject=? AND kind='reel_step'", (row["id"],)
    ):
        data = event["detail"]
        name = data["stage"]
        seconds[name] = seconds.get(name, 0) + data["seconds"]
        if not data["completed"]:
            interrupted.add(name)
    costs: dict[str, float] = {}
    for charge in db.all(
        "SELECT purpose, SUM(cost_gbp) AS amount FROM spend WHERE subject=? AND status!='blocked' GROUP BY purpose",
        (row["id"],),
    ):
        name = next(
            (stage for stage, purposes in STAGES.items() if charge["purpose"] in purposes), "Other"
        )
        costs[name] = costs.get(name, 0) + charge["amount"]
    return {
        "checks": _checks(row),
        "facts": ((row.get("plan") or {}).get("facts") or {}).get("facts") or [],
        "steps": [
            {
                "name": name,
                "seconds": seconds.get(name),
                "cost_gbp": round(costs.get(name, 0), 6),
                "interrupted": name in interrupted,
            }
            for name in STAGES
            if name in seconds or name in costs
        ],
    }
