"""Learning at volume: hook drops.

Mahi pastes a big pile of hooks (100 at a time, several times a day): the on-screen first
lines of reels that are doing well. Each line becomes an Eyes sighting (source "pasted",
already read, free), sorted into a hook shape by a free rule-of-thumb reader. The digest then
says, in plain words, what the pile taught and how it changes the next videos:

* which hook shapes are winning now, and how that moved since the last drop;
* how the next 20 videos will open (at most 40% per shape and at least 30% exploring);
* the real hooks the script writer will be shown as shape examples (never copied word for word).

The shapes reach the videos as angles: each video in a batch gets one ("Secret: what nobody
tells you about crispy tacos"), and the existing Eyes path hands the hooks to the writer.
"""

from __future__ import annotations

import random
import re
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

from content_lab_factory.db import Database, dumps, now_iso

MAX_SHAPE_PERCENT = 40
MIN_EXPLORE_PERCENT = 30
MAX_LINES = 500

# Opening ideas for each attention tool.
SHAPES: dict[str, dict[str, Any]] = {
    "pov": {"label": "POV", "angle": "POV: {t}"},
    "secret": {"label": "Secret", "angle": "what nobody tells you about {t}"},
    "warning": {"label": "Warning / stop doing", "angle": "stop doing this with {t}"},
    "how_to": {"label": "How to", "angle": "how to do {t} properly"},
    "list": {"label": "List / ranking", "angle": "3 {t} things, ranked"},
    "question": {"label": "Question", "angle": "why does nobody get {t} right?"},
    "before_after": {"label": "Before and after", "angle": "{t}: before vs after"},
    "hot_take": {"label": "Hot take", "angle": "unpopular opinion about {t}"},
    "confession": {"label": "Confession", "angle": "i was doing {t} wrong for years"},
    "story": {"label": "Story", "angle": "the time {t} went completely wrong"},
    "relatable": {"label": "Relatable moment", "angle": "when {t} hits different"},
    "challenge": {"label": "Challenge or trend", "angle": "trying the viral {t} trend"},
    "dialogue": {"label": "Dialogue", "angle": "me vs my mate arguing about {t}"},
    "result_first": {"label": "Result first", "angle": "this is what {t} looks like when it works"},
    "quiz": {"label": "Quiz", "angle": "can you spot the mistake in {t}?"},
    "this_or_that": {"label": "This or that", "angle": "{t}: the classic or the new version?"},
    "myth_truth": {"label": "Myth and truth", "angle": "myth: {t} has to be complicated"},
    "sounds_fake": {"label": "Sounds fake", "angle": "this sounds fake but it's true about {t}"},
    "me_when": {"label": "Me when", "angle": "me when someone mentions {t}"},
    "escalation": {"label": "It gets worse", "angle": "{t} goes wrong and it gets worse"},
    "countdown": {"label": "Countdown", "angle": "top 5 moments in {t}"},
    "other": {"label": "Other", "angle": "{t}, but different"},
}

_EFFECTS = {
    "pov": "puts viewers in the scene so they can imagine what they would do",
    "secret": "hints at something viewers want to find out",
    "warning": "makes viewers check whether they make the same mistake",
    "how_to": "gives viewers a reason to follow along and try it themselves",
    "list": "gives viewers a series of ideas to compare",
    "question": "gets viewers thinking of an answer before they hear ours",
    "before_after": "invites viewers to look for what changed",
    "hot_take": "makes viewers decide whether they agree",
    "confession": "gets viewers curious about what went wrong",
    "story": "makes viewers want to know how it ends",
    "relatable": "reminds viewers of a moment they have lived through",
    "challenge": "makes viewers want to see if we can pull it off",
    "dialogue": "makes viewers curious about the reply",
    "result_first": "shows the payoff straight away so viewers want to see how we got there",
    "quiz": "gets viewers to guess so they stay for the answer",
    "this_or_that": "asks viewers to pick a side and compare it with our choice",
    "myth_truth": "makes viewers question something they thought they knew",
    "sounds_fake": "makes viewers want to see proof",
    "me_when": "helps viewers recognise themselves in the joke",
    "escalation": "makes viewers wonder how much worse things can get",
    "countdown": "keeps viewers guessing what will come first",
}

# Rule-of-thumb reader, checked in order; first match wins. Free and instant.
_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("pov", re.compile(r"^\s*pov\b|\bpov:", re.IGNORECASE)),
    ("result_first", re.compile(r"^\s*this is what .+ looks? like when\b", re.IGNORECASE)),
    ("quiz", re.compile(r"^\s*(guess|can you spot)\b", re.IGNORECASE)),
    ("myth_truth", re.compile(r"^\s*(myth\s*:|actually\b|you['’]ve been told\b)", re.IGNORECASE)),
    ("sounds_fake", re.compile(r"^\s*this sounds fake[,\s]+but\b", re.IGNORECASE)),
    ("me_when", re.compile(r"^\s*(me when|when you)\b", re.IGNORECASE)),
    ("escalation", re.compile(r"\b(it gets worse|each one (is )?worse)\b", re.IGNORECASE)),
    ("countdown", re.compile(r"^\s*top \d+\b|\branked\b", re.IGNORECASE)),
    ("warning", re.compile(r"\b(stop|never|don'?t|quit|avoid)\b.*\b(doing|using|making|buying|eating|this|these)\b|\bwarning\b|\bbiggest mistake", re.IGNORECASE)),
    ("secret", re.compile(r"nobody (tells|talks)|no one (tells|talks)|secret|they don'?t want you|hidden|the trick|hack\b|what (they|nobody)", re.IGNORECASE)),
    ("confession", re.compile(r"^\s*(i|i've|i'm|i was)\b.*\b(wrong|years|confess|admit|regret|finally)\b|\bconfession\b", re.IGNORECASE)),
    ("before_after", re.compile(r"before\s*(vs?|and|&|/)\s*after|then\s*(vs?|and|&)\s*now|\bday 1\b|\bglow.?up", re.IGNORECASE)),
    ("this_or_that", re.compile(r"\S\s+vs\.?\s+\S|\S\s+or\s+\S.*\?\s*$", re.IGNORECASE)),
    ("how_to", re.compile(r"^\s*how (to|i)\b|\brecipe\b|\bstep by step\b|\btutorial\b|\bin \d+ (min|minutes|seconds|steps)", re.IGNORECASE)),
    ("list", re.compile(r"^\s*\d+\s+\w+|\branking\b|\btier list\b|\bworst to best\b|\bthings (you|i)\b", re.IGNORECASE)),
    ("hot_take", re.compile(r"unpopular opinion|hot take|controversial|overrated|underrated|i said what i said|fight me", re.IGNORECASE)),
    ("dialogue", re.compile(r"^\s*(me|him|her|my (mum|mom|dad|bf|gf|boyfriend|girlfriend|friend))\s*:", re.IGNORECASE)),
    ("challenge", re.compile(r"\btrend\b|\bchallenge\b|\btrying the\b|\bviral\b", re.IGNORECASE)),
    ("story", re.compile(r"\bstorytime\b|\bthe day\b|\bthe time\b|\bso (this|i)\b|\bwhat happened\b", re.IGNORECASE)),
    ("relatable", re.compile(r"^\s*(when|that moment|that feeling|nobody:)\b", re.IGNORECASE)),
    ("question", re.compile(r"\?\s*$|^\s*(why|what|who|which|would you|have you|do you|did you|is it|are you)\b", re.IGNORECASE)),
]


# When a pile is for "every NPC", each hook's topic is guessed from its words (free).
NICHE_WORDS: dict[str, re.Pattern[str]] = {
    "cooking": re.compile(r"\b(recipe|cook\w*|taco|rice|pasta|pan|eggs?|steak|fries|bread|sauce|food|kitchen|chef|bak\w+|focaccia|pancakes?|air ?fryer|dinner|lunch|breakfast|salt|garlic|chicken|beef|feta|supermarket|meal)\b", re.IGNORECASE),
    "comics": re.compile(r"\b(marvel|dc|batman|joker|superman|villains?|heroes|hero|comics?|thanos|darkseid|spider-?man|avengers|x-men|wolverine|mcu)\b", re.IGNORECASE),
    "visionary": re.compile(r"\b(founders?|5am|routine|visionar\w*|startup|entrepreneur\w*|ceo|permission|success|discipline|building in public|ambition|mindset|millionaire)\b", re.IGNORECASE),
}


def niche_of(hook: str) -> str:
    for niche, rule in NICHE_WORDS.items():
        if rule.search(hook):
            return niche
    return ""


def shape_of(hook: str) -> str:
    for shape, rule in _RULES:
        if rule.search(hook):
            return shape
    return "other"


def style_of(reading: dict[str, Any]) -> str:
    """The shape a reader named, or the free rules' answer when it only said "other"."""

    style = str(reading.get("hook_style") or "other")
    return shape_of(str(reading.get("hook_text") or "")) if style == "other" else style


def split_hooks(text: str) -> list[str]:
    """One hook per line; drops bullets, numbering, quotes, @handles and like counts."""

    out: list[str] = []
    seen: set[str] = set()
    for raw in (text or "").splitlines():
        line = raw.strip()
        line = re.sub(r"^\s*(?:[-*•·]|\d{1,3}[.)])\s+", "", line)
        line = line.strip(" \t\"'“”‘’")
        line = re.sub(r"\s*[|·-]\s*[\d.,]+\s*[km]?\s*(likes|views|❤️?)?\s*$", "", line, flags=re.IGNORECASE)
        line = re.sub(r"\s+", " ", line).strip()
        if len(line) < 4 or line.startswith("@") or re.fullmatch(r"[\d.,\s]+[km]?", line, re.IGNORECASE):
            continue
        key = line.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(line[:220])
        if len(out) >= MAX_LINES:
            break
    return out


class Sorted(BaseModel):
    shapes: list[str] = Field(description="one shape id per hook, same order")


class HookDrop:
    def __init__(self, db: Database, writer: Any = None) -> None:
        self.db = db
        self.writer = writer

    def drop(self, text: str, *, niche: str = "", note: str = "") -> dict[str, Any]:
        hooks = split_hooks(text)
        niche = (niche or "").strip().lower()[:40]
        known = {
            (r["h"] or "").lower()
            for r in self.db.all(
                "SELECT json_extract(reading, '$.hook_text') AS h FROM sightings WHERE source = 'pasted'"
            )
        }
        fresh = [h for h in hooks if h.lower() not in known]
        shapes = {h: shape_of(h) for h in fresh}
        refined = self._refine(fresh, niche) if fresh else {}
        shapes.update({h: s for h, s in refined.items() if s in SHAPES})
        drop_id = self.db.next_id("DROP")
        stamp = now_iso()
        for h in fresh:
            sid = self.db.next_id("SEEN")
            reading = {
                "is_reel": True,
                "hook_text": h,
                "niche": niche or niche_of(h),
                "hook_style": shapes[h],
                "format": "other",
                "closest_template": "",
                "why_it_works": "",
                "drop": drop_id,
            }
            self.db.execute(
                "INSERT INTO sightings(id, source, file, link, note, status, reading, created_at, updated_at)"
                " VALUES (?, 'pasted', NULL, NULL, ?, 'read', ?, ?, ?)",
                (sid, (note or drop_id)[:200], dumps(reading), stamp, stamp),
            )
        counts = Counter(shapes[h] for h in fresh)
        self.db.log_event(drop_id, "hooks_dropped", {"added": len(fresh), "niche": niche, "shapes": dict(counts)})
        return {
            "drop_id": drop_id,
            "added": len(fresh),
            "duplicates": len(hooks) - len(fresh),
            "niche": niche,
            "shapes": [
                {"id": s, "label": SHAPES[s]["label"], "count": n} for s, n in counts.most_common()
            ],
            "read_by": "ai" if refined else "rules",
        }

    def _refine(self, hooks: list[str], niche: str) -> dict[str, str]:
        """With a text AI key, one cheap call re-sorts the whole pile (~100 hooks for well
        under 1p). Without one the free rules stand."""

        if not getattr(self.writer, "enabled", False) or len(hooks) > 300:
            return {}
        try:
            out = self.writer.structured(
                purpose="hook_drop",
                system=(
                    "Sort each reel hook into exactly one shape id from: "
                    + ", ".join(SHAPES)
                    + ". Answer with the ids only, in the same order."
                ),
                prompt=dumps({"niche": niche, "hooks": hooks}),
                output=Sorted,
                subject="hooks",
                max_tokens=1500 + 12 * len(hooks),  # room to think before it answers
                effort="low",
                estimate_input_tokens=60 + 20 * len(hooks),
            )
            if len(out.shapes) != len(hooks):
                return {}
            return dict(zip(hooks, out.shapes, strict=True))
        except Exception:  # noqa: BLE001
            return {}

    # ---- what it learned ------------------------------------------------------------------
    def rows(self, niches: list[str] | None = None, since: str | None = None) -> list[dict[str, Any]]:
        rows = self.db.all(
            "SELECT id, source, reading, created_at FROM sightings WHERE status = 'read'"
            + (" AND created_at > ?" if since else "")
            + " ORDER BY created_at DESC LIMIT 2000",
            (since,) if since else (),
        )
        out = []
        for r in rows:
            reading = r["reading"] if isinstance(r["reading"], dict) else _loads(r["reading"])
            if not reading.get("hook_text"):
                continue
            n = (reading.get("niche") or "").lower()
            if niches and n and not any(x and x in n for x in niches):
                continue
            out.append({**r, "reading": {**reading, "hook_style": style_of(reading)}})
        return out

    def digest(self, niches: list[str] | None = None, *, next_count: int = 20, since: str | None = None) -> dict[str, Any]:
        """What the hooks taught, compared with before, and how the next videos will open."""

        all_rows = self.rows(niches)
        cut = since or (datetime.now(UTC) - timedelta(hours=24)).isoformat()
        new = [r for r in all_rows if (r["created_at"] or "") > cut]
        old = [r for r in all_rows if (r["created_at"] or "") <= cut]
        now_share = _shares(all_rows)
        before_share = _shares(old)
        moves = []
        for s, pct in now_share.items():
            b = before_share.get(s, 0)
            if s != "other" and old and abs(pct - b) >= 5:
                moves.append({"id": s, "label": SHAPES.get(s, SHAPES["other"])["label"], "before": b, "after": pct})
        moves.sort(key=lambda m: -abs(m["after"] - m["before"]))
        plan = next_shapes(now_share, next_count)
        examples: dict[str, list[str]] = {}
        for r in all_rows:
            s = r["reading"].get("hook_style") or "other"
            if len(examples.setdefault(s, [])) < 3:
                examples[s].append(r["reading"]["hook_text"])
        top = [
            {"id": s, "label": SHAPES.get(s, SHAPES["other"])["label"], "pct": pct, "examples": examples.get(s, [])}
            for s, pct in sorted(now_share.items(), key=lambda p: -p[1])
        ][:6]
        lengths = [len(r["reading"]["hook_text"].split()) for r in all_rows]
        findings: list[str] = []
        named = [t for t in top if t["id"] != "other"]
        if named:
            findings.append(f"{named[0]['label']} hooks are the most common shape right now ({named[0]['pct']}% of {len(all_rows)}).")
        if len(named) > 1:
            findings.append(f"next is {named[1]['label']} ({named[1]['pct']}%).")
        planned = {item["id"]: item["count"] for item in plan}
        for tool in top:
            sid = tool["id"]
            if sid not in _EFFECTS:
                continue
            uses = planned.get(sid, 0)
            findings.append(
                f"{tool['label']} ({uses} of the next {next_count} openings) {_EFFECTS[sid]}."
            )
        if lengths:
            avg = sum(lengths) / len(lengths)
            findings.append(f"winning hooks are short: about {round(avg)} words on average, so i'll keep mine under {max(6, round(avg) + 2)}.")
        q = sum(1 for r in all_rows if r["reading"]["hook_text"].rstrip().endswith("?"))
        if all_rows and q / len(all_rows) >= 0.2:
            findings.append(f"{round(100 * q / len(all_rows))}% end on a question.")
        for m in moves[:2]:
            word = "up" if m["after"] > m["before"] else "down"
            findings.append(f"{m['label']} is {word} from {m['before']}% to {m['after']}% since the last pile.")
        return {
            "total": len(all_rows),
            "new": len(new),
            "pasted": sum(1 for r in all_rows if r["source"] == "pasted"),
            "screenshots": sum(1 for r in all_rows if r["source"] == "screenshot"),
            "watchlist": sum(1 for r in all_rows if r["source"] == "watchlist"),
            "feed": sum(1 for r in all_rows if r["source"] == "feed"),
            "top_shapes": top,
            "moves": moves[:5],
            "next": {"count": next_count, "shapes": plan},
            "findings": findings,
            "shares": now_share,
            "avg_words": round(sum(lengths) / len(lengths), 1) if lengths else None,
        }


def next_shapes(shares: dict[str, int], count: int) -> list[dict[str, Any]]:
    """Keep the observed shares intact and limit how often we act on them."""

    if count <= 0:
        return []
    # Round to the nearest whole reel, with at least one slot for tiny batches.
    cap = max(1, (count * MAX_SHAPE_PERCENT + 50) // 100)
    known = {s: shares[s] for s in SHAPES if s != "other" and shares.get(s, 0) > 0}
    # Even a well-studied page needs room for experiments. Reserve the least
    # represented shapes when there aren't enough unseen ones to spread the batch.
    ranked = sorted(known, key=known.get, reverse=True)
    available = [s for s in SHAPES if s != "other"]
    proven = {s: known[s] for s in ranked[: len(available) - 3]}
    others = {s: 1 for s in available if s not in proven}
    familiar = count * (100 - MIN_EXPLORE_PERCENT) // 100
    plan = {s: min(cap, n) for s, n in _spread(familiar, proven).items()}
    # Give any overflow to experiments rather than over-weighting a rare example.
    explore = _spread(count - sum(plan.values()), others)
    out = [
        {"id": s, "label": SHAPES[s]["label"], "count": n, "why": why}
        for why, allocation in (("proven", plan), ("explore", explore))
        for s, n in allocation.items()
        if n
    ]
    return sorted(out, key=lambda x: (x["why"] != "proven", -x["count"]))


def shaped_angles(topic: str, plan: list[dict[str, Any]], base: list[str], seed: str = "") -> list[str]:
    """One angle per video: a learned hook shape opening a varied angle on the topic
    ("Secret hook: the cheap version of tacos"), so a batch varies in both."""

    t = topic.strip().rstrip(".").lower()
    if not t or not plan:
        return base
    shapes: list[str] = []
    for item in plan:
        shapes += [item["id"]] * int(item["count"])
    random.Random(seed or t).shuffle(shapes)
    out: list[str] = []
    for i, sid in enumerate(shapes):
        shape = SHAPES.get(sid, SHAPES["other"])
        angle = base[i % len(base)] if base else shape["angle"].format(t=t)
        line = f"{shape['label']} hook: {angle}"
        if line in out:
            line = f"{shape['label']} hook: " + shape["angle"].format(t=t)
        out.append(line)
    return out


def _shares(rows: list[dict[str, Any]]) -> dict[str, int]:
    if not rows:
        return {}
    c = Counter((r["reading"].get("hook_style") or "other") for r in rows)
    total = sum(c.values())
    return {s: round(100 * n / total) for s, n in c.items()}


def _spread(n: int, weights: dict[str, float]) -> dict[str, int]:
    if n <= 0 or not weights:
        return {}
    total = sum(weights.values())
    raw = {k: n * w / total for k, w in weights.items()}
    base = {k: int(v) for k, v in raw.items()}
    for k, _ in sorted(raw.items(), key=lambda p: -(p[1] - int(p[1])))[: n - sum(base.values())]:
        base[k] += 1
    return base


def _loads(text: Any) -> dict[str, Any]:
    import json

    try:
        return json.loads(text or "{}")
    except (TypeError, ValueError):
        return {}
