"""The pilot's daily loop: a few reels a day to approve or kill, manual posting, and the
numbers typed in 48 hours after each post.

"Done" for the pilot (from the plan): 3 reels posted a day for 7 days (21 reels), with views,
retention, shares and followers gained recorded for each.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from content_lab_factory.db import Database, now_iso
from content_lab_factory.pilot.pages import PageError, PageStore
from content_lab_factory.reels.line import ReelLine

PILOT_DAYS = 7
RESULTS_AFTER_HOURS = 48
FRACTIONS = ("avg_watch_seconds", "retention_pct", "skip_pct")
RESULT_FIELDS = (
    "views",
    "reach",
    "likes",
    "comments",
    "shares",
    "saves",
    "follows",
    "avg_watch_seconds",
    "retention_pct",
    "skip_pct",
)
LIVE = ("queued", "planning", "rendering", "ready", "needs_look", "approved", "posted")


class Pilot:
    def __init__(self, *, db: Database, pages: PageStore, line: ReelLine, tz: str) -> None:
        self.db = db
        self.pages = pages
        self.line = line
        self.tz = ZoneInfo(tz)

    def today(self) -> str:
        return datetime.now(UTC).astimezone(self.tz).date().isoformat()

    def local_date(self, iso: str) -> str:
        return datetime.fromisoformat(iso).astimezone(self.tz).date().isoformat()

    # ---- the day's queue ------------------------------------------------------------------
    def day(self, page_id: str, day: str | None = None) -> list[dict[str, Any]]:
        return self.db.all(
            "SELECT * FROM reels WHERE page_id = ? AND for_date = ? ORDER BY created_at, id",
            (page_id, day or self.today()),
        )

    def fill(self, page_id: str, day: str | None = None, *, run: bool = True) -> list[str]:
        """Queue enough reels for the day to reach the page's daily target (killed ones
        don't count, so killing a reel and filling again makes a replacement)."""

        page = self.pages.require(page_id)
        if page["status"] == "paused":
            raise PageError(f"{page['handle']} is paused")
        if page["dna_status"] != "approved":
            raise PageError("approve the Page DNA before making reels for this page")
        needs_cast = self.pages.niche_of(page_id) != "cooking"  # faceless pages have no cast
        if needs_cast and not [
            c for c in self.pages.characters(page_id) if c["status"] == "approved"
        ]:
            raise PageError("approve the recurring couple before making reels for this page")
        day = day or self.today()
        live = [r for r in self.day(page_id, day) if r["status"] in LIVE]
        missing = page["daily_target"] - len(live)
        if missing <= 0:
            return []
        return self.line.queue(
            template_id=page["template_id"],
            page_id=page_id,
            count=missing,
            for_date=day,
            run=run,
        )

    # ---- posting & results ------------------------------------------------------------------
    def mark_posted(
        self, reel_id: str, *, post_url: str = "", posted_at: str | None = None
    ) -> dict[str, Any]:
        reel = self.line.require(reel_id)
        if reel["status"] not in ("approved", "posted"):
            raise PageError("approve the reel before marking it posted")
        when = posted_at or now_iso()
        try:
            stamp = datetime.fromisoformat(when)
        except ValueError as exc:
            raise PageError("posted time isn't a valid date and time") from exc
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=self.tz)
        if stamp > datetime.now(UTC) + timedelta(minutes=5):
            raise PageError("posted time is in the future")
        url = post_url.strip()
        if url and not url.startswith(("https://www.instagram.com/", "https://instagram.com/")):
            raise PageError("paste the Instagram link of the post (https://www.instagram.com/…)")
        self.db.execute(
            "UPDATE reels SET status = 'posted', posted_at = ?, post_url = ?, updated_at = ?"
            " WHERE id = ?",
            (stamp.astimezone(UTC).isoformat(timespec="seconds"), url or None, now_iso(), reel_id),
        )
        if reel["page_id"] and not self.pages.require(reel["page_id"]).get("pilot_start"):
            self.pages.update(reel["page_id"], pilot_start=self.local_date(stamp.isoformat()))
        self.db.log_event(reel_id, "posted", {"url": url} if url else {})
        return self.line.require(reel_id)

    def add_result(self, reel_id: str, values: dict[str, Any], note: str = "") -> dict[str, Any]:
        reel = self.line.require(reel_id)
        if reel["status"] != "posted" or not reel["posted_at"]:
            raise PageError("mark the reel as posted before adding its numbers")
        clean: dict[str, Any] = {}
        for key in RESULT_FIELDS:
            value = values.get(key)
            if value in (None, ""):
                clean[key] = None
                continue
            number = float(value)
            if number < 0:
                raise PageError(f"{key.replace('_', ' ')} can't be negative")
            clean[key] = number if key in FRACTIONS else int(number)
        if clean["retention_pct"] is not None and clean["retention_pct"] > 100:
            raise PageError("retention is a percentage (0-100)")
        if clean["skip_pct"] is not None and clean["skip_pct"] > 100:
            raise PageError("skipped is a percentage (0-100)")
        if clean["retention_pct"] is None and clean["avg_watch_seconds"] is not None:
            length = float(((reel.get("qa") or {}).get("media") or {}).get("duration") or 0)
            if length > 0:
                clean["retention_pct"] = round(
                    min(100.0, 100 * clean["avg_watch_seconds"] / length), 1
                )
        if clean["views"] is None:
            raise PageError("views are needed")
        posted = datetime.fromisoformat(reel["posted_at"])
        hours = round((datetime.now(UTC) - posted).total_seconds() / 3600, 1)
        with self.db.tx() as conn:
            conn.execute(
                "INSERT INTO results(reel_id, views, reach, likes, comments, shares, saves, follows,"
                " avg_watch_seconds, retention_pct, skip_pct, hours_after_post, note, entered_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    reel_id,
                    *(clean[k] for k in RESULT_FIELDS),
                    hours,
                    note.strip() or None,
                    now_iso(),
                ),
            )
        self.db.log_event(reel_id, "results", {"views": clean["views"], "hours": hours})
        return self.latest_result(reel_id) or {}

    def latest_result(self, reel_id: str) -> dict[str, Any] | None:
        return self.db.one(
            "SELECT * FROM results WHERE reel_id = ? ORDER BY id DESC LIMIT 1", (reel_id,)
        )

    # ---- where the pilot stands ----------------------------------------------------------------
    def status(self, page_id: str) -> dict[str, Any]:
        page = self.pages.require(page_id)
        today = self.today()
        posted = self.db.all(
            "SELECT * FROM reels WHERE page_id = ? AND status = 'posted' ORDER BY posted_at",
            (page_id,),
        )
        start = page.get("pilot_start")
        days: list[dict[str, Any]] = []
        target = page["daily_target"]
        in_window: list[dict[str, Any]] = []
        if start:
            first = date.fromisoformat(start)
            for i in range(PILOT_DAYS):
                d = (first + timedelta(days=i)).isoformat()
                on_day = [r for r in posted if self.local_date(r["posted_at"]) == d]
                in_window += on_day
                with_results = [r for r in on_day if self.latest_result(r["id"])]
                days.append(
                    {
                        "date": d,
                        "posted": len(on_day),
                        "with_results": len(with_results),
                        "target": target,
                        "is_today": d == today,
                        "future": d > today,
                    }
                )
        now = datetime.now(UTC)
        due, waiting = [], []
        for reel in posted:
            if self.latest_result(reel["id"]):
                continue
            ready_at = datetime.fromisoformat(reel["posted_at"]) + timedelta(
                hours=RESULTS_AFTER_HOURS
            )
            item = {
                "id": reel["id"],
                "hook": (reel.get("plan") or {}).get("hook"),
                "posted_at": reel["posted_at"],
                "post_url": reel["post_url"],
                "results_from": ready_at.isoformat(timespec="minutes"),
            }
            (due if ready_at <= now else waiting).append(item)
        goal = PILOT_DAYS * target
        recorded = sum(1 for r in in_window if self.latest_result(r["id"]))
        return {
            "page_id": page_id,
            "today": today,
            "pilot_start": start,
            "goal": goal,
            "posted": min(len(in_window), goal) if start else 0,
            "recorded": min(recorded, goal),
            "done": bool(start)
            and all(d["posted"] >= target and d["with_results"] >= target for d in days),
            "days": days,
            "results_due": due,
            "results_waiting": waiting,
            "today_reels": [self._brief(r) for r in self.day(page_id, today)],
        }

    def results_table(self, page_id: str) -> dict[str, Any]:
        from content_lab_factory.reels.outcomes import ideas
        rows = []
        for reel in self.db.all(
            "SELECT * FROM reels WHERE page_id = ? AND status = 'posted' ORDER BY posted_at DESC",
            (page_id,),
        ):
            result = self.latest_result(reel["id"])
            rows.append(self._brief(reel) | {"result": result})
        measured = [r["result"] for r in rows if r["result"]]

        def avg(key: str) -> float | None:
            values = [m[key] for m in measured if m.get(key) is not None]
            return round(sum(values) / len(values), 1) if values else None

        return {
            "reels": rows,
            "averages": {k: avg(k) for k in ("views", "retention_pct", "shares", "follows")},
            "measured": len(measured),
            "ideas": ideas(self.db, page_id),
        }

    @staticmethod
    def _brief(reel: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": reel["id"],
            "status": reel["status"],
            "hook": (reel.get("plan") or {}).get("hook"),
            "for_date": reel["for_date"],
            "posted_at": reel["posted_at"],
            "post_url": reel["post_url"],
            "cost_gbp": reel["cost_gbp"],
            "has_video": bool(reel.get("package_dir")),
            "updated_at": reel["updated_at"],
        }
