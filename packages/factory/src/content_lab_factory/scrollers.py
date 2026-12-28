"""Which NPC scrolls for which pages, and what it has learned. Reads the database only, so the
scroller, the script line and the screens can all ask without importing each other."""

from __future__ import annotations

import json
from typing import Any

from content_lab_factory import hunches, winners
from content_lab_factory.db import Database


def npcs(db: Database) -> list[dict[str, Any]]:
    """Every NPC with at least one active page, and only those pages."""

    if not db.one("SELECT name FROM sqlite_master WHERE type='table' AND name='npcs'"):
        return []  # the studio has never been opened
    out = []
    for row in db.all("SELECT * FROM npcs WHERE status = 'active' ORDER BY id"):
        npc = {
            k: json.loads(v) if k in ("look", "persona", "page_ids") and isinstance(v, str) else v
            for k, v in row.items()
        }
        found = (db.one("SELECT * FROM pages WHERE id=?", (i,)) for i in npc["page_ids"] or [])
        pages = [p for p in found if p and p["status"] == "active"]
        if pages:
            out.append({**npc, "pages": pages})
    return out


def owner(db: Database, page_id: str | None) -> str:
    """The id of the NPC that runs a page. Empty when nobody does."""

    if not page_id:
        return ""
    return next((n["id"] for n in npcs(db) if page_id in n["page_ids"]), "")


def may_use(reading: dict[str, Any], npc_id: str) -> bool:
    """What one NPC watched never reaches another's reels. Screenshots belong to everyone."""

    return (reading.get("npc") or npc_id) == npc_id


def digest(db: Database, npc_id: str) -> dict[str, Any]:
    return dict(db.get_setting(f"feed_lessons:{npc_id}") or {}) if npc_id else {}


TITLE_RULES = "title_rules"  # saved by title_test.py, only when they beat luck


def title_rules(db: Database, page_id: str | None) -> list[str]:
    """Which topics and titles spread, for whoever chooses what a reel is about."""

    saved = db.get_setting(f"{TITLE_RULES}:{owner(db, page_id)}") if winners.is_on(db) else None
    return [f"{r['rule']} (seen on: youtube)" for r in (saved or {}).get("rules", [])]


def advice(db: Database, page_id: str | None) -> list[str]:
    """What this page's own NPC learned about any part of a video, best proven first."""

    npc_id = owner(db, page_id)
    return [
        *winners.advice(db, npc_id),
        *hunches.advice(db, npc_id),
        *(
            (f"{x['about']}: " if x.get("about") else "")
            + f"{x['lesson']} (seen on: {', '.join(x.get('platforms') or ['unknown'])})"
            for x in digest(db, npc_id).get("lessons", [])
        ),
    ]
