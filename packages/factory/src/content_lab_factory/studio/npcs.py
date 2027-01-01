"""NPCs: the characters that own pages and are how you talk to the factory.

Each NPC owns one or more pages. You chat with it about its videos, answer the few
questions that would help it most, tell it what to make (a topic, recurring themes, how
many), and press Learn so it studies whatever is new (your approvals and kills, results you
typed in, what the Eyes saw) and keeps short lessons in its "brain".

Everything here works without any paid call: replies, questions and lessons have built-in
versions that read the factory's own data. With a Claude key, chat replies and lessons are
written by the cheapest Claude model (a fraction of a penny each), outside the per-reel limit.
NPCs don't talk to each other yet (planned).
"""

from __future__ import annotations

import inspect
import re
import zlib
from collections import Counter
from typing import Any

from content_lab_factory.db import Database, dumps, now_iso
from content_lab_factory.pilot.pages import KITCHEN_DNA, MIX, PageError, PageStore
from content_lab_factory.reels import copied, faith, looks
from content_lab_factory.reels.asked import TOPIC_CHARS
from content_lab_factory.reels.history import CLIPS as OVER_CLIPS
from content_lab_factory.reels.history import film_extra, typical_cost
from content_lab_factory.reels.quality import CLIPS, FILMED
from content_lab_factory.reels.telling import ACTED, films, settled
from content_lab_factory.reels.templates import TemplateStore
from content_lab_factory.spend import FILM_CAP_GBP, SCENES_CAP_GBP
from content_lab_factory.studio.formats import KINDS, template_kind

SCHEMA = """
CREATE TABLE IF NOT EXISTS npcs (
  id TEXT PRIMARY KEY,                  -- NPC_001
  name TEXT NOT NULL,
  title TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'active',
  look TEXT NOT NULL DEFAULT '{}',      -- colour, shape, eyes, accessory
  persona TEXT NOT NULL DEFAULT '{}',   -- vibe, voice, goal
  page_ids TEXT NOT NULL DEFAULT '[]',
  brain TEXT NOT NULL DEFAULT '{}',     -- answers, themes, never, lessons, last_learned_at
  demo INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS npc_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  npc_id TEXT NOT NULL,
  role TEXT NOT NULL,                   -- npc | you
  text TEXT NOT NULL,
  meta TEXT NOT NULL DEFAULT '{}',      -- cards: proposal, reels, lessons, questions
  at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS npc_messages_npc ON npc_messages(npc_id, id);
"""

_JSON = ("look", "persona", "page_ids", "brain", "meta")

SHAPES = ("bean", "orb", "block", "ghost")
EYES = ("happy", "calm", "wide", "sleepy")
ACCESSORIES = ("none", "chef_hat", "glasses", "headphones", "cap", "mask", "halo", "beanie")

NICHE_ANGLES: dict[str, tuple[str, ...]] = {
    "comics": (
        "{t}, ranked worst to best",
        "a myth fans still believe about {t}",
        "the part of {t} nobody talks about",
        "what the comics did first vs the films",
        "{t} that changed everything",
        "a quiz only real fans pass: {t}",
        "the most underrated take on {t}",
        "explaining {t} to someone who never read a comic",
        "hot takes about {t}",
        "{t}: then vs now",
        "the detail in {t} everyone missed",
        "if {t} happened in real life",
    ),
    "cooking": (
        "the cheap version of {t}",
        "{t} in under 10 minutes",
        "the mistake everyone makes with {t}",
        "{t} but make it fancy",
        "the lazy way to do {t}",
        "{t} with what's already in your fridge",
        "rating viral {t} hacks",
        "{t} for one person",
        "{t}: restaurant price vs home price",
        "the crispy trick for {t}",
        "{t} the way mum makes it",
        "{t} for a date night at home",
    ),
    "visionary": (
        "what {t} looks like a year later",
        "the habit behind {t}",
        "{t} when nobody believes in you",
        "the unglamorous side of {t}",
        "a tiny story about {t}",
        "{t}: then vs now",
        "the advice about {t} you'll hate but need",
    ),
}

ANGLES = (
    "the cheap version of {t}",
    "{t} in under 5 minutes",
    "the mistake everyone makes with {t}",
    "{t}, ranked",
    "a myth about {t}",
    "{t} for complete beginners",
    "the part of {t} nobody talks about",
    "{t}: then vs now",
    "if you only had one try at {t}",
    "the weird trick that fixes {t}",
    "{t} but make it fancy",
    "what nobody tells you about {t}",
    "{t} as a story with a twist",
    "rating viral takes on {t}",
    "the lazy way to do {t}",
    "{t} explained like a text from a mate",
)

INTERVIEW: list[dict[str, Any]] = [
    {"id": "about", "q": "What's the page about, in your own words?", "chips": []},
    {"id": "audience", "q": "Who's watching? Age, country, what they're doing when they scroll.", "chips": ["UK 18-34", "US teens", "Busy parents", "Founders and creatives"]},
    {"id": "kind", "q": "Which kind of videos should I make?", "chips": ["Text formats", "Animation", "Real-life video", "A mix, you decide"]},
    {"id": "themes", "q": "Is there anything that should be in every single video? A phrase, a colour, an ingredient, a recurring character…", "chips": ["No, keep it fresh"]},
    {"id": "vibe", "q": "Describe the vibe in three words.", "chips": ["cosy, funny, real", "dark, epic, nerdy", "calm, aspirational, clean"]},
    {"id": "never", "q": "What must I never do?", "chips": ["No faces", "No swearing", "No made-up facts"]},
    {"id": "sound", "q": "How should it sound?", "chips": ["Music from my tracks", "Real sounds only", "You decide per scene"]},
    {"id": "goal", "q": "What's the page for right now?", "chips": ["Followers", "Saves and shares", "Selling something", "Just testing"]},
    {"id": "volume", "q": "How many videos a day do you want from me?", "chips": ["1", "3", "10", "30"]},
    {"id": "inspiration", "q": "Name an account or a reel you'd love this to feel like.", "chips": []},
    {"id": "stopper", "q": "What makes someone stop scrolling for this topic, do you think?", "chips": []},
]
DEEPER = [
    "Tell me one video idea that's been stuck in your head.",
    "What's a hook you've seen recently that you loved?",
    "What's the most common thing people get wrong about this topic?",
    "If this page blew up, what would people say it's 'the page for'?",
    "Which emotion should people leave with: laughing, hungry, inspired, smug, nostalgic?",
    "Is there a running joke or series you'd like the page to have?",
    "What would make you embarrassed to have posted something here?",
    "Anything about timing? Days, seasons or moments when this topic matters more?",
]


class NpcError(ValueError):
    pass


def _decode(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    import json

    out = dict(row)
    for key in _JSON:
        if isinstance(out.get(key), str):
            try:
                out[key] = json.loads(out[key])
            except ValueError:
                out[key] = {} if key != "page_ids" else []
    if "demo" in out:
        out["demo"] = bool(out["demo"])
    return out


class NpcStore:
    def __init__(self, *, db: Database, pages: PageStore, templates: TemplateStore, line: Any, spend: Any) -> None:
        self.db = db
        self.pages = pages
        self.templates = templates
        self.line = line
        self.spend = spend
        with db.tx() as conn:
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    conn.execute(statement)

    # ---- basic store ---------------------------------------------------------------------
    def list(self) -> list[dict[str, Any]]:
        rows = self.db.all("SELECT * FROM npcs WHERE status != 'retired' ORDER BY id")
        return [_decode(r) for r in rows]  # type: ignore[misc]

    def get(self, npc_id: str) -> dict[str, Any] | None:
        return _decode(self.db.one("SELECT * FROM npcs WHERE id = ?", (npc_id,)))

    def require(self, npc_id: str) -> dict[str, Any]:
        row = self.get(npc_id)
        if row is None:
            raise KeyError(npc_id)
        return row

    def owner_of(self, page_id: str) -> dict[str, Any] | None:
        for npc in self.list():
            if page_id in npc["page_ids"]:
                return npc
        return None

    def create(
        self,
        *,
        name: str,
        title: str = "",
        look: dict[str, Any] | None = None,
        persona: dict[str, Any] | None = None,
        page_ids: list[str] | None = None,
        brain: dict[str, Any] | None = None,
        demo: bool = False,
    ) -> dict[str, Any]:
        name = name.strip()[:40]
        if not name:
            raise NpcError("give the NPC a name")
        npc_id = self.db.next_id("NPC", 3)
        stamp = now_iso()
        self.db.execute(
            "INSERT INTO npcs(id, name, title, look, persona, page_ids, brain, demo, created_at,"
            " updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                npc_id,
                name,
                title.strip()[:120],
                dumps(clean_look(look or {})),
                dumps(persona or {}),
                dumps(page_ids or []),
                dumps(brain or {}),
                1 if demo else 0,
                stamp,
                stamp,
            ),
        )
        self.db.log_event(npc_id, "npc_created", {"name": name, "pages": page_ids or []})
        return self.require(npc_id)

    def update(self, npc_id: str, **fields: Any) -> dict[str, Any]:
        self.require(npc_id)
        sets, values = [], []
        for key, value in fields.items():
            if value is None:
                continue
            if key == "look":
                value = clean_look(value)
            if key in _JSON:
                value = dumps(value)
            if key not in ("name", "title", "status", "look", "persona", "page_ids", "brain"):
                continue
            sets.append(f"{key} = ?")
            values.append(value)
        if sets:
            sets.append("updated_at = ?")
            values += [now_iso(), npc_id]
            self.db.execute(f"UPDATE npcs SET {', '.join(sets)} WHERE id = ?", values)
        return self.require(npc_id)

    def brain(self, npc_id: str) -> dict[str, Any]:
        brain = dict(self.require(npc_id)["brain"] or {})
        brain.setdefault("answers", {})
        brain.setdefault("themes", [])
        brain.setdefault("never", [])
        brain.setdefault("lessons", [])
        brain.setdefault("template_scores", {})
        # Older saved reports can still promise 14 identical openings. Recompute
        # the forward-looking part without altering what the page learned.
        if brain.get("last_report") and brain.get("hook_shares"):
            from content_lab_factory.studio.hookdrop import next_shapes

            report = brain["last_report"]
            report["hook_plan"] = next_shapes(brain["hook_shares"], report.get("next_count", 20))
        return brain

    def save_brain(self, npc_id: str, brain: dict[str, Any]) -> None:
        brain["lessons"] = brain.get("lessons", [])[-40:]
        self._sync_never(npc_id, brain)
        self.update(npc_id, brain=brain)

    def _sync_never(self, npc_id: str, brain: dict[str, Any]) -> None:
        """The NPC's "never" list is written into each of its pages' off-limits, which the
        planner and the reel checker read, so a never-rule really reaches the videos."""

        never = [t for t in brain.get("never", []) if t.strip()]
        before = list(brain.get("_synced_never", []))
        if never == before:
            return
        gone = {t.lower() for t in before} - {t.lower() for t in never}
        npc = self.require(npc_id)
        for page_id in npc["page_ids"]:
            page = self.pages.get(page_id)
            if not page or not isinstance(page.get("dna"), dict):
                continue
            dna = dict(page["dna"])
            current = [w for w in dna.get("off_limits") or [] if w.lower() not in gone]
            seen = {w.lower() for w in current}
            dna["off_limits"] = (current + [t for t in never if t.lower() not in seen])[:40]
            self.pages._write_dna(page_id, dna, page.get("dna_status") or "approved")
        brain["_synced_never"] = never

    # ---- messages ------------------------------------------------------------------------
    def messages(self, npc_id: str, limit: int = 80) -> list[dict[str, Any]]:
        rows = self.db.all(
            "SELECT * FROM npc_messages WHERE npc_id = ? ORDER BY id DESC LIMIT ?", (npc_id, limit)
        )
        return [_decode(r) for r in reversed(rows)]  # type: ignore[misc]

    def say(self, npc_id: str, role: str, text: str, meta: dict[str, Any] | None = None) -> dict[str, Any]:
        cur = self.db.execute(
            "INSERT INTO npc_messages(npc_id, role, text, meta, at) VALUES (?, ?, ?, ?, ?)",
            (npc_id, role, text.strip()[:4000], dumps(meta or {}), now_iso()),
        )
        return _decode(self.db.one("SELECT * FROM npc_messages WHERE id = ?", (cur.lastrowid,)))  # type: ignore[return-value]

    # ---- what an NPC knows about its pages -------------------------------------------------
    def page_stats(self, page_id: str) -> dict[str, Any]:
        counts = Counter(
            r["status"]
            for r in self.db.all("SELECT status FROM reels WHERE page_id = ?", (page_id,))
        )
        results = self.db.all(
            "SELECT r.reel_id, r.views, r.shares, r.saves, r.follows FROM results r"
            " JOIN reels x ON x.id = r.reel_id WHERE x.page_id = ? ORDER BY r.id DESC",
            (page_id,),
        )
        views = [r["views"] for r in results if r.get("views") is not None]
        return {
            "made": sum(counts.values()),
            "waiting": counts.get("ready", 0),
            "approved": counts.get("approved", 0),
            "killed": counts.get("killed", 0),
            "posted": counts.get("posted", 0),
            "failed": counts.get("failed", 0),
            "in_progress": sum(counts.get(s, 0) for s in ("queued", "planning", "rendering")),
            "results": len(results),
            "avg_views": round(sum(views) / len(views)) if views else None,
        }

    def page_card(self, page_id: str) -> dict[str, Any] | None:
        page = self.pages.get(page_id)
        if page is None:
            return None
        dna = page.get("dna") or {}
        return {
            "id": page["id"],
            "handle": page["handle"],
            "status": page["status"],
            "dna_status": page["dna_status"],
            "niche": self.pages.niche_of(page_id),
            "about": dna.get("niche", ""),
            "demo": bool(self.db.get_setting(f"demo_page:{page_id}")),
            "test": bool(page.get("test_page")),
            "kind": self.db.get_setting(f"page_kind:{page_id}") or "",
            "kinds": self.kinds_for(page_id),
            "stats": self.page_stats(page_id),
        }

    def recent_reels(self, page_ids: list[str], limit: int = 12) -> list[dict[str, Any]]:
        if not page_ids:
            return []
        marks = ",".join("?" for _ in page_ids)
        rows = self.db.all(
            f"SELECT id, page_id, template_id, status, plan, recipe, qa, cost_gbp, error,"
            f" package_dir, created_at FROM reels WHERE page_id IN ({marks})"
            f" ORDER BY created_at DESC, id DESC LIMIT ?",
            (*page_ids, limit),
        )
        out = []
        for r in rows:
            plan = r.get("plan") or {}
            recipe = r.get("recipe") or {}
            out.append(
                {
                    "id": r["id"],
                    "page_id": r["page_id"],
                    "template_id": r["template_id"],
                    "status": r["status"],
                    "hook": plan.get("hook"),
                    "cost_gbp": r["cost_gbp"],
                    "error": r["error"],
                    "has_video": bool(r.get("package_dir")),
                    "visual_sources": recipe.get("visual_sources"),
                    "sound_why": ((recipe.get("sound") or {}).get("why") or [])[:2]
                    if isinstance((recipe.get("sound") or {}).get("why"), list)
                    else (recipe.get("sound") or {}).get("why"),
                    "brief": self.db.get_setting(f"reel_brief:{r['id']}"),
                    "created_at": r["created_at"],
                }
            )
        return out

    # ---- questions that would help most (free, computed) ---------------------------------
    def questions(self, npc_id: str, limit: int = 3) -> list[dict[str, Any]]:
        npc = self.require(npc_id)
        brain = self.brain(npc_id)
        answered = brain["answers"]
        skipped = set(brain.get("skipped", []))
        out: list[dict[str, Any]] = []
        pages = [p for p in (self.page_card(pid) for pid in npc["page_ids"]) if p]
        for page in pages:
            s = page["stats"]
            if s["waiting"]:
                out.append(
                    {
                        "id": f"review:{page['id']}",
                        "q": f"{s['waiting']} of my {page['handle']} videos are waiting for you. Watch and approve or kill them?",
                        "why": "Every approve or kill teaches me your taste. It's the fastest way I improve, and it's free.",
                        "roi": 92,
                        "link": f"/reels?page={page['id']}",
                        "chips": [],
                    }
                )
            if s["posted"] and s["results"] < s["posted"]:
                out.append(
                    {
                        "id": f"results:{page['id']}",
                        "q": f"Have any {page['handle']} posts passed 48 hours? Type in their numbers for me.",
                        "why": "Real views and shares beat every guess. This is what the Learn button feeds on most.",
                        "roi": 95,
                        "link": f"/pages/{page['id']}?tab=results",
                        "chips": [],
                    }
                )
        killed = self.db.all(
            "SELECT id, plan FROM reels WHERE status = 'killed' AND page_id IN ({})"
            " ORDER BY updated_at DESC LIMIT 5".format(",".join("?" for _ in npc["page_ids"] or [""])),
            tuple(npc["page_ids"] or [""]),
        )
        for row in killed:
            key = f"kill:{row['id']}"
            if key in answered or key in skipped:
                continue
            hook = (row.get("plan") or {}).get("hook") or row["id"]
            out.append(
                {
                    "id": key,
                    "q": f"You killed “{hook}”. What was wrong with it?",
                    "why": "One word from you stops me making the same mistake 50 times.",
                    "roi": 88,
                    "chips": ["The hook", "The visuals", "The sound", "The topic", "Too slow"],
                }
            )
            break
        niche = pages[0]["niche"] if pages else None
        seen = int(self.db.scalar("SELECT COUNT(*) FROM sightings WHERE status = 'read'") or 0)
        if seen < 3 and "eyes" not in answered and "eyes" not in skipped:
            out.append(
                {
                    "id": "eyes",
                    "q": f"Can you screenshot 3 reels{f' in {niche}' if niche else ''} you'd love me to beat, and drop them in Eyes?",
                    "why": "The Eyes turn real winning reels into hook shapes and format picks for me.",
                    "roi": 84,
                    "link": "/eyes",
                    "chips": [],
                }
            )
        for qid, text, why, roi, chips in (
            ("goal", "What's my page for right now?", "Followers, saves or sales each need different hooks and endings.", 78, ["Followers", "Saves and shares", "Selling something", "Just testing"]),
            ("themes", "Anything you want in every video? A phrase, colour, ingredient, a recurring character…", "Recurring elements make a page recognisable. I'll weave them into every batch.", 72, ["No, keep it fresh"]),
            ("audience", "Who exactly watches my page?", "Tells me which references, prices and slang land.", 66, ["UK 18-34", "US teens", "Busy parents", "Founders and creatives"]),
            ("never", "Anything I must never do?", "Saves you killing reels for the same reason twice.", 55, ["No faces", "No swearing", "No made-up facts"]),
        ):
            if qid not in answered and qid not in skipped and not (qid == "themes" and brain["themes"]):
                out.append({"id": qid, "q": text, "why": why, "roi": roi, "chips": chips})
        tracks = int(
            self.db.scalar(
                "SELECT COUNT(*) FROM assets WHERE kind = 'music' AND status = 'approved'"
            )
            or 0
        )
        if tracks == 0 and "tracks" not in answered and "tracks" not in skipped:
            out.append(
                {
                    "id": "tracks",
                    "q": "Got any music tracks I'm allowed to use? Without them I use real sounds only (sizzles, pings, typing).",
                    "why": "Music only ever comes from tracks you add. Some formats land better with a beat.",
                    "roi": 60,
                    "link": "/ears",
                    "chips": ["Not yet", "Real sounds are fine"],
                }
            )
        out.sort(key=lambda q: -q["roi"])
        return out[:limit]

    def answer(self, npc_id: str, question_id: str, answer: str) -> dict[str, Any]:
        brain = self.brain(npc_id)
        answer = answer.strip()[:600]
        if not answer:
            brain.setdefault("skipped", []).append(question_id)
            self.save_brain(npc_id, brain)
            return brain
        brain["answers"][question_id] = answer
        if question_id == "themes" and not answer.lower().startswith("no"):
            brain["themes"] = _merge(brain["themes"], _split(answer))
        if question_id == "never":
            brain["never"] = _merge(brain["never"], _split(answer))
        if question_id.startswith("kill:"):
            brain["lessons"].append(
                {"text": f"Mahi killed a reel because of: {answer.lower()}. Watch for that.", "from": "your answer", "at": now_iso()}
            )
        self.save_brain(npc_id, brain)
        self.db.log_event(npc_id, "npc_answer", {"question": question_id, "answer": answer})
        return brain

    # ---- making videos ---------------------------------------------------------------------
    def templates_for(
        self, page_id: str | None, kind: str | list[str] | None
    ) -> list[dict[str, Any]]:
        """Prefer text templates written for this page, falling back to general ones."""
        if kind and "text" not in kind:
            return []
        niche = self.pages.niche_of(page_id) if page_id else None
        copies = {s.get("template_id") for s in copied.every(self.db)}
        rows = [t for t in self.templates.text_templates(status="active") if t["id"] not in copies]
        for row in rows:
            row["kind"] = "text"
        own = [t for t in rows if niche and t["spec"].get("niche") == niche]
        return own or [t for t in rows if not t["spec"].get("niche")]

    def batch_templates(self, page_id: str, topic: str) -> list[dict[str, Any]]:
        """What "let the system choose" picks from: the drawn text looks, the one that has
        rested longest first, so small batches still move through all of them. They never buy a
        picture. Without a topic or a writer key only the older templates can be filled."""

        # A style copied from an uploaded reel is used when somebody picks it, never by itself.
        copies = {s.get("template_id") for s in copied.every(self.db)}
        drawn = [
            t for t in self.templates.text_templates(status="active")
            if t["id"] not in copies and t["spec"].get("cards") and t["spec"]["cards"].get("style", "cards") == "cards"
            and t["page_id"] in (None, page_id)
        ]
        writer = getattr(self.line, "writer", None)
        if not (drawn and topic and writer is not None and writer.enabled):
            return [t for t in self.templates_for(page_id, "text") if not t["spec"].get("cards")]
        last = {
            r["template_id"]: r["n"]
            for r in self.db.all("SELECT template_id, MAX(rowid) AS n FROM reels GROUP BY template_id")
        }
        # Never used comes first, in an order that differs from page to page.
        return sorted(
            drawn, key=lambda t: (last.get(t["id"], 0), zlib.crc32(f"{page_id}{t['id']}".encode()))
        )

    def suited_templates(self, page_id: str, topic: str, count: int) -> list[dict[str, Any]]:
        """The looks this topic is easy to follow in, longest-rested first. A batch bigger than
        the best few goes on to other looks that say things plainly, so it doesn't all match."""

        rows = self.batch_templates(page_id, topic)
        chosen: list[dict[str, Any]] = []
        for group in looks.suiting(topic):
            if len(chosen) >= count:
                break
            chosen += [
                t for t in rows
                if (t["spec"].get("cards") or {}).get("screen", "paper") in group and t not in chosen
            ]
        return chosen or rows

    def kinds_for(self, page_id: str) -> dict[str, int]:
        # Every kind is listed, so the screen can show what isn't built yet.
        return {
            k: 0 if KINDS[k]["status"] == "not built" else len(self.templates_for(page_id, k))
            for k in KINDS
        }

    def has_clips(self) -> bool:
        """Whether there is a free stock library to look for real clips in."""

        clips = getattr(self.line, "_clips", None)
        return bool(clips and clips().stock_sources())

    def make(
        self,
        *,
        page_id: str,
        count: int,
        topic: str,
        themes: list[str] | None = None,
        kind: str | list[str] | None = None,
        template_ids: list[str] | None = None,
        angles: list[str] | None = None,
        style: str = "",
        quality: str = "",
        telling: str = "",
        reel_style: str = "",
        npc_id: str | None = None,
        dry_run: bool = False,
        planned: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        page = self.pages.get(page_id)
        if page is None:
            raise KeyError(page_id)
        if page["status"] == "paused":
            raise NpcError(f"{page['handle']} is paused")
        if page["dna_status"] != "approved":
            raise NpcError("approve the page's Page DNA first")
        if self.spend.paused:
            raise NpcError("everything is paused: resume on the control panel first")
        copy = copied.get(self.db, reel_style) if reel_style else None
        if reel_style and (copy is None or copy.get("status") != copied.READY):
            raise NpcError("That style isn't there any more, or isn't finished yet. Pick another one.")
        if copy and copy.get("template_id"):  # made by the text line, whatever else was ticked
            kind, template_ids = "text", [copy["template_id"]]
        elif copy and not quality:
            quality = str(copy.get("quality") or "")
        count = max(1, min(int(count), 100))
        topic = " ".join(topic.split())[:TOPIC_CHARS]
        themes = [t.strip()[:120] for t in (themes or []) if t.strip()][:12]
        if npc_id:
            brain = self.brain(npc_id)
            themes = _merge(themes, brain["themes"])
        default = ["text"] if template_ids else ["text", "animation"]
        wanted = {kind} if isinstance(kind, str) else set(kind or default)
        if "real" in wanted:
            raise NpcError("Real-life video is not built yet.")
        if template_ids and "text" not in wanted:
            raise NpcError("Only text reels use templates.")
        animations = count if "text" not in wanted else count // 2 if "animation" in wanted else 0
        plan: list[tuple[str | None, int]] = []
        if count > animations:
            chosen = (
                [self.templates.require(t) for t in template_ids]
                if template_ids else self.suited_templates(page_id, topic, count - animations)
            )
            if not chosen or any(t["status"] != "active" or template_kind(self.db, t) != "text"
                                 for t in chosen):
                raise NpcError("Choose an active text template.")
            if not topic and any(t["spec"].get("cards") for t in chosen):
                raise NpcError("Give the batch a topic.")
            scores = self.brain(npc_id)["template_scores"] if npc_id else {}
            plan.extend(split_count(count - animations, [t["id"] for t in chosen], scores))
        if animations:
            plan.append((None, animations))
        drawn = {"quality": quality, **(planned or {}), "kind": "animation"}
        if animations and faith.applies(page) and (telling == ACTED or quality in CLIPS or drawn.get("telling") == ACTED):
            raise NpcError(
                "This page's animation reels are told by a narrator over drawings or real clips. Characters talking and the 3D"
                " levels are off here, so that nobody is ever shown as a prophet or a companion."
            )
        over_clips = not copy and films(settled(drawn, telling))
        if animations and over_clips and not self.has_clips():
            raise NpcError("Real clips needs the free Pixabay key first. Add it in Settings.")
        if over_clips:
            quality = ""  # nothing is drawn
        drawn_cap = self.spend.reel_cap_gbp if copy else self.spend.cap_for(settled(drawn, telling))
        used = [{"id": t, "count": n} for t, n in plan if t]
        all_angles = [a.strip()[:160] for a in (angles or []) if a.strip()]
        # Without an angle of the user's own the writer finds one. A stock phrase sent here
        # ("the quiet part of {topic} nobody films") became every single reel's story. A
        # planned post already is one exact idea.
        shares = self.brain(npc_id).get("hook_shares") if npc_id else None
        if shares and topic and not all_angles and planned is None:
            # learned hook shapes: each video opens with one (see hookdrop.next_shapes)
            from content_lab_factory.studio.hookdrop import next_shapes, shaped_openings

            all_angles = shaped_openings(next_shapes(shares, count), seed=now_iso())
        if dry_run:
            # What the batch will look like, video by video, without making anything.
            rows: list[dict[str, Any]] = []
            offset = 0
            for template_id, n in plan:
                row = self.templates.require(template_id) if template_id else None
                for i in range(n):
                    rows.append(
                        {
                            "template_id": template_id,
                            "template": row["name"] if row else "Animation from brief",
                            "kind": "text" if row else "animation",
                            "angle": all_angles[(offset + i) % len(all_angles)] if all_angles else "",
                        }
                    )
                offset += n
            # interleave formats so the preview shows the spread, like a feed would
            by_t: dict[str | None, list[dict[str, Any]]] = {}
            for r in rows:
                by_t.setdefault(r["template_id"], []).append(r)
            mixed: list[dict[str, Any]] = []
            while any(by_t.values()):
                for lst in by_t.values():
                    if lst:
                        mixed.append(lst.pop(0))
            return {
                "videos": mixed,
                "count": len(mixed),
                "templates": used,
                "themes": themes,
                "estimate_gbp": estimate(self.db, self.templates, plan, self.spend.reel_cap_gbp, quality, drawn_cap, over_clips),
            }
        if quality == FILMED and animations:
            price = estimate(self.db, self.templates, plan, self.spend.reel_cap_gbp, quality, drawn_cap, over_clips)
            left = self.spend.status().remaining_gbp - self.spend.reserved_gbp()
            if price["typical_gbp"] > left:
                raise NpcError(
                    f"AI-filmed 3D would cost about £{price['typical_gbp']:.2f} for this batch, and"
                    f" £{max(left, 0):.2f} of this month's money is left. Make fewer, or pick"
                    " another quality."
                )
        queued: list[str] = []
        supports_brief = "brief" in inspect.signature(self.line.queue).parameters
        offset = 0
        for template_id, n in plan:
            while n > 0:
                chunk = min(n, 50 if supports_brief else 12)
                mine = [all_angles[(offset + i) % len(all_angles)] for i in range(chunk)] if all_angles else []
                brief = {
                    "topic": topic,
                    "themes": themes,
                    "kind": "text" if template_id else "animation",
                    "angles": mine,
                    **(planned or {}),
                }
                if style and not template_id:
                    brief["style"] = style
                if quality and not template_id:
                    brief["quality"] = quality
                own = copied.of_template(self.db, template_id) if template_id else copy
                brief = settled(copied.for_brief(own) | brief) if own else settled(brief, telling)
                if supports_brief:
                    reel_ids = self.line.queue(template_id=template_id, page_id=page_id, count=chunk, brief=brief)
                else:
                    reel_ids = self.line.queue(template_id=template_id, page_id=page_id, count=chunk)
                    for i, rid in enumerate(reel_ids):
                        self.db.set_setting(
                            f"reel_brief:{rid}", brief | {"angle": mine[i] if mine else ""}
                        )
                queued += reel_ids
                offset += chunk
                n -= chunk
        self.db.log_event(
            npc_id or page_id,
            "batch_queued",
            {"page_id": page_id, "count": len(queued), "topic": topic, "themes": themes, "templates": plan},
        )
        return {
            "reel_ids": queued,
            "templates": used,
            "themes": themes,
            "angles": all_angles[: min(len(all_angles), 20)],
            "estimate_gbp": estimate(self.db, self.templates, plan, self.spend.reel_cap_gbp, quality, drawn_cap, over_clips),
            "brief_supported": supports_brief,
        }

    # ---- demo NPCs ------------------------------------------------------------------------
    def ensure_demo(self) -> None:
        if self.db.get_setting("npc_demo_setup"):
            return
        kitchen = self.db.get_setting("kitchen_page_setup")
        if kitchen and self.pages.get(kitchen):
            self.db.set_setting(f"page_kind:{kitchen}", "real")
            self.create(
                name="Basil",
                title="Runs @faceless.kitchen",
                look={"color": "#f4a259", "shape": "bean", "eyes": "happy", "accessory": "chef_hat"},
                persona={
                    "vibe": "cheeky home cook who thinks everything is better crispy",
                    "voice": "lowercase, like a mate texting a recipe",
                    "goal": "make cheap dinners look unmissable",
                },
                page_ids=[kitchen],
                brain={"answers": {"audience": KITCHEN_DNA["audience"]}, "themes": [], "never": list(KITCHEN_DNA["off_limits"])},
                demo=True,
            )
        nova_page = self._demo_page(
            "@visionary.frames",
            "visionary",
            "animation",
            {
                "niche": "Animated stories about builders, founders and visionaries: calm, aspirational, no hustle-bro talk",
                "niche_tags": ["entrepreneur", "visionary", "founder", "animation", "motivation"],
                "audience": "18-30s building something on the side, worldwide, English speaking",
                "language": "English",
                "voice": "short, calm, quotable lines; lowercase; never preachy, never 'grindset'",
                "personas": [],
                "visual_style": "2D illustrated animation, simple round-headed cartoon founder, thick outlines, one warm light in a dim room",
                "sound_style": "calm cinematic or real room sounds (rain, pages, keyboard); music only from tracks in the bank",
                "posting_rhythm": "2 a day while testing (demo page, never posted)",
                "caption_style": "one reflective line and a question",
                "hashtags": ["#founders", "#buildinpublic", "#visionary", "#animation"],
                "off_limits": ["get rich quick", "real people", "guru claims", "hustle harder"],
                "past_winners": "",
                "suggested_reel_type": "animated mini-stories with one quotable line",
                "open_questions": [],
            },
        )
        if nova_page:
            self.create(
                name="Nova",
                title="Runs @visionary.frames (animation)",
                look={"color": "#8b7cf6", "shape": "orb", "eyes": "calm", "accessory": "halo"},
                persona={
                    "vibe": "calm visionary who speaks in quotable lines",
                    "voice": "short, warm, aspirational, allergic to hustle talk",
                    "goal": "make people save and share one line a day",
                },
                page_ids=[nova_page],
                demo=True,
            )
        comics = []
        for handle, universe in (("@marvelfan.lore", "Marvel"), ("@dcfan.lore", "DC")):
            page_id = self._demo_page(
                handle,
                "comics",
                "text",
                {
                    "niche": f"Unofficial {universe} fan page: lore, rankings, quizzes and hot takes as cheap text reels",
                    "niche_tags": ["comics", universe.lower(), "superheroes", "lore", "fan page"],
                    "audience": f"{universe} fans 16-30 who argue in comments",
                    "language": "English",
                    "voice": "lowercase, nerdy, confident, funny; picks a side",
                    "personas": [],
                    "visual_style": "moody comic-style backdrops with no characters, no logos; big readable text",
                    "sound_style": "tense or epic tracks from the bank, else whooshes and hits",
                    "posting_rhythm": "5 a day while testing (demo page, never posted)",
                    "caption_style": "one line that starts an argument, then a question",
                    "hashtags": [f"#{universe.lower()}", "#comics", "#superheroes", "#lore"],
                    "off_limits": ["official logos", "pretending to be official", "real actors", "leaks", "made-up facts"],
                    "past_winners": "",
                    "suggested_reel_type": "rankings and 'only real fans get 3/3' quizzes",
                    "open_questions": ["Facts must be checked before posting (information page rule)."],
                },
            )
            if page_id:
                comics.append(page_id)
        if comics:
            self.create(
                name="Pip",
                title="Runs two cheap text pages: Marvel and DC fan lore",
                look={"color": "#ff5d5d", "shape": "block", "eyes": "wide", "accessory": "mask"},
                persona={
                    "vibe": "hyper comic nerd who ranks everything",
                    "voice": "fast, opinionated, funny, always picks a side",
                    "goal": "max volume for pennies: text reels that start arguments",
                },
                page_ids=comics,
                brain={"never": ["made-up facts", "official logos"], "answers": {}, "themes": [], "lessons": []},
                demo=True,
            )
        self.db.set_setting("npc_demo_setup", True)
        for npc in self.list():
            if not self.messages(npc["id"], limit=1):
                self.say(npc["id"], "npc", greeting(npc, [self.page_card(p) for p in npc["page_ids"]]))

    def _demo_page(self, handle: str, niche: str, kind: str, dna: dict[str, Any]) -> str | None:
        try:
            page = self.pages.create(handle, "instagram", daily_target=3)
        except PageError:
            row = self.db.one("SELECT id FROM pages WHERE handle = ?", (handle,))
            return row["id"] if row else None
        page_id = page["id"]
        self.db.set_setting(f"page_niche:{page_id}", niche)
        self.db.set_setting(f"page_kind:{page_id}", kind)
        self.db.set_setting(f"demo_page:{page_id}", True)
        self.db.set_setting(f"test_page:{page_id}", True)
        self.pages._write_dna(page_id, dna | {"_source": "written by hand for the NPC demo"}, "approved")
        self.pages.update(page_id, template_id=MIX)
        return page_id

    def create_from_interview(
        self,
        *,
        name: str,
        look: dict[str, Any],
        handle: str,
        answers: dict[str, str],
        let_ai_decide: bool = True,
    ) -> dict[str, Any]:
        about = (answers.get("about") or "").strip()
        if not about:
            raise NpcError("tell me what the page is about first")
        kind = _kind_from_answer(answers.get("kind", ""))
        niche = "cooking" if re.search(r"cook|recipe|food|kitchen|meal", about, re.IGNORECASE) else _slug(about)
        page = self.pages.create(handle, "instagram", daily_target=_int(answers.get("volume"), 3))
        page_id = page["id"]
        self.db.set_setting(f"page_niche:{page_id}", niche)
        if kind:
            self.db.set_setting(f"page_kind:{page_id}", kind)
        dna = {
            "niche": about[:200],
            "niche_tags": [w for w in re.findall(r"[a-z]{4,}", about.lower())][:6],
            "audience": answers.get("audience", ""),
            "language": "English (UK)",
            "voice": answers.get("vibe", "") or "casual, lowercase, specific",
            "personas": [],
            "visual_style": {"text": "simple backdrops, big readable text", "animation": "2D illustrated cartoon style, one recurring simple character", "real": "real-looking footage, close-ups, natural light"}.get(kind or "", ""),
            "sound_style": answers.get("sound", "") or "the sound director decides per scene",
            "posting_rhythm": f"{answers.get('volume') or 3} a day",
            "caption_style": "one casual line and a question",
            "hashtags": [],
            "off_limits": _split(answers.get("never", "")),
            "past_winners": answers.get("inspiration", ""),
            "suggested_reel_type": "",
            "open_questions": [] if let_ai_decide else ["Mahi wants to confirm formats before mass runs."],
            "_source": "from the NPC setup interview",
        }
        self.pages._write_dna(page_id, dna, "approved")
        self.pages.update(page_id, template_id=MIX)
        brain = {
            "answers": {k: v for k, v in answers.items() if v},
            "themes": [] if (answers.get("themes", "").lower().startswith("no")) else _split(answers.get("themes", "")),
            "never": _split(answers.get("never", "")),
            "lessons": [],
            "let_ai_decide": let_ai_decide,
        }
        npc = self.create(
            name=name,
            title=f"Runs {page['handle']}",
            look=look,
            persona={"vibe": answers.get("vibe", ""), "goal": answers.get("goal", "")},
            page_ids=[page_id],
            brain=brain,
        )
        self.say(npc["id"], "npc", greeting(npc, [self.page_card(page_id)]))
        return npc


# ---- helpers ------------------------------------------------------------------------------


def clean_look(look: dict[str, Any]) -> dict[str, Any]:
    color = str(look.get("color") or "#7cf2c4")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        color = "#7cf2c4"
    return {
        "color": color,
        "shape": look.get("shape") if look.get("shape") in SHAPES else "bean",
        "eyes": look.get("eyes") if look.get("eyes") in EYES else "happy",
        "accessory": look.get("accessory") if look.get("accessory") in ACCESSORIES else "none",
    }


def greeting(npc: dict[str, Any], pages: list[dict[str, Any] | None]) -> str:
    handles = " and ".join(p["handle"] for p in pages if p) or "my page"
    return (
        f"hey, i'm {npc['name']}. i run {handles}. tell me what to make, like"
        f" “make 20 videos about cheap date nights, always end on a price”, ask me how my"
        f" videos are doing, or press Learn when there's new stuff for me to study."
    )


def next_interview_question(answers: dict[str, str], asked_deeper: int = 0) -> dict[str, Any] | None:
    for q in INTERVIEW:
        if q["id"] not in answers:
            return q
    i = asked_deeper
    if i < len(DEEPER):
        return {"id": f"deeper:{i}", "q": DEEPER[i], "chips": []}
    return None


def suggest_angles(topic: str, count: int, niche: str | None = None) -> list[str]:
    """Ways into a topic for the user to pick from (free). Never sent unless they pick one."""

    t = topic.strip().rstrip(".?!").lower()
    # They wrap a thing ("tacos"). Around an idea ("why chips go soggy") they are nonsense.
    if not t or len(t.split()) > 4 or re.match(r"(why|how|what|when|who|where|which|if|the \w+ (you|your|that))\b", t):
        return []
    pool = NICHE_ANGLES.get(niche or "", ANGLES)
    return [a.format(t=t) for a in pool][: max(4, min(count, len(pool)))]


def split_count(count: int, template_ids: list[str], scores: dict[str, float] | None = None) -> list[tuple[str, int]]:
    """Share a batch across templates. Learned scores (from approvals, kills and results)
    give better templates a bigger share; every template still gets at least one when the
    batch is big enough, so new formats keep being tried."""

    if not template_ids:
        return []
    scores = scores or {}
    weights = [max(0.25, 1.0 + float(scores.get(t, 0.0))) for t in template_ids]
    if count < len(template_ids):
        ranked = sorted(zip(template_ids, weights, strict=True), key=lambda p: -p[1])
        return [(t, 1) for t, _ in ranked[:count]]
    base = {t: 1 for t in template_ids}
    left = count - len(template_ids)
    total = sum(weights)
    shares = {t: left * w / total for t, w in zip(template_ids, weights, strict=True)}
    for t in template_ids:
        base[t] += int(shares[t])
    rest = count - sum(base.values())
    for t, _ in sorted(shares.items(), key=lambda p: -(p[1] - int(p[1])))[:rest]:
        base[t] += 1
    return [(t, n) for t, n in base.items() if n > 0]


# One plan from the strong model, by REEL_0060's token counts.
SCENES_TYPICAL_GBP = 0.05


def estimate(
    db: Database,
    templates: TemplateStore,
    plan: list[tuple[str | None, int]],
    cap_gbp: float = 0.10,
    quality: str = "",
    drawn_cap_gbp: float | None = None,
    over_clips: bool = False,
) -> dict[str, float]:
    typical, drawn = 0.0, 0
    each = {kind: typical_cost(db, kind) for kind in KINDS}
    for template_id, n in plan:
        row = templates.get(template_id) if template_id else None
        kind = template_kind(db, row) if row else "animation"
        typical += (typical_cost(db, OVER_CLIPS) if over_clips and not row else each[kind]) * n
        drawn += n if kind == "animation" else 0
    # The new animations of a batch may have a limit of their own.
    free = sum(n for template_id, n in plan if not template_id)
    most = sum(n for template_id, n in plan if template_id) * cap_gbp + free * (cap_gbp if drawn_cap_gbp is None else drawn_cap_gbp)
    films = sum(n for template_id, n in plan if not template_id) if quality == FILMED else 0
    planned = drawn if db.get_setting("strong_scenes", False) else 0
    return {
        "typical_gbp": round(
            min(typical, most)
            + (films * film_extra(db) if films else 0)
            + planned * SCENES_TYPICAL_GBP,
            2,
        ),
        "most_gbp": round(
            most + films * FILM_CAP_GBP + planned * SCENES_CAP_GBP, 2
        ),
    }


def _split(text: str) -> list[str]:
    parts = re.split(r"[,;\n]|\band\b", text or "")
    return [p.strip(" .") for p in parts if p.strip(" .")][:12]


def _merge(a: list[str], b: list[str]) -> list[str]:
    seen, out = set(), []
    for item in [*a, *b]:
        key = item.lower().strip()
        if key and key not in seen:
            seen.add(key)
            out.append(item)
    return out[:12]


def _slug(text: str) -> str:
    words = re.findall(r"[a-z]+", text.lower())
    stop = {"the", "a", "an", "about", "and", "for", "of", "my", "page", "videos", "reels", "with", "on"}
    keep = [w for w in words if w not in stop]
    return (keep[0] if keep else "general")[:30]


def _kind_from_answer(text: str) -> str | None:
    t = text.lower()
    if "text" in t:
        return "text"
    if "anim" in t or "cartoon" in t:
        return "animation"
    if "real" in t or "video" in t:
        return "real"
    return None


def _int(text: str | None, default: int) -> int:
    m = re.search(r"\d+", text or "")
    return max(1, min(int(m.group()), 12)) if m else default
