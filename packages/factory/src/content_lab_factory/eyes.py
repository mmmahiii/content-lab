"""The system's eyes: reels spotted in the feed, read by Claude, ranked into a trend board.

v1 works from screenshots the owner pastes while scrolling normally (no bot ever touches
Instagram). For each screenshot Claude's cheapest model writes down the hook, its style, the
format, the first frame and the numbers on screen. Code then scores each sighting and adds
them up into a board: which formats and hook styles are winning, which of our templates match
them, and which winning formats have no template yet.

The board feeds the reel line: the template "mix" leans towards templates with evidence
(about 70% of reels; the rest keep exploring), and the planner gets real top hooks as
examples of the shape, never as words to copy.
"""

from __future__ import annotations

import math
import random
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from content_lab_factory import scrollers
from content_lab_factory.db import Database, dumps, now_iso
from content_lab_factory.media import sha256_file
from content_lab_factory.providers.llm import ClaudeWriter, WriterUnavailable
from content_lab_factory.spend import SpendBlocked

# The cheapest Claude reads screenshots, whatever model writes the reels.
READER_MODEL = "claude-haiku-5-5"
# Share of template picks that follow the evidence; the rest keep exploring.
EXPLOIT_SHARE = 0.7
# Sightings fade: one four weeks old counts for a quarter of a new one.
HALF_LIFE_DAYS = 14.0
# What Meta told us about a watched reel. The picture never overrules it.
WATCHED_FACTS = ("page_handle", "niche", "caption_excerpt", "likes", "comments", "views")
WATCHED_NOTES = {
    "opening": "These are the reel's own frames at 0, 1 and 2 seconds, left to right, not a"
    " phone screenshot. The left frame is the first frame. Say in first_frame if something"
    " striking changes by the third.",
    "cover": "This is the reel's cover picture, not a phone screenshot. It may not be the"
    " first frame.",
}
# Below this, the board is too thin to steer the mix.
MIN_EVIDENCE = 3


HookStyle = Literal[
    "warning",
    "how_to",
    "pov",
    "secret",
    "confession",
    "list",
    "before_after",
    "question",
    "relatable",
    "hot_take",
    "story",
    "challenge",
    "dialogue",
    "other",
]
Format = Literal[
    "notes_app",
    "text_thread",
    "pov_over_footage",
    "slideshow",
    "talking_to_camera",
    "skit",
    "list_overlay",
    "then_vs_now",
    "vlog_clips",
    "tutorial",
    "other",
]

HOOK_STYLE_LABELS = {
    "warning": "Warning",
    "how_to": "How to",
    "pov": "POV",
    "secret": "Secret",
    "confession": "Confession",
    "list": "List",
    "before_after": "Before and after",
    "question": "Question",
    "relatable": "Relatable moment",
    "hot_take": "Hot take",
    "story": "Story",
    "challenge": "Challenge or trend",
    "dialogue": "Me / him dialogue",
    "other": "Other",
}
FORMAT_LABELS = {
    "notes_app": "Notes app",
    "text_thread": "Text thread",
    "pov_over_footage": "POV text over footage",
    "slideshow": "Photo slideshow",
    "talking_to_camera": "Talking to camera",
    "skit": "Acted skit",
    "list_overlay": "List over a scene",
    "then_vs_now": "Then vs now",
    "vlog_clips": "Vlog clips",
    "tutorial": "How-to",
    "other": "Other",
}


def _require_reading_fields(schema: dict[str, Any]) -> None:
    # Haiku rejects the many possible combinations of optional fields. Ask for a
    # fixed set of keys, keeping local defaults for partial readings edited by hand.
    schema["required"] = list(schema["properties"])


class ReelReading(BaseModel):
    """What one screenshot of a reel shows."""

    model_config = ConfigDict(json_schema_extra=_require_reading_fields)

    is_reel: bool = Field(description="false if this isn't a screenshot of a short video post")
    page_handle: str = Field(default="", max_length=80, description="the poster's @handle if shown")
    hook_text: str = Field(
        default="",
        max_length=300,
        description="the main on-screen text, word for word (the hook). Empty if none",
    )
    niche: str = Field(
        default="",
        max_length=30,
        description="what the reel is about in one or two lowercase words: cooking, couples...",
    )
    hook_style: HookStyle = "other"
    format: Format = "other"
    first_frame: str = Field(
        default="",
        max_length=200,
        description="what is on screen at 0 seconds and how it says what the reel is about"
        " at a glance: the main thing shown, any big words, any odd detail",
    )
    feel: str = Field(default="", max_length=80, description="the mood in a few words")
    sound: str = Field(
        default="",
        max_length=120,
        description="song name or 'original audio' if shown on screen, else empty",
    )
    caption_excerpt: str = Field(default="", max_length=200)
    likes: str = Field(default="", max_length=20, description="exactly as shown, e.g. 12.4K")
    comments: str = Field(default="", max_length=20)
    shares: str = Field(default="", max_length=20)
    views: str = Field(default="", max_length=20)
    why_it_works: str = Field(
        default="", max_length=200, description="one plain sentence on why it grabs people"
    )
    closest_template: str = Field(
        default="",
        max_length=20,
        description="id of the closest template from the list, or empty if none is close",
    )


SYSTEM = """You study screenshots of short vertical videos (Instagram Reels, TikToks) that \
did well, for a small studio that runs pages in different niches (cooking, couples and \
more). Use empty strings for missing details and "other" for unknown styles or formats. \
Read only what the screenshot shows; never guess numbers. Copy on-screen text exactly. Numbers: copy them as \
shown (12.4K, 1.2M, 845). Choose the closest hook style and format. For closest_template, \
pick a template only if a reel made from it would look and read like this one."""


def parse_count(raw: str | None) -> int | None:
    """'12.4K' -> 12400, '1,204' -> 1204, '1.2M' -> 1200000, '' -> None."""

    if not raw:
        return None
    text = raw.strip().lower().replace(",", "").replace(" ", "")
    match = re.match(r"^(\d+(?:\.\d+)?)([km]?)", text)
    if not match:
        return None
    value = float(match.group(1)) * {"": 1, "k": 1_000, "m": 1_000_000}[match.group(2)]
    return round(value)


def weight(reading: dict[str, Any], *, created_at: str, now: datetime | None = None) -> float:
    """How much one sighting counts. Being picked by a person is worth 1; big numbers and a
    lot of comments for the likes add up to 2 more. Older sightings fade. YouTube doesn't let
    apps turn its numbers into a score, so its videos all start equal."""

    likes = parse_count(reading.get("likes")) or 0
    comments = parse_count(reading.get("comments")) or 0
    shares = parse_count(reading.get("shares")) or 0
    if reading.get("platform") == "youtube":
        likes = comments = shares = 0
    engagement = likes + 3 * comments + 2 * shares
    w = 1.0 + min(1.5, math.log10(1 + engagement) / 4)
    if likes and comments / likes >= 0.02:
        w += 0.5  # people felt something enough to write
    now = now or datetime.now(UTC)
    age_days = max(0.0, (now - datetime.fromisoformat(created_at)).total_seconds() / 86400)
    return round(w * 0.5 ** (age_days / HALF_LIFE_DAYS), 3)


class EyesStore:
    def __init__(
        self,
        *,
        db: Database,
        files_dir: Path,
        writer: ClaudeWriter,
        templates: Any,
    ) -> None:
        self.db = db
        self.files_dir = files_dir
        self.writer = writer
        self.templates = templates
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="eyes")
        # A reading cut off by a restart would say "Reading…" forever: offer Read again.
        self.db.execute(
            "UPDATE sightings SET status = 'waiting', error = ?, updated_at = ?"
            " WHERE status = 'reading'",
            ("The app closed while this was being read. Press Read again.", now_iso()),
        )

    # ---- sightings ------------------------------------------------------------------------
    def add_screenshot(
        self,
        file: Path,
        *,
        note: str = "",
        link: str = "",
        run: bool = True,
        source: str = "screenshot",
    ) -> dict[str, Any]:
        folder = self.files_dir / "eyes"
        folder.mkdir(parents=True, exist_ok=True)
        digest = sha256_file(file)[:16]
        # Claim one reading even for concurrent uploads. Old Windows records used
        # a backslash, so include both spellings when checking the existing library.
        with self.db.tx():
            existing = self.db.one(
                "SELECT id FROM sightings WHERE file LIKE ? OR file LIKE ?",
                (f"eyes/{digest}%", f"eyes\\{digest}%"),
            )
            if existing:
                return self.require(existing["id"])
            target = folder / f"{digest}{file.suffix.lower() or '.png'}"
            shutil.copyfile(file, target)
            sighting_id = self.db.next_id("SEEN")
            stamp = now_iso()
            self.db.execute(
                "INSERT INTO sightings(id, source, file, link, note, status, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, 'reading', ?, ?)",
                (
                    sighting_id,
                    source,
                    target.relative_to(self.files_dir).as_posix(),
                    link.strip() or None,
                    note.strip() or None,
                    stamp,
                    stamp,
                ),
            )
            self.db.log_event(sighting_id, "spotted", {"source": source})
        if run:
            self._pool.submit(self._read_safely, sighting_id)
        else:
            self._read_safely(sighting_id)
        return self.require(sighting_id)

    def add_watched(
        self,
        sighting_id: str,
        file: Path,
        *,
        shows: Literal["opening", "cover"],
        times_usual: float,
        facts: dict[str, str],
    ) -> dict[str, Any]:
        """A watchlist reel's opening, read now. Trying again replaces a failed read."""

        target = self.files_dir / "eyes" / f"{sighting_id}{file.suffix.lower()}"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, target)
        stamp = now_iso()
        note = f"{WATCHED_NOTES[shows]} It did {times_usual:.1f}x this page's usual numbers."
        self.db.execute(
            "INSERT INTO sightings(id, source, file, note, status, reading, created_at, updated_at)"
            " VALUES (?, 'watchlist', ?, ?, 'reading', ?, ?, ?)"
            " ON CONFLICT(id) DO UPDATE SET file=excluded.file, note=excluded.note,"
            " status='reading', error=NULL, reading=excluded.reading, updated_at=excluded.updated_at",
            (
                sighting_id,
                target.relative_to(self.files_dir).as_posix(),
                note,
                dumps(facts),
                stamp,
                stamp,
            ),
        )
        self._read_safely(sighting_id)
        return self.require(sighting_id)

    def reread(self, sighting_id: str, *, run: bool = True) -> dict[str, Any]:
        # Claim the read atomically so a double click can't buy the same reading twice.
        claimed = self.db.execute(
            "UPDATE sightings SET status = 'reading', error = NULL, updated_at = ?"
            " WHERE id = ? AND file IS NOT NULL AND status != 'reading'",
            (now_iso(), sighting_id),
        )
        if not claimed.rowcount:
            return self.require(sighting_id)
        if run:
            self._pool.submit(self._read_safely, sighting_id)
        else:
            self._read_safely(sighting_id)
        return self.require(sighting_id)

    def remove(self, sighting_id: str) -> None:
        row = self.require(sighting_id)
        self.db.execute("DELETE FROM sightings WHERE id = ?", (sighting_id,))
        if row.get("file"):
            (self.files_dir / row["file"]).unlink(missing_ok=True)

    def fix(self, sighting_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        """The owner corrects what Claude read (numbers, hook, style or format)."""

        row = self.require(sighting_id)
        reading = dict(row["reading"] or {})
        allowed = {
            "hook_text",
            "hook_style",
            "format",
            "likes",
            "comments",
            "shares",
            "views",
            "closest_template",
        }
        for key, value in changes.items():
            if key in allowed and value is not None:
                reading[key] = str(value).strip()
        clean = ReelReading.model_validate({"is_reel": True, **reading}).model_dump()
        clean = {**reading, **clean}  # keep what other finders add: the lesson, the platform
        self._set(sighting_id, reading=clean, status="read", error=None)
        return self.require(sighting_id)

    def get(self, sighting_id: str) -> dict[str, Any] | None:
        return self.db.one("SELECT * FROM sightings WHERE id = ?", (sighting_id,))

    def require(self, sighting_id: str) -> dict[str, Any]:
        row = self.get(sighting_id)
        if row is None:
            raise KeyError(sighting_id)
        return row

    def list(self, limit: int = 200, *, exclude_source: str | None = None) -> list[dict[str, Any]]:
        """Newest first, in one query (hook drops add hundreds of rows a day)."""

        where = " WHERE source != ?" if exclude_source else ""
        params: tuple[Any, ...] = (exclude_source, limit) if exclude_source else (limit,)
        rows = self.db.all(
            f"SELECT * FROM sightings{where} ORDER BY created_at DESC, id DESC LIMIT ?", params
        )
        for row in rows:
            row["weight"] = (
                weight(row["reading"], created_at=row["created_at"])
                if row["status"] == "read"
                else 0.0
            )
        return rows

    def path(self, sighting_id: str) -> Path | None:
        row = self.get(sighting_id)
        return self.files_dir / row["file"] if row and row.get("file") else None

    def wait_idle(self) -> None:
        self._pool.submit(lambda: None).result()

    def _set(self, sighting_id: str, **fields: Any) -> None:
        sets, values = [], []
        for key, value in fields.items():
            sets.append(f"{key} = ?")
            values.append(dumps(value) if key == "reading" else value)
        sets.append("updated_at = ?")
        values.append(now_iso())
        self.db.execute(
            f"UPDATE sightings SET {', '.join(sets)} WHERE id = ?", (*values, sighting_id)
        )

    def _read_safely(self, sighting_id: str) -> None:
        try:
            self._read(sighting_id)
        except Exception as exc:  # noqa: BLE001 - one bad screenshot never stops the queue
            self._set(sighting_id, status="failed", error=str(exc)[:300])

    def _read(self, sighting_id: str) -> None:
        row = self.require(sighting_id)
        path = self.files_dir / row["file"]
        if not self.writer.enabled:
            self._set(
                sighting_id,
                status="waiting",
                error="Add a Claude key in Settings, then press Read again.",
            )
            return
        templates = [
            f"{t['id']}: {t['spec'].get('reel_type') or t['name']}"
            + (f" ({t['spec']['niche']} pages)" if t["spec"].get("niche") else "")
            for t in self.templates.list(status="active")
        ]
        prompt = (
            "Our templates:\n"
            + ("\n".join(templates) or "none")
            + (f"\n\nNote: {row['note']}" if row.get("note") else "")
            + "\n\nRead this picture."
        )
        try:
            if row["source"] == "recording":
                from content_lab_factory.scroll import read_sheet

                reading = read_sheet(self, path, sighting_id)
            else:
                reading = self.writer.structured(
                    purpose="eyes_read",
                    system=SYSTEM,
                    prompt=prompt,
                    output=ReelReading,
                    images=[path],
                    subject=sighting_id,
                    max_tokens=3000,
                    effort="low",
                    estimate_input_tokens=900,
                    model=READER_MODEL,
                )
        except SpendBlocked as exc:
            self._set(sighting_id, status="waiting", error=str(exc)[:300])
            return
        except WriterUnavailable as exc:
            self._set(sighting_id, status="failed", error=str(exc)[:300])
            return
        data = reading.model_dump()
        if row["source"] == "watchlist":
            data["is_reel"] = True
            data.update({k: (row["reading"] or {}).get(k, "") for k in WATCHED_FACTS})
            data["platform"] = "instagram"
            if WATCHED_NOTES["cover"] in (row.get("note") or "") and data["first_frame"]:
                data["first_frame"] = ("Cover picture: " + data["first_frame"])[:200]
        if row["source"] == "recording":
            data["lesson"] = data["why_it_works"]
        known = {t["id"] for t in self.templates.list(status="active")}
        if data.get("closest_template") not in known:
            data["closest_template"] = ""
        self._set(
            sighting_id,
            reading=data,
            status="read" if data["is_reel"] else "not_a_reel",
            error=None,
        )
        self.db.log_event(
            sighting_id, "read", {"format": data["format"], "hook_style": data["hook_style"]}
        )

    # ---- the trend board ----------------------------------------------------------------
    def board(self) -> dict[str, Any]:
        rows = [r for r in self.list(limit=2000) if r["status"] == "read"]
        active = {t["id"]: t for t in self.templates.list(status="active")}

        def tally(key: str, labels: dict[str, str]) -> list[dict[str, Any]]:
            groups: dict[str, dict[str, Any]] = {}
            for r in rows:
                value = r["reading"].get(key) or "other"
                g = groups.setdefault(
                    value,
                    {
                        "id": value,
                        "label": labels.get(value, value),
                        "score": 0.0,
                        "count": 0,
                        "examples": [],
                    },
                )
                g["score"] += r["weight"]
                g["count"] += 1
                if r["reading"].get("hook_text"):
                    g["examples"].append((r["weight"], r["reading"]["hook_text"], r["id"]))
            out = []
            for g in groups.values():
                g["score"] = round(g["score"], 2)
                g["examples"] = [
                    {"hook": h, "sighting": s}
                    for _, h, s in sorted(g["examples"], key=lambda e: -e[0])[:3]
                ]
                out.append(g)
            return sorted(out, key=lambda g: -g["score"])

        templates: dict[str, dict[str, Any]] = {}
        gaps: dict[str, dict[str, Any]] = {}
        for r in rows:
            tid = r["reading"].get("closest_template") or ""
            if tid in active:
                t = templates.setdefault(
                    tid, {"id": tid, "name": active[tid]["name"], "score": 0.0, "count": 0}
                )
                t["score"] += r["weight"]
                t["count"] += 1
            else:
                fmt = r["reading"].get("format") or "other"
                style = r["reading"].get("hook_style") or "other"
                key = f"{fmt}+{style}"
                g = gaps.setdefault(
                    key,
                    {
                        "id": key,
                        "label": f"{FORMAT_LABELS.get(fmt, fmt)} with a "
                        f"{HOOK_STYLE_LABELS.get(style, style).lower()} hook",
                        "score": 0.0,
                        "count": 0,
                        "examples": [],
                    },
                )
                g["score"] += r["weight"]
                g["count"] += 1
                if r["reading"].get("hook_text"):
                    g["examples"].append(r["reading"]["hook_text"])
        for collection in (templates, gaps):
            for item in collection.values():
                item["score"] = round(item["score"], 2)
                if "examples" in item:
                    item["examples"] = item["examples"][:3]
        return {
            "sightings": len(rows),
            "formats": tally("format", FORMAT_LABELS),
            "hook_styles": tally("hook_style", HOOK_STYLE_LABELS),
            "templates": sorted(templates.values(), key=lambda t: -t["score"]),
            # Winning looks we can't make yet: suggestions for new templates.
            "gaps": [
                g for g in sorted(gaps.values(), key=lambda g: -g["score"]) if g["count"] >= 2
            ][:5],
            "matched": sum(t["count"] for t in templates.values()),
            "needed": MIN_EVIDENCE,
            "steering": sum(t["count"] for t in templates.values()) >= MIN_EVIDENCE,
            "exploit_share": EXPLOIT_SHARE,
        }

    def preview(self, board: dict[str, Any] | None = None) -> dict[str, Any]:
        """What the next reels will use: each template's rough chance of being picked, and
        the feed hooks the writer will be shown for the likeliest one."""

        board = board or self.board()
        active = {t["id"]: t["name"] for t in self.templates.list(status="active")}
        if not active:
            return {"chances": [], "hooks": [], "template": None}
        evidence = {t["id"]: t["score"] for t in board["templates"] if t["id"] in active}
        total = sum(evidence.values())
        steering = board["steering"] and total > 0
        chances = []
        for tid, name in active.items():
            even = 1 / len(active)
            share = (
                EXPLOIT_SHARE * evidence.get(tid, 0) / total + (1 - EXPLOIT_SHARE) * even
                if steering
                else even
            )
            chances.append({"id": tid, "name": name, "pct": round(share * 100)})
        chances.sort(key=lambda c: -c["pct"])
        top = chances[0]["id"]
        return {"chances": chances, "template": top, "hooks": self.hooks_for(top)}

    # ---- what the reel line asks --------------------------------------------------------
    def pick_template(self, active: list[str], seed: str) -> str | None:
        """For about 70% of picks, a template chosen in proportion to its evidence.
        None means: explore (the line falls back to its round-robin)."""

        board = self.board()
        if not board["steering"]:
            return None
        scored = [(t["id"], t["score"]) for t in board["templates"] if t["id"] in active]
        if not scored:
            return None
        rng = random.Random(seed)
        if rng.random() >= EXPLOIT_SHARE:
            return None
        total = sum(s for _, s in scored)
        point = rng.random() * total
        for tid, score in scored:
            point -= score
            if point <= 0:
                return tid
        return scored[-1][0]

    def hooks_for(
        self,
        template_id: str,
        template_hook_style: str = "",
        limit: int = 5,
        *,
        niche: str = "",
        kin: set[str] | None = None,
        npc: str | None = None,
    ) -> list[str]:
        """Real hooks that are working, closest first: this template's matches, then the
        strongest overall. With a niche, only reels from that niche (or matched to one of
        its templates, `kin`) count, so a cooking page never studies couples hooks. With an
        ``npc``, nothing another NPC watched counts either."""

        out: list[str] = []
        for r in self._ranked(template_id, niche, kin, npc):
            hook = r["reading"]["hook_text"].strip()
            if hook and hook not in out:
                out.append(hook)
            if len(out) >= limit:
                break
        return out

    def _ranked(
        self,
        template_id: str,
        niche: str,
        kin: set[str] | None,
        npc: str | None = None,
        *,
        wordless: bool = False,
    ) -> list[dict[str, Any]]:
        """Read sightings with a hook (or, if ``wordless``, just a telling first frame), this
        template's first, strongest first, in scope."""

        rows = [
            r
            for r in self.list(limit=2000)
            if r["status"] == "read"
            and (npc is None or scrollers.may_use(r["reading"], npc))
            and (r["reading"].get("hook_text") or (wordless and r["reading"].get("first_frame")))
        ]
        rows.sort(key=lambda r: -r["weight"])
        # An animation has no template: a reading that matched none isn't "its own" match.
        mine = [
            r for r in rows if template_id and r["reading"].get("closest_template") == template_id
        ]
        rest = [r for r in rows if r not in mine]
        if niche:
            rest = [
                r
                for r in rest
                if niche in (r["reading"].get("niche") or "").lower()
                or r["reading"].get("closest_template") in (kin or set())
            ]
        return [*mine, *rest]

    def borrowed(
        self, seed: str, *, niche: str = "", npc: str = "", limit: int = 2
    ) -> list[dict[str, str]]:
        """Openings from completely different subjects, a different few for every reel. Only
        the picture and the move are passed on, so there are no words to copy. What one NPC
        watched never reaches another's reels."""

        try:
            rows = [
                r
                for r in self.list(limit=400)
                if r["status"] == "read"
                and r["reading"].get("lesson")
                and r["reading"].get("first_frame")
                and scrollers.may_use(r["reading"], npc)
                and not (niche and niche in (r["reading"].get("niche") or "").lower())
            ][:60]
            return [
                {
                    "hook": "",
                    "first_frame": r["reading"]["first_frame"],
                    "why": r["reading"]["lesson"],
                    "from": "a video on another subject: borrow the move, never the subject",
                }
                for r in random.Random(seed).sample(rows, min(limit, len(rows)))
            ]
        except Exception:  # noqa: BLE001 - the eyes only advise
            return []

    def openings_for(
        self,
        template_id: str,
        limit: int = 5,
        *,
        niche: str = "",
        kin: set[str] | None = None,
        npc: str | None = None,
    ) -> list[dict[str, str]]:
        """How the strongest reels open: hook, what frame one shows and why it works. The
        eyes already read the first frame of every screenshot; until now only the hook's
        words reached the writer. Never raises: the eyes only advise."""

        try:
            # Same scope and ranking as hooks_for, and the frame of the very sighting whose
            # hook was picked (two niches can share a hook's words).
            out: list[dict[str, str]] = []
            seen: set[str] = set()
            for r in self._ranked(template_id, niche, kin, npc, wordless=True):
                reading = r["reading"]
                hook = (reading.get("hook_text") or "").strip()
                frame = (reading.get("first_frame") or "").strip()
                # An opening with no words on screen is a lesson too: the picture did it all.
                key = hook or frame
                if not key or key in seen:
                    continue
                seen.add(key)
                if frame:
                    out.append(
                        {
                            "hook": hook,
                            "first_frame": frame,
                            "why": (reading.get("why_it_works") or "").strip(),
                        }
                    )
                if len(seen) >= limit:
                    break
            return out
        except Exception:  # noqa: BLE001
            return []
