from __future__ import annotations

import pytest

from content_lab_factory.spend import SpendBlocked, image_cost_usd, llm_cost_usd


def test_llm_and_image_prices():
    assert llm_cost_usd("claude-opus-5-5", input_tokens=1_000_000) == pytest.approx(4.0)
    assert llm_cost_usd("claude-opus-5-5", output_tokens=1_000_000) == pytest.approx(20.0)
    assert image_cost_usd("gemini-nano-banana-2.1", 2) == pytest.approx(0.0672)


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
