"""Make chosen reels again from the choices they were first made with.

A redo is a new reel: the same page, topic, angle, kind, template, look and drawing quality,
with a freshly written script. The first one stays as it was, so nothing is lost if the second
is worse, and each keeps its own cost limit.
"""

from __future__ import annotations

from typing import Any

from content_lab_factory.db import Database
from content_lab_factory.reels.line import (
    ReelError,
    ReelLine,
    only_the_facts_failed,
    only_the_pictures_failed,
    only_the_voice_failed,
)
from content_lab_factory.reels.telling import films
from content_lab_factory.spend import MORE_GBP
from content_lab_factory.studio.formats import template_kind

BUSY = ("queued", "planning", "rendering")
# A post that went out keeps its place in the page's plan; anything else hands it to the redo.
KEPT = ("approved", "posted")


def links(db: Database) -> dict[str, str]:
    """Each redone reel's newest redo."""

    rows = db.all("SELECT key, value FROM settings WHERE key LIKE 'redo_of:%' ORDER BY key")
    newest: dict[str, str] = {}
    for row in rows:
        new = row["key"].removeprefix("redo_of:")
        old = str(db.get_setting(row["key"]))
        newest[old] = max(new, newest.get(old, ""), key=lambda i: (len(i), i))
    return newest


def why_not(line: ReelLine, reel: dict[str, Any], redone: dict[str, str]) -> str | None:
    """The reason this reel can't be made again, or None when it can."""

    if reel["status"] in BUSY:
        return "is still being made"
    newer = line.get(redone.get(reel["id"], ""))
    if newer and newer["status"] in BUSY:
        return f"is already being redone as {newer['id']}"
    brief = line.db.get_setting(f"reel_brief:{reel['id']}") or {}
    if reel["template_id"]:
        row = line.templates.get(reel["template_id"]) or brief.get("card_template")
        if row is None:
            return "used a template that no longer exists"
        kind = brief.get("kind") or template_kind(line.db, row)
    elif not brief:
        return "wasn't made from choices saved here"
    else:
        kind = brief.get("kind")
    if kind == "real":
        return "is real-life video, which is not built yet"
    if reel["page_id"]:
        page = line.db.one("SELECT * FROM pages WHERE id = ?", (reel["page_id"],))
        if page is None:
            return "belongs to a page that no longer exists"
        if page["status"] == "paused":
            return f"belongs to {page['handle']}, which is paused"
        if page["dna_status"] != "approved":
            return f"belongs to {page['handle']}, whose Page DNA isn't approved"
    return None


def sort_out(
    line: ReelLine, reel_ids: list[str]
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """The reels that can be redone, in the order asked for, and why the others can't."""

    redone = links(line.db)
    ready, skipped = [], []
    for reel_id in dict.fromkeys(reel_ids):
        reel = line.get(reel_id)
        why = "no longer exists" if reel is None else why_not(line, reel, redone)
        if why:
            skipped.append({"id": reel_id, "why": why})
        else:
            ready.append(reel)
    return ready, skipped


def price_plan(line: ReelLine, reels: list[dict[str, Any]]) -> dict[str, list[tuple[str | None, int]]]:
    """What there is to make at each drawing quality, for the usual batch estimate."""

    plan: dict[str, list[tuple[str | None, int]]] = {}
    for reel in reels:
        brief = line.db.get_setting(f"reel_brief:{reel['id']}") or {}
        template = None if brief.get("kind") == "animation" else reel["template_id"]
        level = "" if template else str(brief.get("quality") or "")
        plan.setdefault(level, []).append((template, 1))
    return plan


#: Planning the scenes, painting what is new and the picture check, with the script and voices paid
#: for. REEL_0064 was 7.1p: two rounds of scenes at 3.4p each, and the second is usual.
DRAW_AGAIN_GBP = 0.07


#: The same for a reel over real clips, whose clips are free: choosing them again. REEL_0103's was 0.6p.
CLIPS_AGAIN_GBP = 0.02


def again_gbp(line: ReelLine, reel: dict[str, Any]) -> float:
    clips = films(line.db.get_setting(f"reel_brief:{reel['id']}"))
    return min(CLIPS_AGAIN_GBP if clips else DRAW_AGAIN_GBP, most_gbp(line, reel))


def most_gbp(line: ReelLine, reel: dict[str, Any]) -> float:
    cap = line.maker.spend.cap_for(line.db.get_setting(f"reel_brief:{reel['id']}"))  # extra money was for that go only
    clips = films(line.db.get_setting(f"reel_brief:{reel['id']}")) and only_the_pictures_failed(line.db, reel)
    shared = clips or only_the_facts_failed(line.db, reel)  # one limit for both goes
    spend = line.maker.spend
    return max(cap - spend.spent_on(reel["id"]) - spend.spent_before(reel["id"]), 0.0) if shared else cap


def drawn_again(line: ReelLine, reels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The ones whose script and voices are kept, because only their pictures or their voice failed,
    or whose script is kept, because one line of it did."""

    return [
        r for r in reels
        if (line.db.get_setting(f"reel_brief:{r['id']}") or {}).get("kind") == "animation"
        and (only_the_pictures_failed(line.db, r) or only_the_voice_failed(line.db, r) or only_the_facts_failed(line.db, r))
    ]  # fmt: skip


def redo(line: ReelLine, reel_ids: list[str], *, run: bool = True, more_gbp: float = 0.0, same_clips: bool = False, lines: dict[str, str] | None = None) -> dict[str, Any]:  # fmt: skip
    """Queue each reel again. Two presses at once can't make the same redo twice. ``more_gbp`` gives
    one stopped or weak clip reel another go at its pictures for that much and no more, when a person has said
    yes to it, whatever is left of its limit. ``same_clips`` cuts a finished clip reel
    again from the very same script, voice and clips, for nothing: only the timing is new. ``lines`` puts a
    person's own wording into a script that stopped at a line ({old: new}); it is reported on, never rewritten."""

    made: list[dict[str, str]] = []
    clips = False
    with line.db.tx():
        ready, skipped = sort_out(line, reel_ids)
        if more_gbp:
            brief = line.db.get_setting(f"reel_brief:{ready[0]['id']}") if len(ready) == 1 else None
            clips = films(brief) and only_the_pictures_failed(line.db, ready[0], paid=True)
            if len(ready) != 1 or not (clips or only_the_facts_failed(line.db, ready[0])):
                raise ReelError("Only one stopped or weak Real clips reel, or one stopped at a line, can be finished with more money")
            if clips and more_gbp > MORE_GBP:
                raise ReelError(f"Choosing clips again never needs more than {MORE_GBP * 100:.0f}p")
        if lines and not (len(ready) == 1 and only_the_facts_failed(line.db, ready[0])):
            raise ReelError("Only a reel that stopped at a line can be finished with other lines")
        if same_clips and (more_gbp or any(not line.clips_of(reel) for reel in ready)):
            raise ReelError("Only a finished Real clips reel can be cut again from the same clips")
        for reel in ready:
            brief = line.db.get_setting(f"reel_brief:{reel['id']}")
            template = line.templates.get(reel["template_id"]) if reel["template_id"] else None
            if brief and brief.get("card_template") and template and template["status"] == "active":
                # Edits made to the design since then are wanted; an archived one stays as it was.
                brief = {**brief, "card_template": template}
            new = line.add(template_id=reel["template_id"], page_id=reel["page_id"], brief=brief)
            line.db.set_setting(f"redo_of:{new}", reel["id"])
            line.db.set_setting(f"same_clips:{new}", same_clips)
            if lines:
                line.db.set_setting(f"lines_for:{new}", lines)
            if more_gbp or same_clips:
                # On the new reel, so that the yes is for this one go and the old one's price stays what it was.
                spend = line.maker.spend
                spent = spend.spent_on(reel["id"]) + spend.spent_before(reel["id"])
                line.db.set_setting(f"script_from:{new}", reel["id"])  # counted from the start, whatever happens
                # A reel stopped at a line still has its voice and pictures to pay for: on top of what is left.
                before = spent - spend.cap_for(brief) if same_clips or clips else 0.0
                line.db.set_setting(f"more_for:{new}", round(before + more_gbp, 6))
            line.db.execute(
                "DELETE FROM instagram_posts WHERE reel_id=? AND state IN ('queued','retry','failed','tested')",
                (reel["id"],),
            )
            line.db.execute("DELETE FROM auto_candidates WHERE reel_id=?", (reel["id"],))
            line.db.log_event(reel["id"], "redone", {"as": new})
            if reel["status"] not in KEPT:
                line.db.execute(
                    "UPDATE planned_posts SET reel_id = ? WHERE reel_id = ? AND status = 'made'",
                    (new, reel["id"]),
                )
            made.append({"id": new, "redo_of": reel["id"]})
        if len(made) > 1:
            batch = [m["id"] for m in made]
            for reel_id in batch:
                line.db.set_setting(f"batch:{reel_id}", batch)
    if run:
        for m in made:
            line.start(m["id"])
    if not made and skipped:
        raise ReelError("; ".join(f"{s['id']} {s['why']}" for s in skipped))
    return {"made": made, "skipped": skipped}
