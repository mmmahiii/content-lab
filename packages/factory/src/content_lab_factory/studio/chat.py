"""Talking to an NPC, and its Learn button.

Replies come from Claude's cheapest model when a key is set (well under a penny), and from a
built-in reader of the factory's own data otherwise, so chatting always works. Either way an
NPC can turn "make 30 videos about X, always with Y" into a proposal you approve with one tap.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from pydantic import BaseModel, Field

from content_lab_factory.db import dumps, now_iso
from content_lab_factory.studio.hookdrop import HookDrop
from content_lab_factory.studio.npcs import NpcStore, _merge, _split, split_count, suggest_angles

CHAT_MODEL = "claude-haiku-5-5"

_MAKE = re.compile(
    r"\b(?:make|create|generate|do|give me|produce|need|want)\b.*?\b(\d{1,3})\b\s*(?:more\s+)?"
    r"(?:videos?|reels?|vids?|posts?|ones?)?(?:\s+(?:about|on|of|for)\s+(?P<topic>.+))?",
    re.IGNORECASE,
)
_THEMES = re.compile(
    r"\b(?:always|every (?:video|reel|one)|each (?:video|reel|one)|include|with|featuring|keep)\b\s+(?P<t>.+)$",
    re.IGNORECASE,
)


class Proposal(BaseModel):
    count: int = Field(ge=1, le=100)
    topic: str = Field(max_length=200)
    themes: list[str] = Field(default_factory=list, max_length=12)
    kind: str = Field(default="", description="text, animation, real or empty")


class ChatReply(BaseModel):
    reply: str = Field(description="what the NPC says back, in its own voice, under 90 words")
    proposal: Proposal | None = Field(
        default=None, description="only when asked to make videos: the batch to propose"
    )
    remember: list[str] = Field(
        default_factory=list,
        max_length=4,
        description="standing themes the user wants in EVERY video from now on, if they said so",
    )
    never: list[str] = Field(default_factory=list, max_length=4)


class Lessons(BaseModel):
    lessons: list[str] = Field(max_length=5, description="short, concrete lessons for next videos")
    question: str = Field(default="", description="the single most useful question to ask")


def parse_make(text: str) -> dict[str, Any] | None:
    m = _MAKE.search(text)
    if not m:
        return None
    count = int(m.group(1))
    topic = (m.group("topic") or "").strip()
    themes: list[str] = []
    if topic:
        split = re.split(r"[,;]\s*|\s+-\s+|\.\s+", topic, maxsplit=1)
        topic = split[0]
        rest = split[1] if len(split) > 1 else ""
        t = _THEMES.search(topic)
        if t and t.start() > 0:
            rest = f"{t.group('t')}, {rest}"
            topic = topic[: t.start()].strip()
        if rest:
            t2 = _THEMES.search(rest)
            themes = _split(t2.group("t") if t2 else rest)
    kind = ""
    low = text.lower()
    if "anim" in low or "cartoon" in low:
        kind = "animation"
    elif "text" in low or "notes app" in low or "quiz" in low:
        kind = "text"
    elif "real" in low or "footage" in low:
        kind = "real"
    return {
        "count": max(1, min(count, 100)),
        "topic": topic.strip(" .!?")[:200],
        "themes": themes,
        "kind": kind,
    }


class NpcBrain:
    def __init__(self, store: NpcStore, writer: Any, eyes: Any = None, bank: Any = None) -> None:
        self.store = store
        self.writer = writer
        self.eyes = eyes
        self.bank = bank

    # ---- chat ------------------------------------------------------------------------------
    def chat(self, npc_id: str, text: str) -> list[dict[str, Any]]:
        npc = self.store.require(npc_id)
        text = text.strip()[:2000]
        if not text:
            return []
        mine = self.store.say(npc_id, "you", text)
        reply = None
        if getattr(self.writer, "enabled", False):
            try:
                reply = self._claude_reply(npc, text)
            except Exception:  # noqa: BLE001 - fall back to the built-in reply
                reply = None
        if reply is None:
            reply = self._builtin_reply(npc, text)
        out_text, meta = reply
        answer = self.store.say(npc_id, "npc", out_text, meta)
        return [mine, answer]

    def _context(self, npc: dict[str, Any]) -> dict[str, Any]:
        pages = [p for p in (self.store.page_card(pid) for pid in npc["page_ids"]) if p]
        brain = self.store.brain(npc["id"])
        return {
            "pages": pages,
            "brain": brain,
            "reels": self.store.recent_reels(npc["page_ids"], limit=8),
            "questions": self.store.questions(npc["id"]),
        }

    def _claude_reply(self, npc: dict[str, Any], text: str) -> tuple[str, dict[str, Any]]:
        ctx = self._context(npc)
        history = self.store.messages(npc["id"], limit=10)
        system = (
            f"You are {npc['name']}, an NPC character who owns and runs these social pages in a"
            f" content factory: {', '.join(p['handle'] for p in ctx['pages'])}. Persona:"
            f" {dumps(npc['persona'])}. You talk to your boss (the user) about your videos."
            " Speak in your own voice, short and specific, using the real numbers below. Never"
            " invent results. If asked to make videos, fill `proposal` (count, topic, themes)"
            " and say what you'd make; the user approves it with a button. If they say something"
            " should be in every video, put it in `remember`; if they say never do something, put"
            " it in `never`. You can make all three kinds on any topic: text formats, animation"
            " and real-life video; leave `kind` empty for a mix unless they ask for one. When asked"
            " what you learned, use `last_report` in your brain: what you studied, what you"
            " learned and how your next 20 videos change. End with at most one useful question."
        )
        prompt = (
            f"Your pages and stats: {dumps(ctx['pages'])}\n"
            f"Recent videos: {dumps(ctx['reels'])}\n"
            f"Your brain (answers, standing themes, lessons): {dumps(ctx['brain'])}\n"
            f"Most useful open questions: {dumps(ctx['questions'])}\n"
            "Conversation so far:\n"
            + "\n".join(f"{m['role']}: {m['text']}" for m in history[-10:])
            + f"\nyou: {text}"
        )
        reply = self.writer.structured(
            purpose="npc_chat",
            system=system,
            prompt=prompt,
            output=ChatReply,
            subject=npc["id"],
            max_tokens=1200,
            effort="low",
            estimate_input_tokens=3000,
            model=CHAT_MODEL,
        )
        meta: dict[str, Any] = {"by": "claude"}
        brain = self.store.brain(npc["id"])
        if reply.remember:
            brain["themes"] = _merge(brain["themes"], reply.remember)
            meta["remembered"] = reply.remember
        if reply.never:
            brain["never"] = _merge(brain["never"], reply.never)
        if reply.remember or reply.never:
            self.store.save_brain(npc["id"], brain)
        if reply.proposal:
            meta["proposal"] = self._proposal(npc, reply.proposal.model_dump())
        return reply.reply, meta

    def _proposal(self, npc: dict[str, Any], p: dict[str, Any]) -> dict[str, Any]:
        page_id = npc["page_ids"][0] if npc["page_ids"] else None
        kind = p.get("kind") or ""  # empty: every kind (text, animation, real-life)
        themes = _merge(p.get("themes") or [], self.store.brain(npc["id"])["themes"])
        templates = self.store.templates_for(page_id, kind or None) if page_id else []
        return {
            "type": "batch",
            "page_id": page_id,
            "pages": npc["page_ids"],
            "count": p["count"],
            "topic": p.get("topic") or "",
            "themes": themes,
            "kind": kind,
            "templates": [
                {"id": t["id"], "name": t["name"], "kind": t["kind"]} for t in templates[:12]
            ],
            "kinds": sorted({t["kind"] for t in templates}),
            "angles": suggest_angles(
                p.get("topic") or "",
                p["count"],
                self.store.pages.niche_of(page_id) if page_id else None,
            )[:6],
            "status": "proposed",
        }

    def _builtin_reply(self, npc: dict[str, Any], text: str) -> tuple[str, dict[str, Any]]:
        low = text.lower()
        ctx = self._context(npc)
        meta: dict[str, Any] = {"by": "built-in"}
        brain = ctx["brain"]
        made = parse_make(text)
        if made:
            if not made["topic"]:
                about = (ctx["pages"][0]["about"] if ctx["pages"] else "") or "my usual stuff"
                made["topic"] = about.split(":")[0][:80]
            meta["proposal"] = self._proposal(npc, made)
            p = meta["proposal"]
            extra = (
                " with " + ", ".join(f"“{t}”" for t in p["themes"]) + " in every one"
                if p["themes"]
                else ""
            )
            return (
                f"on it. {p['count']} videos about {p['topic']}{extra}. i'll spread them over"
                f" {len(p['templates']) or 'my'} formats and different angles so no two feel the"
                " same. tap Make them when you're happy, or change anything first.",
                meta,
            )
        rem = re.search(
            r"\b(?:always|every (?:video|reel)|remember to|from now on)\b\s*(?:include|add|have|use|put|mention)?\s*(?P<t>.+)",
            text,
            re.IGNORECASE,
        )
        if rem:
            items = _split(rem.group("t"))
            brain["themes"] = _merge(brain["themes"], items)
            self.store.save_brain(npc["id"], brain)
            meta["remembered"] = items
            return (f"got it. from now on every video gets: {', '.join(items)}.", meta)
        never = re.search(r"\b(?:never|don't ever|stop)\b\s*(?P<t>.+)", text, re.IGNORECASE)
        if never and "?" not in text:
            items = _split(never.group("t"))
            brain["never"] = _merge(brain["never"], items)
            self.store.save_brain(npc["id"], brain)
            return (f"noted, i won't: {', '.join(items)}.", meta)
        if re.search(r"\blearn\b", low):
            result = self.learn(npc["id"], quiet=True)
            return (result["summary"], {"by": "built-in", "lessons": result["lessons"]})
        if re.search(r"how.*(doing|going)|stats|numbers|results|performance", low):
            lines = []
            for p in ctx["pages"]:
                s = p["stats"]
                views = f", about {s['avg_views']:,} views each" if s["avg_views"] else ""
                lines.append(
                    f"{p['handle']}: {s['made']} made, {s['waiting']} waiting for you,"
                    f" {s['approved']} approved, {s['killed']} killed, {s['posted']} posted{views}"
                )
            tail = (
                ""
                if any(p["stats"]["results"] for p in ctx["pages"])
                else " no real numbers yet, so i'm judging by your approvals."
            )
            return ("; ".join(lines) + "." + tail, meta)
        if re.search(r"video|reel|post|made|show", low):
            reels = ctx["reels"][:5]
            if not reels:
                return ("nothing made yet. tell me a topic and how many, and i'll start.", meta)
            meta["reels"] = [r["id"] for r in reels]
            listed = "; ".join(f"“{r['hook'] or r['id']}” ({r['status']})" for r in reels)
            return (f"my latest: {listed}. tap one to watch it.", meta)
        if re.search(r"\bwhy\b", low) and ctx["reels"]:
            r = ctx["reels"][0]
            why = r.get("sound_why")
            sound = (
                f" sound: {why if isinstance(why, str) else '; '.join(why or [])}." if why else ""
            )
            src = r.get("visual_sources")
            vis = f" visuals: {src}." if src else ""
            return (
                f"for “{r['hook'] or r['id']}” i used template {r['template_id']}.{vis}{sound}",
                meta,
            )
        if re.search(r"trend|eyes|feed|viral", low):
            return (self._eyes_line(), {"by": "built-in", "link": "/eyes"})
        if re.search(r"sound|music|audio|ears", low):
            return (self._ears_line(), {"by": "built-in", "link": "/ears"})
        q = ctx["questions"][0] if ctx["questions"] else None
        hint = f" quick one for you: {q['q']}" if q else ""
        return (
            "i can't think freely without a Claude key yet (add one in Settings), but i can"
            " make batches, show my videos and numbers, remember themes, and learn." + hint,
            meta,
        )

    def _eyes_line(self) -> str:
        if self.eyes is None:
            return "my eyes aren't connected."
        try:
            board = self.eyes.board()
        except Exception:  # noqa: BLE001
            return "couldn't read the eyes board just now."
        top = (board.get("templates") or [])[:2]
        if not top:
            return "the eyes haven't seen enough reels yet. drop a few screenshots in Eyes and i'll copy their shapes, never their words."
        return (
            "from the eyes: "
            + ", ".join(f"{t['name']} keeps showing up" for t in top)
            + ". i lean my formats that way."
        )

    def _ears_line(self) -> str:
        db = self.store.db
        sounds = int(
            db.scalar("SELECT COUNT(*) FROM assets WHERE kind = 'sound' AND status = 'approved'")
            or 0
        )
        tracks = int(
            db.scalar("SELECT COUNT(*) FROM assets WHERE kind = 'music' AND status = 'approved'")
            or 0
        )
        return (
            f"my ears have {sounds} real sounds and {tracks} music tracks. i look at what's on screen"
            " and pick the sound for it: sizzles for a pan, pings for chats, typing for notes."
            + (" no music tracks yet, so it's real sounds only." if tracks == 0 else "")
        )

    # ---- learn -----------------------------------------------------------------------------
    def learn(self, npc_id: str, *, quiet: bool = False) -> dict[str, Any]:
        npc = self.store.require(npc_id)
        brain = self.store.brain(npc_id)
        since = brain.get("last_learned_at") or "1970"
        db = self.store.db
        pages = npc["page_ids"] or [""]
        marks = ",".join("?" for _ in pages)
        reels = db.all(
            f"SELECT id, template_id, status, plan, updated_at FROM reels WHERE page_id IN ({marks})",
            tuple(pages),
        )
        new = [r for r in reels if (r["updated_at"] or "") > since]
        by_template: dict[str, Counter[str]] = defaultdict(Counter)
        for r in reels:
            by_template[r["template_id"]][r["status"]] += 1
        results = db.all(
            f"SELECT x.template_id, r.views, r.shares, r.saves FROM results r JOIN reels x ON"
            f" x.id = r.reel_id WHERE x.page_id IN ({marks})",
            tuple(pages),
        )
        views: dict[str, list[int]] = defaultdict(list)
        for r in results:
            if r.get("views") is not None:
                views[r["template_id"]].append(int(r["views"]))
        names = {t["id"]: t["name"] for t in self.store.templates.list()}
        scores: dict[str, float] = {}
        lessons: list[str] = []
        avg_all = (
            (sum(sum(v) for v in views.values()) / max(1, sum(len(v) for v in views.values())))
            if views
            else 0
        )
        for tid, c in by_template.items():
            liked = c["approved"] + c["posted"]
            judged = liked + c["killed"]
            score = 0.0
            if judged:
                score += (liked - c["killed"]) / judged
            if views.get(tid) and avg_all:
                score += min(1.0, (sum(views[tid]) / len(views[tid]) / avg_all) - 1)
            scores[tid] = round(score, 2)
            if judged >= 2 and c["killed"] / judged >= 0.6:
                lessons.append(
                    f"you kill most of my {names.get(tid, tid)} videos, so i'll make fewer of those."
                )
            elif judged >= 2 and liked / judged >= 0.7:
                lessons.append(
                    f"you like my {names.get(tid, tid)} videos, so i'll make more of them."
                )
        if views:
            best = max(views, key=lambda t: sum(views[t]) / len(views[t]))
            lessons.append(
                f"{names.get(best, best)} gets the most views so far (about {round(sum(views[best]) / len(views[best])):,})."
            )
        answers = [k for k in brain["answers"] if k.startswith("kill:")]
        reasons = Counter(brain["answers"][k].lower() for k in answers)
        if reasons:
            reason, n = reasons.most_common(1)[0]
            lessons.append(
                f"the most common reason you kill my videos is “{reason}” ({n}x). i'll be stricter on it."
            )
        # Hooks at volume: what the pile of hooks says, and how the next videos will open.
        niches = [n for n in (self.store.pages.niche_of(p) for p in npc["page_ids"]) if n]
        seen_new = self._seen_new(since, niches)
        if seen_new and self.eyes is not None:
            lessons.append(
                f"the eyes saw {seen_new} new reels; their hook shapes now feed my next scripts."
            )
        drop = HookDrop(db)
        hooks = drop.digest(niches, since=since if since != "1970" else None)
        if hooks["total"]:
            lessons = hooks["findings"][:3] + lessons
        question = ""
        if getattr(self.writer, "enabled", False) and (new or results or seen_new):
            try:
                out = self.writer.structured(
                    purpose="npc_learn",
                    system=(
                        f"You are {npc['name']}, an NPC running social pages. Turn the raw facts"
                        " into at most 5 short, concrete lessons for your next videos, in your own"
                        " voice. Never invent numbers."
                    ),
                    prompt=dumps(
                        {
                            "template_stats": {
                                names.get(k, k): dict(v) for k, v in by_template.items()
                            },
                            "views_by_template": {names.get(k, k): v for k, v in views.items()},
                            "kill_reasons": dict(reasons),
                            "draft_lessons": lessons,
                            "recent_hooks": [(r.get("plan") or {}).get("hook") for r in new[:15]],
                        }
                    ),
                    output=Lessons,
                    subject=npc_id,
                    max_tokens=900,
                    effort="low",
                    estimate_input_tokens=2000,
                    model=CHAT_MODEL,
                )
                lessons = out.lessons or lessons
                question = out.question
            except Exception:  # noqa: BLE001
                pass
        if not lessons:
            lessons = (
                [
                    "nothing new to learn from yet. approve or kill a few videos, or type in results, and press Learn again."
                ]
                if not new
                else [
                    f"looked at {len(new)} new videos; not enough approvals or results yet to change anything."
                ]
            )
        stamp = now_iso()
        before_scores = brain.get("template_scores") or {}
        report = self._report(
            npc, brain, before_scores, scores, hooks, lessons, new, results, seen_new, stamp
        )
        brain["hook_shares"] = hooks.get("shares") or brain.get("hook_shares") or {}
        brain["last_report"] = report
        brain["template_scores"] = scores
        brain["lessons"] = brain["lessons"] + [
            {"text": t, "from": "learn", "at": stamp} for t in lessons
        ]
        brain["last_learned_at"] = stamp
        brain["learn_count"] = int(brain.get("learn_count", 0)) + 1
        self.store.save_brain(npc_id, brain)
        summary = (
            f"studied {len(new)} new videos, {len(results)} results and {seen_new} new eyes sightings. "
            + " ".join(lessons[:3])
        )
        if question:
            summary += f" question: {question}"
        if not quiet:
            self.store.say(npc_id, "npc", summary, {"lessons": lessons, "by": "learn"})
        db.log_event(npc_id, "npc_learned", {"lessons": lessons, "scores": scores})
        return {
            "summary": summary,
            "lessons": lessons,
            "scores": scores,
            "new_reels": len(new),
            "report": report,
        }

    def _seen_new(self, since: str, niches: list[str]) -> int:
        """New screenshots the Eyes read that matter to this NPC: its own topic, or no topic
        known. A cooking NPC doesn't count the comics reels."""

        import json

        rows = self.store.db.all(
            "SELECT reading FROM sightings WHERE status = 'read' AND source != 'pasted' AND updated_at > ?",
            (since,),
        )
        wanted = [n.lower() for n in niches if n]
        count = 0
        for r in rows:
            reading = (
                r["reading"] if isinstance(r["reading"], dict) else json.loads(r["reading"] or "{}")
            )
            niche = str(reading.get("niche") or "").lower()
            if not niche or not wanted or any(n in niche for n in wanted):
                count += 1
        return count

    def _report(
        self,
        npc: dict[str, Any],
        brain: dict[str, Any],
        before: dict[str, float],
        after: dict[str, float],
        hooks: dict[str, Any],
        lessons: list[str],
        new: list[dict[str, Any]],
        results: list[dict[str, Any]],
        seen_new: int,
        stamp: str,
    ) -> dict[str, Any]:
        """The "what i learned, and what changes" card: plain facts, before and after."""

        names = {t["id"]: t["name"] for t in self.store.templates.list()}
        formats: list[dict[str, Any]] = []
        page = (npc["page_ids"] or [None])[0]
        if page:
            ids = [t["id"] for t in self.store.templates_for(page, None)]
            was = dict(split_count(20, ids, before))
            now = dict(split_count(20, ids, after))
            for tid in ids:
                if was.get(tid, 0) or now.get(tid, 0):
                    formats.append(
                        {
                            "id": tid,
                            "name": names.get(tid, tid),
                            "before": was.get(tid, 0),
                            "after": now.get(tid, 0),
                        }
                    )
            formats.sort(key=lambda f: -(f["after"]))
        prev = brain.get("hook_shares") or {}
        shapes = hooks["next"]["shapes"] if hooks["total"] else []
        return {
            "at": stamp,
            "studied": {
                "videos": len(new),
                "results": len(results),
                "new_hooks": hooks.get("new", 0),
                "hooks_total": hooks.get("total", 0),
                "eyes_new": seen_new,
            },
            "learned": lessons[:6],
            "next_count": 20,
            "hook_plan": shapes,
            "hook_moves": [
                {"label": m["label"], "before": prev.get(m["id"], m["before"]), "after": m["after"]}
                for m in hooks.get("moves", [])
            ],
            "top_shapes": hooks.get("top_shapes", []),
            "formats": formats,
            "formats_changed": any(f["before"] != f["after"] for f in formats),
            "how_applied": [
                "each new video gets one hook shape from the plan above as its angle",
                "the script writer is shown real hooks of that shape as examples (never copied)",
                "formats you approve or that get views get a bigger share of each batch",
            ],
        }
