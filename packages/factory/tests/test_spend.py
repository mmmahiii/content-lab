from __future__ import annotations

import pytest

from content_lab_factory.spend import SpendBlocked, image_cost_usd, llm_cost_usd


def test_llm_and_image_prices():
    assert llm_cost_usd("claude-opus-5-5", input_tokens=1_000_000) == pytest.approx(4.0)
    assert llm_cost_usd("claude-opus-5-5", output_tokens=1_000_000) == pytest.approx(20.0)
    assert image_cost_usd(
        "gemini-nano-banana-2.1", 2, input_tokens=0, thought_tokens=0
    ) == pytest.approx(0.0672)


def test_cap_blocks_and_logs(factory):
    guard = factory.spend
    guard.set_cap(1.0)
    guard.record(provider="x", model="m", purpose="test", cost_usd=1.0)  # £0.79
    guard.authorize(provider="x", model="m", purpose="test", estimate_gbp=0.2)
    with pytest.raises(SpendBlocked) as exc:
        guard.authorize(provider="x", model="m", purpose="test", estimate_gbp=0.25)
    assert exc.value.reason == "cap"
    status = guard.status()
    assert status.spent_gbp == pytest.approx(0.79)
    assert status.blocked_calls == 1
    assert status.calls == 1


def test_pause_blocks_everything(factory):
    factory.spend.set_paused(True)
    with pytest.raises(SpendBlocked) as exc:
        factory.spend.authorize(provider="x", model=None, purpose="t", estimate_gbp=0.0)
    assert exc.value.reason == "paused"
    factory.spend.set_paused(False)
    factory.spend.authorize(provider="x", model=None, purpose="t", estimate_gbp=0.0)


def test_spend_by_subject(factory):
    factory.spend.record(provider="x", model="m", purpose="a", cost_usd=1, subject="REEL_0001")
    factory.spend.record(provider="x", model="m", purpose="b", cost_usd=1, subject="REEL_0001")
    assert factory.spend.spent_on("REEL_0001") == pytest.approx(1.58)


def test_overlapping_calls_reserve_their_estimate(factory):
    from content_lab_factory.spend import SpendBlocked

    spend = factory.spend
    spend.set_cap(1.0)
    first = spend.authorize(provider="x", model="m", purpose="p", estimate_gbp=0.75)
    with pytest.raises(SpendBlocked):  # the first call is still running
        spend.authorize(provider="x", model="m", purpose="p", estimate_gbp=0.75)
    assert not spend.would_allow(0.75)
    spend.record(provider="x", model="m", purpose="p", cost_usd=0.0, reservation=first)
    second = spend.authorize(provider="x", model="m", purpose="p", estimate_gbp=0.75)
    spend.release(second)
    assert spend.would_allow(0.75) and spend.reserved_gbp() == 0


def test_per_reel_limit(factory):
    guard = factory.spend
    assert guard.reel_cap_gbp == pytest.approx(0.10)
    guard.record(provider="x", model="m", purpose="a", cost_usd=0.1, subject="REEL_0009")  # 7.9p
    with pytest.raises(SpendBlocked) as exc:
        guard.authorize(
            provider="x", model="m", purpose="b", estimate_gbp=0.03, subject="REEL_0009"
        )
    assert exc.value.reason == "reel_cap" and "10.0p" in str(exc.value)
    assert not guard.would_allow(0.03, subject="REEL_0009")
    # Other reels, and work that isn't a reel (like reading a page), aren't affected.
    guard.release(
        guard.authorize(
            provider="x", model="m", purpose="b", estimate_gbp=0.03, subject="REEL_0010"
        )
    )
    guard.release(
        guard.authorize(provider="x", model="m", purpose="b", estimate_gbp=0.5, subject="PAGE_0001")
    )
    guard.set_reel_cap(0.2)
    guard.release(
        guard.authorize(
            provider="x", model="m", purpose="b", estimate_gbp=0.03, subject="REEL_0009"
        )
    )


def test_worst_case_reel_with_real_prices_fits_10p():
    # Plan call reserved at its worst case (3,500 tokens in, 3,000 out on Opus 5.5) plus
    # one new picture; the line only makes a second when the plan came in cheaper.
    plan = llm_cost_usd("claude-opus-5-5", input_tokens=3500, output_tokens=3000) * 0.79
    picture = image_cost_usd("gemini-nano-banana-2.1") * 0.79
    assert plan + picture <= 0.10


def test_only_informative_reels_have_the_higher_limit(factory):
    guard = factory.spend
    told = {"kind": "animation", "telling": "informative"}
    briefs = {
        "REEL_0001": told,
        "REEL_0002": told | {"quality": "better"},
        "REEL_0003": told | {"telling": "neon"},
        "REEL_0004": told | {"telling": "acted"},
        "REEL_0005": told | {"reel_style": "copy-1"},
        "REEL_0006": told | {"quality": "modelled"},
        "REEL_0007": {"kind": "text"},
    }
    for reel, brief in briefs.items():
        factory.db.set_setting(f"reel_brief:{reel}", brief)
    limits = {reel: guard.reel_left_gbp(reel) for reel in [*briefs, "REEL_0008"]}
    assert [r for r, left in limits.items() if left == pytest.approx(0.16)] == [
        "REEL_0001",
        "REEL_0002",
    ]
    assert sum(left == pytest.approx(0.10) for left in limits.values()) == 6
    with pytest.raises(SpendBlocked, match="16.0p per-reel limit"):
        guard.authorize(
            provider="x", model="m", purpose="b", estimate_gbp=0.17, subject="REEL_0001"
        )
    guard.set_informative_cap(0.12)
    assert guard.reel_left_gbp("REEL_0001") == pytest.approx(0.12)
    assert guard.reel_left_gbp("REEL_0003") == pytest.approx(0.10)


def test_the_voice_costs_what_google_charges():
    from datetime import UTC, datetime

    from content_lab_factory.providers import voice

    now, after = datetime(2026, 12, 31, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC)
    assert voice.prices("gemini-3.8-flash-tts", now) == (0.5, 9.0)
    assert voice.prices("gemini-3.8-flash-tts", after) == (1.0, 18.0)
    assert voice.prices("gemini-3.8-flash-lite-tts", now) == (0.5, 6.0)
    # One we have no price for is counted at the dearest.
    assert voice.prices("gemini-9-tts", now) == (1.0, 20.0)


def test_what_is_set_aside_for_a_line_covers_whichever_voice_speaks_it():
    """The backups aren't all cheaper: with the newest voice full, the oldest costs twice as much."""

    from content_lab_factory.providers import voice

    line = "Nobody ever checks the bill, and that is how it gets you."
    assert voice.estimate_usd(line) == max(voice.estimate_usd(line, m) for m in voice.MODELS)
