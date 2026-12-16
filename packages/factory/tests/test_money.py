from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.billing import Billing, BillingError
from content_lab_factory.money import Money


def _spend(f, provider: str, usd: float, subject: str | None = None) -> None:
    f.spend.record(
        provider=provider, model=None, purpose="make_asset", cost_usd=usd, subject=subject
    )


def test_unknown_accounts_have_no_balance(factory):
    summary = Money(factory.db, factory.spend).summary()
    assert summary["total_left_gbp"] is None
    assert not summary["all_accounts_known"]
    # No OpenAI key yet: ChatGPT's tile stays hidden.
    assert {a["provider"] for a in summary["accounts"]} == {"anthropic", "gemini"}
    shown = Money(factory.db, factory.spend, Billing({"OPENAI_API_KEY": "x" * 30})).summary()
    assert {a["provider"] for a in shown["accounts"]} == {"anthropic", "openai", "gemini"}
    assert all(a["left_gbp"] is None for a in summary["accounts"])
    assert len(summary["daily"]) in (28, 29, 30, 31)


def test_balance_minus_tracked_spend(factory):
    money = Money(factory.db, factory.spend)
    _spend(factory, "gemini", 1.0)  # before the balance was typed in: not counted
    money.add(provider="gemini", kind="balance", amount=4, currency="GBP")
    money.add(provider="anthropic", kind="topup", amount=5, currency="USD")
    money.add(provider="openai", kind="balance", amount=2, currency="USD")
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
    assert summary["total_left_gbp"] == pytest.approx(
        gem["left_gbp"] + 3 * rate + 2 * rate, abs=1e-3
    )
    assert not summary["all_exact"]  # no admin keys: every number is an estimate
    assert all(a["accuracy"] == "estimate" for a in summary["accounts"])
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
            "/credits", json={"provider": "grok", "kind": "topup", "amount": 4, "currency": "GBP"}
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


# ---- exact spend from the provider's bill (admin keys) ---------------------------------


def _ins(factory, provider: str, at: str, gbp: float) -> None:
    factory.db.execute(
        "INSERT INTO spend(at, month, provider, model, purpose, units, cost_gbp, subject,"
        " status) VALUES (?, ?, ?, NULL, 'write', '{}', ?, NULL, 'ok')",
        (at, at[:7], provider, gbp),
    )


def _credit(factory, provider: str, at: str, amount: float, currency: str = "GBP") -> None:
    Money(factory.db, factory.spend)  # makes the credits table
    last = factory.db.scalar("SELECT COALESCE(MAX(id), 0) FROM spend")
    factory.db.execute(
        "INSERT INTO credits(at, provider, kind, amount, currency, spend_after)"
        " VALUES (?, ?, 'balance', ?, ?, ?)",
        (at, provider, amount, currency, int(last)),
    )


class FakeBill:
    """Stands in for the providers' cost report endpoints: no network, no cost."""

    def __init__(self, anthropic_cents=None, openai_usd=None, fail: str | None = None):
        self.anthropic_cents = anthropic_cents or {}
        self.openai_usd = openai_usd or {}
        self.fail = fail
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, url: str, headers: dict) -> dict:
        self.calls.append((url, headers))
        if self.fail:
            raise BillingError(self.fail)
        if "anthropic" in url:
            return {
                "data": [
                    {
                        "starting_at": f"{d}T00:00:00Z",
                        "ending_at": "x",
                        "results": [{"amount": str(c), "currency": "USD"}],
                    }
                    for d, c in self.anthropic_cents.items()
                ],
                "has_more": False,
                "next_page": None,
            }
        return {
            "object": "page",
            "data": [
                {
                    "object": "bucket",
                    "start_time": int(datetime.fromisoformat(f"{d}T00:00:00+00:00").timestamp()),
                    "end_time": 0,
                    "results": [{"amount": {"value": v, "currency": "usd"}}],
                }
                for d, v in self.openai_usd.items()
            ],
            "has_more": False,
            "next_page": None,
        }


@pytest.fixture(autouse=True)
def _fresh_bill_cache():
    Billing.forget()
    yield
    Billing.forget()


def test_admin_key_counts_outside_spending(factory):
    rate = factory.spend.usd_to_gbp
    # Balance typed at noon on the 10th. The app spent 10p before and 20p after that.
    _ins(factory, "anthropic", "2026-12-10T08:00:00+00:00", 0.10)
    _credit(factory, "anthropic", "2026-12-10T12:00:00+00:00", 10.0)
    _ins(factory, "anthropic", "2026-12-10T15:00:00+00:00", 0.20)
    _ins(factory, "anthropic", "2026-12-11T09:00:00+00:00", 0.50)
    _ins(factory, "anthropic", "2026-12-12T09:00:00+00:00", 0.30)  # today: not billed yet
    # The bill (all keys): $1.30 on the 10th, $3 on the 11th (Codex spent the rest).
    bill = FakeBill(anthropic_cents={"2026-12-10": 130, "2026-12-11": 300})
    money = Money(factory.db, factory.spend, Billing({"ANTHROPIC_ADMIN_KEY": "k" * 30}, bill))
    acct = money.account("anthropic", now=datetime(2026, 12, 12, 10, tzinfo=UTC))

    outside_first = (1.30 * rate - 0.30) * 0.5  # half the 10th was after typing
    expected = 0.20 + outside_first + 3.0 * rate + 0.30
    assert acct["accuracy"] == "exact"
    assert acct["exact_through"] == "2026-12-11"
    assert acct["spent_gbp"] == pytest.approx(expected, abs=1e-3)
    assert acct["left_gbp"] == pytest.approx(10 - expected, abs=1e-3)
    assert acct["outside_gbp"] == pytest.approx(outside_first + 3.0 * rate - 0.50, abs=1e-3)

    url, headers = bill.calls[0]
    assert url.startswith("https://api.anthropic.com/v1/organizations/cost_report?")
    assert "starting_at=2026-12-10T00%3A00%3A00Z" in url
    assert "ending_at=2026-12-12T00%3A00%3A00Z" in url
    assert headers["x-api-key"] == "k" * 30 and "anthropic-version" in headers

    # Cached: opening the panel again doesn't read the bill again.
    money.account("anthropic", now=datetime(2026, 12, 12, 10, tzinfo=UTC))
    assert len(bill.calls) == 1


def test_openai_bill_in_dollars(factory):
    rate = factory.spend.usd_to_gbp
    _credit(factory, "openai", "2026-12-10T00:00:00+00:00", 5.0, "USD")
    bill = FakeBill(openai_usd={"2026-12-10": 0.4, "2026-12-11": 0.6})
    money = Money(factory.db, factory.spend, Billing({"OPENAI_ADMIN_KEY": "s" * 30}, bill))
    acct = money.account("openai", now=datetime(2026, 12, 12, 1, tzinfo=UTC))
    assert acct["accuracy"] == "exact"
    assert acct["left"] == pytest.approx(4.0, abs=1e-3)  # $5 - $1, in the account's dollars
    assert acct["spent_gbp"] == pytest.approx(1.0 * rate, abs=1e-3)
    url, headers = bill.calls[0]
    assert url.startswith("https://api.openai.com/v1/organization/costs?")
    assert "bucket_width=1d" in url and "start_time=" in url
    assert headers["Authorization"] == "Bearer " + "s" * 30


def test_day_missing_from_the_bill_keeps_the_apps_record(factory):
    rate = factory.spend.usd_to_gbp
    _credit(factory, "anthropic", "2026-12-09T00:00:00+00:00", 10.0)
    _ins(factory, "anthropic", "2026-12-10T09:00:00+00:00", 0.40)
    _ins(factory, "anthropic", "2026-12-11T09:00:00+00:00", 2.00)  # yesterday: not billed yet
    # The 9th is billed, the 10th is billed but short (still arriving), the 11th is missing.
    bill = FakeBill(anthropic_cents={"2026-12-09": 100, "2026-12-10": 10})
    money = Money(factory.db, factory.spend, Billing({"ANTHROPIC_ADMIN_KEY": "k" * 30}, bill))
    acct = money.account("anthropic", now=datetime(2026, 12, 12, 10, tzinfo=UTC))
    assert acct["accuracy"] == "exact"
    assert acct["exact_through"] == "2026-12-09"
    assert acct["spent_gbp"] == pytest.approx(1.0 * rate + 0.40 + 2.00, abs=1e-3)

    # Nothing billed yet at all: not exact, and the app's own spending still counts.
    Billing.forget()
    empty = Money(factory.db, factory.spend, Billing({"ANTHROPIC_ADMIN_KEY": "k" * 30}, FakeBill()))
    acct = empty.account("anthropic", now=datetime(2026, 12, 12, 10, tzinfo=UTC))
    assert acct["accuracy"] == "waiting"
    assert acct["spent_gbp"] == pytest.approx(2.40, abs=1e-3)


def test_bill_failure_falls_back_to_estimate(factory):
    _credit(factory, "anthropic", "2026-12-10T12:00:00+00:00", 10.0)
    _ins(factory, "anthropic", "2026-12-11T09:00:00+00:00", 0.50)
    bill = FakeBill(fail="the admin key was refused")
    money = Money(factory.db, factory.spend, Billing({"ANTHROPIC_ADMIN_KEY": "k" * 30}, bill))
    acct = money.account("anthropic", now=datetime(2026, 12, 12, 10, tzinfo=UTC))
    assert acct["accuracy"] == "estimate"
    assert acct["billing_error"] == "the admin key was refused"
    assert acct["left_gbp"] == pytest.approx(9.5, abs=1e-3)


def test_balance_typed_today_waits_for_the_bill(factory):
    _credit(factory, "anthropic", "2026-12-12T08:00:00+00:00", 10.0)
    bill = FakeBill()
    money = Money(factory.db, factory.spend, Billing({"ANTHROPIC_ADMIN_KEY": "k" * 30}, bill))
    acct = money.account("anthropic", now=datetime(2026, 12, 12, 10, tzinfo=UTC))
    assert acct["accuracy"] == "waiting"
    assert bill.calls == []


def test_gemini_is_always_an_estimate(factory):
    money = Money(factory.db, factory.spend, Billing({"ANTHROPIC_ADMIN_KEY": "k" * 30}))
    money.add(provider="gemini", kind="balance", amount=4, currency="GBP")
    acct = money.account("gemini")
    assert acct["accuracy"] == "estimate"
    assert not acct["admin_key_possible"]


def test_admin_key_endpoints(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    client = TestClient(server.app)
    view = client.get("/money/admin-keys").json()
    assert set(view["keys"]) == {"anthropic", "openai"}
    assert view["openai_ready"] is False
    assert not view["keys"]["anthropic"]["set"]
    assert view["keys"]["anthropic"]["make_url"].startswith("https://platform.claude.com/")

    # A normal key in the admin slot is refused in plain words.
    r = client.put("/money/admin-keys", json={"anthropic_admin": "sk-ant-api03-" + "x" * 40})
    assert r.status_code == 422 and "admin" in r.json()["detail"]
    r = client.put("/money/admin-keys", json={"openai_admin": "sk-proj-" + "x" * 40})
    assert r.status_code == 422

    r = client.put("/money/admin-keys", json={"anthropic_admin": "sk-ant-admin01-" + "x" * 40})
    assert r.status_code == 200
    assert r.json()["keys"]["anthropic"]["set"]
    assert r.json()["keys"]["anthropic"]["hint"] == "…xxxx"
    # Saved keys never come back in full, and the normal Settings keys are untouched.
    assert "sk-ant-admin01" not in client.get("/money/admin-keys").text
    assert client.put("/money/admin-keys", json={"anthropic_admin": ""}).status_code == 200
    assert not client.get("/money/admin-keys").json()["keys"]["anthropic"]["set"]


def test_check_reads_yesterday(monkeypatch):
    bill = FakeBill(anthropic_cents={"2026-12-11": 250})
    out = Billing({"ANTHROPIC_ADMIN_KEY": "k" * 30}, bill).check(
        "anthropic", today=datetime(2026, 12, 12).date()
    )
    assert out["ok"] and "$2.50" in out["message"]
    assert Billing({}, bill).check("openai")["ok"] is False
