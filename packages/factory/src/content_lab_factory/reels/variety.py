"""Give the writer creative history without turning it into a recipe."""

import re


def describe(plan):
    beats = plan.get("beats") or []
    shots = [b.get("shot") or {} for b in beats]
    return {
        "angle": (plan.get("concept") or "")[:130],
        "form": (plan.get("story") or " ".join(b.get("role", "") for b in beats))[:130],
        "look": " / ".join(dict.fromkeys(s.get("setting", "") for s in shots))[:100],
        "opening": (
            plan.get("first_frame") or (shots and shots[0].get("action")) or plan.get("hook", "")
        )[:120],
        "answer": (plan.get("payoff") or "")[:100],
        "seconds": round(sum(b.get("seconds", 0) for b in beats), 1),
    }


def history(db, page_id, reel_id):
    batch = db.get_setting(f"batch:{reel_id}") or []
    recent = (
        db.all(
            "SELECT id,plan FROM reels WHERE page_id IS ? AND id != ? AND plan != '{}' "
            "AND status NOT IN ('failed', 'killed') ORDER BY created_at DESC,id DESC LIMIT 40",
            (page_id, reel_id),
        )
        if page_id
        else []
    )
    if batch:
        markers = ",".join("?" for _ in batch)
        recent.extend(
            db.all(
                f"SELECT id,plan FROM reels WHERE id IN ({markers}) AND id != ? AND plan != '{{}}'"
                " AND status NOT IN ('failed', 'killed') ORDER BY created_at DESC, id DESC",
                (*batch, reel_id),
            )
        )
    return {row["id"]: row["plan"] for row in recent}


def similar(a, b):
    def words(s):
        return set(re.findall(r"\w+", s.casefold())) - {
            "the",
            "a",
            "an",
            "and",
            "of",
            "to",
            "in",
            "is",
        }

    x, y = words(a), words(b)
    return bool(x and y and 2 * len(x & y) / (len(x) + len(y)) >= 0.72)


def duplicate(plan, previous, variable=None):
    def script(p):
        return " ".join(
            b.get("text", "") + " " + b.get("say", "")
            for i, b in enumerate(p.get("beats", []))
            if variable is None or i in variable
        )

    current = describe(plan)
    for key, old in previous.items():
        prior = describe(old)
        same = [
            k
            for k in ("angle", "opening", "answer", "form", "look")
            if similar(current[k], prior[k])
        ]
        if similar(script(plan), script(old)):
            same.append("script")
        if variable is not None:
            repeated = "script" in same
        else:
            repeated = ("script" in same and len(same) >= 2) or (
                len(same) >= 3
                and ("angle" in same or "answer" in same)
                and ("answer" in same or "opening" in same)
            )
        if repeated:
            return f"Too close to {key}: similar {', '.join(same)}. Keep the theme and rethink the idea."
    return ""
