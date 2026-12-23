"""Compare typical results on one page, counting each post once."""

from statistics import median


def features(row):
    plan = row.get("plan") or {}
    recipe = row.get("recipe") or {}
    beats = plan.get("beats") or []
    duration = ((row.get("qa") or {}).get("media") or {}).get("duration") or sum(
        b.get("seconds", 0) for b in beats
    )
    labels = set()
    for name, value in [
        ("Subject", plan.get("subject")),
        ("Opening", plan.get("opening_idea") or plan.get("first_frame")),
        ("Form", plan.get("form") or (recipe.get("template") or {}).get("reel_type")),
        *[("Attention", tool) for tool in plan.get("attention_tools", [])],
    ]:
        if value:
            labels.add(f"{name} · {value.lower().strip()[:80]}")
    if duration:
        labels.add(
            "Under 15 seconds"
            if duration < 15
            else "15–30 seconds"
            if duration <= 30
            else "Over 30 seconds"
        )
        if beats:
            shots = sum(max(1, len(b.get("cuts", []))) for b in beats)
            labels.add(
                "Under 2 seconds per shot"
                if duration / shots < 2
                else "At least 2 seconds per shot"
            )
    if "narration" in recipe:
        labels.add("With narration" if recipe["narration"]["on"] else "Without narration")
    return labels


def ideas(db, page_id):
    rows = db.all(
        "SELECT r.plan,r.recipe,r.qa,s.* FROM reels r JOIN results s ON s.id = "
        "(SELECT MAX(id) FROM results WHERE reel_id=r.id) WHERE r.page_id=? AND r.status='posted'",
        (page_id,),
    )
    if len(rows) < 10:
        return []
    samples = [(features(row), row) for row in rows]
    comparisons = []
    for label in sorted(set().union(*(tags for tags, _ in samples))):
        for key, unit in [
            ("skip_pct", "% skipped in the first 3 seconds"),
            ("retention_pct", "% watched"),
            ("avg_watch_seconds", " seconds watched"),
            ("shares", " shares per 1,000 views"),
            ("saves", " saves per 1,000 views"),
            ("likes", " likes per 1,000 views"),
            ("views", " views"),
        ]:
            groups = [[], []]
            for tags, row in samples:
                value = row.get(key)
                if value is None:
                    continue
                if key in ("shares", "likes", "saves"):
                    if not row["views"]:
                        continue
                    value *= 1000 / row["views"]
                groups[label in tags].append(value)
            other, matching = groups
            if min(map(len, groups)) < 3:
                continue
            a, b = median(matching), median(other)
            # Fewer people skipping is the one number where lower is better.
            better = b - a if key == "skip_pct" else a - b
            if round(better, 1) > 0:
                comparisons.append(
                    (
                        better / (a + b),
                        f"{label} ({len(matching)} reels) — typically {a:,.1f}{unit} compared with {b:,.1f} for the rest.",
                    )
                )
    return [line for _, line in sorted(comparisons, reverse=True)[:4]]
