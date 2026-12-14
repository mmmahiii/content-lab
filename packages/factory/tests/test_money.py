from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.money import Money


def _spend(f, provider: str, usd: float, subject: str | None = None) -> None:
    f.spend.record(
        provider=provider, model=None, purpose="make_asset", cost_usd=usd, subject=subject
    )


def test_unknown_accounts_have_no_balance(factory):
    summary = Money(factory.db, factory.spend).summary()
    assert summary["total_left_gbp"] is None
    assert not summary["all_accounts_known"]
    assert {a["provider"] for a in summary["accounts"]} == {"anthropic", "gemini"}
    assert all(a["left_gbp"] is None for a in summary["accounts"])
    assert len(summary["daily"]) in (28, 29, 30, 31)


def test_balance_minus_tracked_spend(factory):
    money = Money(factory.db, factory.spend)
    _spend(factory, "gemini", 1.0)  # before the balance was typed in: not counted
    money.add(provider="gemini", kind="balance", amount=4, currency="GBP")
    money.add(provider="anthropic", kind="topup", amount=5, currency="USD")
    _spend(factory, "gemini", 0.5)
    _spend(factory, "anthropic", 1.0)
    rate = factory.spend.usd_to_gbp

    gem = money.account("gemini")
    assert gem["left_gbp"] == pytest.approx(4 - 0.5 * rate, abs=1e-3)
    claude = money.account("anthropic")
    assert claude["currency"] == "USD"
    assert claude["left"] == pytest.approx(4.0, abs=1e-3)  # $5 - $1

    money.add(provider="anthropic", kind="topup", amount=10, currency="USD")
    assert money.account("anthropic")["left"] == pytest.approx(14.0, abs=1e-3)
    # A fresh balance from the console resets the count.
    money.add(provider="anthropic", kind="balance", amount=3, currency="USD")
    assert money.account("anthropic")["left"] == pytest.approx(3.0, abs=1e-3)

    summary = money.summary()
    assert summary["all_accounts_known"]
    assert summary["total_left_gbp"] == pytest.approx(gem["left_gbp"] + 3 * rate, abs=1e-3)
    today = summary["daily"][summary["today"] - 1]
    assert today["gemini"] > 0 and today["anthropic"] > 0
    assert summary["forecast_gbp"] >= summary["spent_gbp"]


def test_setup_is_left_out_of_the_pace(factory):
    money = Money(factory.db, factory.spend)
    _spend(factory, "gemini", 1.0, subject="SETUP:PAGE_0001")
    summary = money.summary()
    assert summary["setup_gbp"] > 0
    assert summary["pace_gbp_per_day"] == 0
    assert summary["forecast_gbp"] == pytest.approx(summary["spent_gbp"])


def test_past_month_has_no_forecast_growth(factory):
    money = Money(factory.db, factory.spend)
    summary = money.summary("2020-02", now=datetime(2026, 12, 14, tzinfo=UTC))
    assert not summary["is_current_month"]
    assert summary["days_in_month"] == 29
    assert summary["forecast_gbp"] == 0


def test_money_endpoints(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    client = TestClient(server.app)
    r = client.post(
        "/credits", json={"provider": "gemini", "kind": "balance", "amount": 4, "currency": "GBP"}
    )
    assert r.status_code == 200
    assert r.json()["left_gbp"] == 4
    assert (
        client.post(
            "/credits", json={"provider": "openai", "kind": "topup", "amount": 4, "currency": "GBP"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/credits", json={"provider": "gemini", "kind": "topup", "amount": 0, "currency": "GBP"}
        ).status_code
        == 400
    )
    body = client.get("/money").json()
    gem = next(a for a in body["accounts"] if a["provider"] == "gemini")
    entry = gem["entries"][0]["id"]
    assert client.delete(f"/credits/{entry}").status_code == 200
    assert client.delete(f"/credits/{entry}").status_code == 404
    assert client.get("/money").json()["total_left_gbp"] is None


def test_account_amounts_in_own_currency(factory):
    money = Money(factory.db, factory.spend)
    money.add(provider="anthropic", kind="balance", amount=5, currency="USD")
    _spend(factory, "anthropic", 0.25)
    acct = money.account("anthropic")
    assert acct["loaded"] == pytest.approx(5.0)
    assert acct["spent"] == pytest.approx(0.25, abs=1e-3)


def test_pace_starts_at_first_non_setup_spend(factory):
    money = Money(factory.db, factory.spend)

    def ins(day: int, gbp: float, subject: str | None) -> None:
        factory.db.execute(
            "INSERT INTO spend(at, month, provider, model, purpose, units, cost_gbp, subject,"
            " status) VALUES (?, '2026-12', 'gemini', NULL, 'make_asset', '{}', ?, ?, 'ok')",
            (f"2026-12-{day:02d}T12:00:00+00:00", gbp, subject),
        )

    ins(1, 5.0, "SETUP:PAGE_0001")
    ins(14, 1.0, None)
    summary = money.summary(now=datetime(2026, 12, 14, 18, tzinfo=UTC))
    assert summary["pace_gbp_per_day"] == pytest.approx(1.0)
