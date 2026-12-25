from datetime import datetime, timedelta

from content_lab_factory.db import dumps
from content_lab_factory.reels import history
from content_lab_factory.studio.npcs import estimate

NEW, OLD = "2026-12-24T09:00:00+00:00", "2026-12-23T12:00:00+00:00"


def _reel(db, reel_id, *, kind="animation", cost=0.05, start=0.0, minutes=10.0, app=NEW, **design):
    """One finished reel that started ``start`` minutes after midnight."""

    midnight = datetime.fromisoformat("2026-12-22T00:00:00+00:00")
    begin, end = (midnight + timedelta(minutes=m) for m in (start, start + minutes))
    recipe = {
        "plan_source": "brief",
        "beats": [{"parts": []}, {"parts": []}],
        "app_updated": app,
        "design": {"rendered": True, "designer": "claude", "kind": kind} | design,
    }
    db.execute(
        "INSERT INTO reels(id, status, recipe, cost_gbp, created_at, updated_at) "
        "VALUES (?, 'ready', ?, ?, ?, ?)",
        (reel_id, dumps(recipe), cost, begin.isoformat(), end.isoformat()),
    )
    for at, event, detail in (
        (begin + timedelta(seconds=30), "reel_step", {"stage": "Script and review", "seconds": 30}),
        (end, "made", {"status": "ready"}),
    ):
        db.execute(
            "INSERT INTO events(at, subject, kind, detail) VALUES (?, ?, ?, ?)",
            (at.isoformat(), reel_id, event, dumps(detail)),
        )
    return db.one("SELECT * FROM reels WHERE id = ?", (reel_id,))


def _charge(db, reel_id, purpose, model, status="ok"):
    db.execute(
        "INSERT INTO spend(at, month, provider, model, purpose, subject, status, cost_gbp) "
        "VALUES ('a', 'b', 'test', ?, ?, ?, ?, 0.001)",
        (model, purpose, reel_id, status),
    )


def _lines(db, row):
    return {line["label"]: line["value"] for line in history.made_with(db, row)["lines"]}


def test_estimates_follow_what_recent_reels_really_cost(factory):
    db = factory.db
    assert history.typical_cost(db, "animation") == history.START_COST_GBP["animation"]
    for i, cost in enumerate((0.09, 0.02, 0.03, 0.05, 0.04, 0.06)):
        _reel(db, f"REEL_000{i}", cost=cost)
    _reel(db, "REEL_0008", kind="text", cost=0.08)
    _reel(db, "REEL_0009", cost=0)  # a free stand-in reel says nothing about the price
    assert history.typical_cost(db, "animation") == 0.04  # the oldest of the six no longer counts
    assert history.typical_cost(db, "text") == 0.08
    assert estimate(db, factory.templates, [(None, 10)])["typical_gbp"] == 0.4


def test_reels_made_side_by_side_share_their_time(factory):
    db = factory.db
    assert history.minutes_each(db, "animation") is None
    _reel(db, "REEL_0001", start=0, minutes=12)
    _reel(db, "REEL_0002", start=0, minutes=18)
    assert history.minutes_each(db, "animation") == 9
    # A long gap between two reels is not time spent making them.
    _reel(db, "REEL_0003", start=600, minutes=24)
    assert history.minutes_each(db, "animation") == 14


def test_a_finer_drawing_is_timed_on_its_own(factory):
    db = factory.db
    _reel(db, "REEL_0001", start=0, minutes=6)
    levels = {x["id"]: x["minutes_each"] for x in history.levels(db)}
    assert levels["best"] == 6 + history.quality.LEVELS["best"]["extra_minutes"]
    _reel(db, "REEL_0002", start=60, minutes=11, quality="best")
    assert history.minutes_each(db, "animation") == 6
    assert {x["id"]: x["minutes_each"] for x in history.levels(db)}["best"] == 11


def test_a_mixed_batch_adds_up_to_the_time_it_took(factory):
    db = factory.db
    _reel(db, "REEL_0001", start=0, minutes=6)
    _reel(db, "REEL_0002", start=0, minutes=4, kind="text")
    each = {k: history.minutes_each(db, k) for k in ("animation", "text")}
    assert each == {"animation": 4, "text": 2}


def test_reels_from_before_the_app_got_faster_and_cheaper_do_not_count(factory):
    db = factory.db
    _reel(db, "REEL_0001", minutes=23, app=OLD, cost=0.09)
    _reel(db, "REEL_0002", minutes=14, start=60, app=None, cost=0.09)
    assert history.minutes_each(db, "animation") is None
    assert history.typical_cost(db, "animation") == history.START_COST_GBP["animation"]
    _reel(db, "REEL_0003", minutes=6, start=120, cost=0.04)
    assert history.minutes_each(db, "animation") == 6
    assert history.typical_cost(db, "animation") == 0.04


def test_template_reels_count_as_text_reels(factory):
    """They finish without the art director, so they record no kind and are never "designed"."""

    db = factory.db
    _reel(db, "REEL_0001", cost=0.07, minutes=13)
    deck = {"cards": {"screen": "notes"}, "kind": None}
    _reel(db, "REEL_0002", cost=0.01, minutes=1, start=60, **deck)
    _reel(db, "REEL_0003", cost=0.03, minutes=3, start=120, **deck, rendered=False)
    stills = {"why": "still-pictures template", "kind": None}
    _reel(db, "REEL_0004", cost=0.02, minutes=2, start=180, **stills, rendered=False)
    # The renderer broke: neither its price nor its time says anything about the next one.
    _reel(db, "REEL_0005", cost=0.09, minutes=50, start=240, **deck, fallback=True)
    assert history.typical_cost(db, "text") == 0.02
    assert history.minutes_each(db, "text") == 2
    assert history.typical_cost(db, "animation") == 0.07
    assert history.minutes_each(db, "animation") == 13


def test_a_template_reel_names_its_writer_and_its_look(factory):
    db = factory.db
    row = _reel(db, "REEL_0001", cards={"screen": "notes"}, kind=None)
    _charge(db, "REEL_0001", "template_copy", "claude-sonnet-5-5")
    lines = _lines(db, row)
    assert lines["Script"] == "Written by Claude Sonnet 5.5"
    assert lines["Look"] == "Notes app, from a template"
    row["recipe"]["design"] = {"cards": {"style": "cards"}}  # made before templates had looks
    assert _lines(db, row)["Look"] == "Poster cards, from a template"
    row["recipe"]["design"] = {"rendered": False, "why": "still-pictures template"}
    assert _lines(db, row)["Look"] == "Still pictures with words, from a template"


def test_a_reel_says_what_really_made_it(factory):
    db = factory.db
    row = _reel(
        db, "REEL_0001", app=None, still_scenes=[], pictures=[], style={"name": "riso lamplit wall"}
    )
    _charge(db, "REEL_0001", "plan_reel", "claude-sonnet-5-5")
    _charge(db, "REEL_0001", "rewrite_script", "claude-haiku-5-5", status="failed")
    _charge(db, "REEL_0001", "design_reel", "claude-haiku-5-5")
    row["recipe"]["narration"] = {"on": True, "lines": ["one", "", "two"]}
    assert _lines(db, row) == {
        "Script": "Written by Claude Sonnet 5.5",
        "Look": "Drawn from scratch by Claude Haiku 5.5 in the style “riso lamplit wall”",
        "Movement": "All 2 scenes have something drawn that moves",
        "Narrator": "Speaks 2 lines",
        "Pictures": "None bought",
    }
    assert history.made_with(db, row)["app_updated"] is None


def test_a_reel_owns_up_to_the_old_look_and_to_unused_pictures(factory):
    db = factory.db
    row = _reel(db, "REEL_0001", still_scenes=[1], pictures=[0], weaker="Claude was busy")
    row["recipe"]["beats"] = [
        {"parts": [{"asset_id": "A", "decision": "reuse"}]},
        {"parts": [{"asset_id": "B", "decision": "create"}]},
    ]
    lines = _lines(db, row)
    assert lines["Look"] == "Simpler built-in design, not the art director"
    assert lines["Movement"] == "1 of 2 scenes have nothing drawn that moves"
    assert lines["Narrator"] == "Nobody speaks"
    assert lines["Pictures"] == "1 new, 1 from the asset bank (1 not shown)"
    row["recipe"]["design"] = {"fallback": True}
    assert _lines(db, row)["Look"].startswith("Old classic layout")
    assert history.made_with(db, {"recipe": {"patterns": []}}) is None
