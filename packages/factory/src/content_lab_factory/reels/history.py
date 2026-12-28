"""What finished reels really cost, how long they really took, and what really made them.

Estimates shown before a batch come from here, so they follow the app as it changes. The
"how it was made" lines come from the paid calls themselves, not from the settings.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterable
from datetime import datetime, timedelta
from itertools import pairwise
from pathlib import Path
from statistics import median
from typing import Any

from content_lab_factory.db import Database
from content_lab_factory.reels import looks, quality
from content_lab_factory.spend import FILM_CAP_GBP

# The last few reels: enough to even out one slow one, few enough to notice a faster app.
RECENT = 5
# The version that draws several times faster, and buys far fewer pictures than early reels did,
# was merged then (PR 145). What older reels took and cost says nothing about the next one. Move
# this on when either changes that much again.
CURRENT_SINCE = datetime.fromisoformat("2026-12-23T22:42:38+00:00")
# Used until a kind has finished reels of its own (what its first reels on that version cost).
START_COST_GBP = {"text": 0.01, "animation": 0.05, "real": 0.06}

MODEL_NAMES = {
    "claude-haiku": "Claude Haiku",
    "claude-sonnet": "Claude Sonnet",
    "claude-opus": "Claude Opus",
    "claude-fable": "Claude Fable",
    "gpt": "ChatGPT",
    "gemini": "Gemini",
}


def _app_updated() -> str:
    """When the running version was merged, or "" when there is no git history to ask."""

    try:
        return subprocess.run(
            ["git", "log", "-1", "--format=%cI"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


# Read once, when the service starts: an update that lands later isn't running yet.
APP_UPDATED = _app_updated()


def _still_pictures(design: dict[str, Any]) -> bool:
    return design.get("why") == "still-pictures template"


def _kind(design: dict[str, Any]) -> str | None:
    """The kind of reel this app really finished, or None when an older or broken path made it."""

    if design.get("fallback"):
        return None
    # Templates only make text reels, and are finished without the art director.
    if design.get("cards") or _still_pictures(design):
        return "text"
    return design.get("kind") if design.get("rendered") else None


def _current(recipe: dict[str, Any]) -> bool:
    updated = recipe.get("app_updated")
    return bool(updated) and datetime.fromisoformat(updated) >= CURRENT_SINCE


def _finished(db: Database, kind: str, level: str | None = None) -> list[dict[str, Any]]:
    """The latest paid-for reels of this kind (and drawing quality) the current app made a video
    of, newest first."""

    found = []
    for row in db.all(
        "SELECT id, cost_gbp, recipe FROM reels WHERE recipe IS NOT NULL AND cost_gbp > 0 "
        "ORDER BY id DESC LIMIT 100"
    ):
        recipe = row["recipe"] or {}
        design = recipe.get("design") or {}
        at = quality.known(design.get("quality"))
        if level and at != level:
            continue
        # A film costs ten times a drawing, so neither may stand for the other. One that
        # couldn't be filmed is typical of nothing.
        if at in quality.CLIPS and (level != at or design.get("quality_failed")):
            continue
        if _current(recipe) and _kind(design) == kind:
            found.append(row)
        if len(found) == RECENT:
            break
    return found


def typical_cost(db: Database, kind: str) -> float:
    costs = [row["cost_gbp"] for row in _finished(db, kind)]
    return round(median(costs), 3) if costs else START_COST_GBP.get(kind, 0.07)


def film_extra(db: Database) -> float:
    """What filming usually adds to the price of an animation reel."""

    films = [
        film["cost_gbp"]
        for row in _finished(db, "animation", quality.FILMED)
        if (film := row["recipe"]["design"].get("film") or {}).get("cost_gbp")
    ]
    return round(median(films), 2) if films else quality.FILM_TYPICAL_GBP


def level_saving(db: Database, level: str, cost: float | None = None) -> float:
    """How much less a reel at this level costs than usual (below 0), for one with cheaper writing."""

    if level not in quality.THRIFT:
        return 0.0
    made = [row["cost_gbp"] for row in _finished(db, "animation", level)]
    own = median(made) if made else quality.THRIFTY_GBP[level]
    return round(min(own - (typical_cost(db, "animation") if cost is None else cost), 0.0), 3)


def _span(db: Database, row: dict[str, Any]) -> tuple[datetime, datetime] | None:
    """When work on this reel began and ended."""

    events = db.all(
        "SELECT at, kind, detail FROM events WHERE subject = ? "
        "AND kind IN ('reel_step', 'made') ORDER BY id",
        (row["id"],),
    )
    starts = [
        datetime.fromisoformat(e["at"]) - timedelta(seconds=e["detail"]["seconds"])
        for e in events
        if e["kind"] == "reel_step"
    ]
    ends = [datetime.fromisoformat(e["at"]) for e in events if e["kind"] == "made"]
    return (min(starts), max(ends)) if starts and ends else None


def minutes_each(db: Database, kind: str, level: str = quality.STANDARD) -> float | None:
    """Minutes of waiting per finished reel drawn at this quality. Reels made side by side, of any kind, share
    their time, so adding the kinds of a batch together never counts a minute twice."""

    spans = {
        row["id"]: (span, (k, q))
        for k in START_COST_GBP
        for q in quality.LEVELS
        for row in _finished(db, k, q)
        if (span := _span(db, row))
    }
    wanted = (kind, level)
    mine = [span for span, k in spans.values() if k == wanted]
    if not mine:
        return None
    moments = sorted({at for span, _ in spans.values() for at in span})
    total = 0.0
    for begin, end in pairwise(moments):
        busy = [k for (start, stop), k in spans.values() if start <= begin and stop >= end]
        if busy:
            total += (end - begin).total_seconds() * busy.count(wanted) / len(busy)
    return round(total / 60 / len(mine), 1)


def levels(db: Database) -> list[dict[str, Any]]:
    """What each drawing quality costs and how long it takes, for choosing one before making."""

    cost, usual = typical_cost(db, "animation"), minutes_each(db, "animation")
    out = []
    for key, level in quality.LEVELS.items():
        timed = minutes_each(db, "animation", key)
        if timed is None and usual is not None:
            timed = round(usual + level["extra_minutes"], 1)
        extra = film_extra(db) if key == quality.FILMED else level_saving(db, key, cost)
        out.append(
            {"id": key, "name": level["name"], "look": level["look"]}
            | {"typical_gbp": round(cost + extra, 3), "extra_gbp": extra}
            | {"most_extra_gbp": FILM_CAP_GBP if key == quality.FILMED else 0.0}
            | {"minutes_each": timed, "extra_minutes": level["extra_minutes"], "status": "built"}
        )
    return out


def _model(name: str) -> str:
    for prefix, label in MODEL_NAMES.items():
        if name.startswith(prefix):
            version = name.removeprefix(prefix).strip("-").split("-")
            number = ".".join(part for part in version if part.isdigit() and len(part) < 3)
            return f"{label} {number}".strip() if label.startswith("Claude") else label
    return name


def _models(db: Database, reel_id: str, purposes: Iterable[str]) -> list[str]:
    """The models that did this work, in the order they were first used."""

    purposes = tuple(purposes)
    rows = db.all(
        f"SELECT model FROM spend WHERE subject = ? AND status = 'ok' "
        f"AND purpose IN ({', '.join('?' * len(purposes))}) ORDER BY id",
        (reel_id, *purposes),
    )
    return list(dict.fromkeys(_model(row["model"]) for row in rows if row["model"]))


def made_with(db: Database, row: dict[str, Any]) -> dict[str, Any] | None:
    """Which version and which parts of the app really made this reel."""

    recipe = row.get("recipe") or {}
    if not recipe.get("beats"):
        return None
    design = recipe.get("design") or {}
    animation = design.get("kind") == "animation"
    lines: list[dict[str, str]] = []

    def add(label: str, value: str) -> None:
        lines.append({"label": label, "value": value})

    drafted = _models(db, row["id"], ("plan_reel", "template_copy"))
    rewritten = _models(db, row["id"], ("rewrite_script",))
    if recipe.get("plan_source") == "built-in":
        add("Script", "Built-in draft, no AI writer")
    elif drafted:
        again = f", then reworked by {' and '.join(rewritten)}" if rewritten else ""
        add("Script", f"Written by {' and '.join(drafted)}{again}")
        for reason in (row.get("plan") or {}).get("sent_back") or []:
            add("Draft sent back", reason)
    if idea := (row.get("plan") or {}).get("idea"):
        passed = idea.get("passed_over") or []
        add("Idea", f"{idea['idea']} (best of {len(passed) + 1})")
        if passed:
            add("Ideas passed over", "; ".join(passed[:3]))
    elif animation and drafted and "idea" in (row.get("plan") or {}):
        add("Idea", "Straight from the topic, because the ideas step gave nothing usable")
    if edits := (row.get("plan") or {}).get("line_edits"):
        add("Lines improved", "; ".join(f"“{e['line']}” became “{e['instead']}”" for e in edits))

    designers = " and ".join(_models(db, row["id"], ("design_reel",)))
    look = (design.get("style") or {}).get("name") or design.get("name")
    if design.get("fallback"):
        add("Look", "Old classic layout, because the browser renderer failed")
    elif cards := design.get("cards"):
        screen = looks.screens().get(cards.get("screen") or "paper") or {}
        add("Look", f"{screen.get('name') or 'Cards'}, from a template")
    elif _still_pictures(design):
        add("Look", "Still pictures with words, from a template")
    elif design.get("weaker") or design.get("designer") == "built-in":
        add("Look", "Simpler built-in design, not the art director")
    elif design.get("rendered"):
        what = "Drawn from scratch" if animation else "Designed for this reel"
        by = f" by {designers}" if designers else ""
        add("Look", f"{what}{by}" + (f" in the style “{look}”" if look else ""))
    else:
        add("Look", "Old classic layout")

    if animation and design.get("quality"):
        name = quality.LEVELS[quality.known(design["quality"])]["name"]
        failed = design.get("quality_failed")
        if failed and design["quality"] in quality.CLIPS:
            got = quality.LEVELS[quality.known(design.get("drawn_at"))]["name"]
            what = "AI film" if design["quality"] == quality.FILMED else "real 3D"
            add("Drawing quality", f"{got}, because the {what} could not be made")
        else:
            add(
                "Drawing quality",
                f"Standard, because {name} could not be drawn" if failed else name,
            )
        if film := design.get("film"):
            stand_in = " (a free stand-in, not a real film)" if film.get("stand_in") else ""
            add("Filmed by AI", f"{film['scenes']} scenes, {film['seconds']} seconds{stand_in}")

    if animation and "still_scenes" in design:
        still, scenes = len(design["still_scenes"]), len(recipe["beats"])
        add(
            "Movement",
            f"{still} of {scenes} scenes have nothing drawn that moves"
            if still
            else f"All {scenes} scenes have something drawn that moves",
        )

    narration = recipe.get("narration") or {}
    spoken = len([line for line in narration.get("lines", []) if line])
    add(
        "Narrator",
        f"Speaks {spoken} line{'' if spoken == 1 else 's'}"
        if narration.get("on") and spoken
        else "Nobody speaks",
    )

    shown = design.get("pictures")
    pictures: dict[str, str] = {}
    unseen = set()
    for i, beat in enumerate(recipe["beats"]):
        for part in beat.get("parts", []):
            pictures.setdefault(part["asset_id"], part["decision"])
            if shown is not None and i not in shown:
                unseen.add(part["asset_id"])
            else:
                unseen.discard(part["asset_id"])
    if pictures:
        new = sum(decision == "create" for decision in pictures.values())
        text = f"{new} new, {len(pictures) - new} from the asset bank"
        add("Pictures", text + (f" ({len(unseen)} not shown)" if unseen else ""))
    else:
        add("Pictures", "None bought")
    return {"app_updated": recipe.get("app_updated") or None, "lines": lines}
