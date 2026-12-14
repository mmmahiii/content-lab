"""Money left on each AI account, and the month's spend over time.

Neither Anthropic nor Google lets an ordinary API key read the account's prepaid balance:
Anthropic shows credits only in its Console, and Google shows Gemini prepay credits only
in AI Studio / Cloud Billing. So the person types in what their console shows (once), and
adds each later top-up. From then on the factory knows every paid call it makes, so:

    money left = balance typed in + top-ups since − tracked spend since

That is an estimate. Calls made outside Content Lab with the same key are not seen, so the
person can type a fresh balance at any time to re-sync.
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any

from content_lab_factory.db import Database, now_iso
from content_lab_factory.spend import SpendGuard

PROVIDERS: dict[str, dict[str, str]] = {
    "anthropic": {
        "label": "Claude",
        "role": "writes plans and scripts",
        "console": "https://console.anthropic.com/settings/billing",
        "default_currency": "USD",
    },
    "gemini": {
        "label": "Gemini",
        "role": "makes pictures",
        "console": "https://aistudio.google.com/billing",
        "default_currency": "GBP",
    },
}
CURRENCIES = ("GBP", "USD")
KINDS = ("balance", "topup")

SCHEMA = """
CREATE TABLE IF NOT EXISTS credits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL,
  provider TEXT NOT NULL,               -- anthropic | gemini
  kind TEXT NOT NULL,                   -- balance (what the console shows now) | topup
  amount REAL NOT NULL,
  currency TEXT NOT NULL,               -- GBP | USD
  spend_after INTEGER NOT NULL DEFAULT 0 -- spend rows with a higher id came after this
);
CREATE INDEX IF NOT EXISTS credits_provider ON credits(provider, at);
"""


class Money:
    def __init__(self, db: Database, spend: SpendGuard) -> None:
        self.db = db
        self.spend = spend
        for statement in SCHEMA.split(";"):
            if statement.strip():
                db.execute(statement)

    # ---- currency -------------------------------------------------------------------

    def to_gbp(self, amount: float, currency: str) -> float:
        return amount * self.spend.usd_to_gbp if currency == "USD" else amount

    def from_gbp(self, gbp: float, currency: str) -> float:
        return gbp / self.spend.usd_to_gbp if currency == "USD" else gbp

    # ---- entries --------------------------------------------------------------------

    def add(self, *, provider: str, kind: str, amount: float, currency: str) -> dict[str, Any]:
        if provider not in PROVIDERS:
            raise ValueError("unknown account")
        if kind not in KINDS:
            raise ValueError("kind must be balance or topup")
        if currency not in CURRENCIES:
            raise ValueError("currency must be GBP or USD")
        if amount < 0 or (kind == "topup" and amount == 0):
            raise ValueError("enter an amount above zero")
        with self.db.tx() as conn:
            last = conn.execute("SELECT COALESCE(MAX(id), 0) FROM spend").fetchone()[0]
            conn.execute(
                "INSERT INTO credits(at, provider, kind, amount, currency, spend_after)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (now_iso(), provider, kind, round(float(amount), 4), currency, int(last)),
            )
        self.db.log_event(
            "network",
            "balance_set" if kind == "balance" else "topped_up",
            {"provider": provider, "amount": amount, "currency": currency},
        )
        return self.account(provider)

    def remove(self, entry_id: int) -> None:
        row = self.db.one("SELECT id FROM credits WHERE id = ?", (entry_id,))
        if row is None:
            raise KeyError(entry_id)
        self.db.execute("DELETE FROM credits WHERE id = ?", (entry_id,))

    def entries(self, provider: str) -> list[dict[str, Any]]:
        return self.db.all("SELECT * FROM credits WHERE provider = ? ORDER BY at, id", (provider,))

    # ---- balances -------------------------------------------------------------------

    def _spent_since(self, provider: str, after_id: int) -> float:
        value = self.db.scalar(
            "SELECT COALESCE(SUM(cost_gbp), 0) FROM spend"
            " WHERE provider = ? AND status != 'blocked' AND id > ?",
            (provider, after_id),
        )
        return float(value or 0)

    def account(self, provider: str) -> dict[str, Any]:
        meta = PROVIDERS[provider]
        entries = self.entries(provider)
        out: dict[str, Any] = {
            "provider": provider,
            "label": meta["label"],
            "role": meta["role"],
            "console": meta["console"],
            "known": bool(entries),
            "currency": entries[-1]["currency"] if entries else meta["default_currency"],
            "entries": entries,
        }
        if not entries:
            return {
                **out,
                "loaded_gbp": 0.0,
                "spent_gbp": 0.0,
                "left_gbp": None,
                "left": None,
                "loaded": 0.0,
                "spent": 0.0,
                "as_of": None,
            }
        # The latest typed balance resets the count; with none, count from the first top-up.
        start = 0
        for i, entry in enumerate(entries):
            if entry["kind"] == "balance":
                start = i
        counted = entries[start:]
        loaded = sum(self.to_gbp(e["amount"], e["currency"]) for e in counted)
        spent = self._spent_since(provider, int(counted[0]["spend_after"]))
        left = loaded - spent
        return {
            **out,
            "loaded_gbp": round(loaded, 4),
            "spent_gbp": round(spent, 4),
            "left_gbp": round(left, 4),
            "left": round(self.from_gbp(left, out["currency"]), 4),
            "loaded": round(self.from_gbp(loaded, out["currency"]), 4),
            "spent": round(self.from_gbp(spent, out["currency"]), 4),
            "as_of": counted[0]["at"],
        }

    # ---- the month in a chart -------------------------------------------------------

    def daily(self, month: str) -> list[dict[str, Any]]:
        """One row per day of ``month`` (local time): each account's spend that day."""

        tz = self.spend.tz
        year, mon = (int(p) for p in month.split("-"))
        days = calendar.monthrange(year, mon)[1]
        per_day: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        rows = self.db.all(
            "SELECT at, provider, cost_gbp, subject FROM spend"
            " WHERE month = ? AND status != 'blocked'",
            (month,),
        )
        for row in rows:
            at = datetime.fromisoformat(row["at"])
            if at.tzinfo is None:
                at = at.replace(tzinfo=UTC)
            day = at.astimezone(tz).day
            key = row["provider"] if row["provider"] in PROVIDERS else "other"
            per_day[day][key] += float(row["cost_gbp"] or 0)
        return [
            {
                "day": d,
                "date": date(year, mon, d).isoformat(),
                **{p: round(per_day[d].get(p, 0.0), 4) for p in (*PROVIDERS, "other")},
            }
            for d in range(1, days + 1)
        ]

    def _first_running_day(self, month: str) -> int | None:
        """Local day of the month's first spend that isn't one-time setup."""

        row = self.db.one(
            "SELECT at FROM spend WHERE month = ? AND status != 'blocked' AND cost_gbp > 0"
            " AND (subject IS NULL OR subject NOT LIKE 'SETUP:%') ORDER BY at, id LIMIT 1",
            (month,),
        )
        if row is None:
            return None
        at = datetime.fromisoformat(row["at"])
        if at.tzinfo is None:
            at = at.replace(tzinfo=UTC)
        return at.astimezone(self.spend.tz).day

    def summary(self, month: str | None = None, *, now: datetime | None = None) -> dict[str, Any]:
        tz = self.spend.tz
        now_local = (now or datetime.now(UTC)).astimezone(tz)
        month = month or self.spend.month(now)
        status = self.spend.status(month)
        daily = self.daily(month)
        days_in_month = len(daily)
        current = month == now_local.strftime("%Y-%m")
        today = now_local.day if current else days_in_month

        # Pace: average a day since the first spend this month (so a mid-month start
        # isn't diluted by empty days before it). The one-time setup is left out of the
        # pace: it doesn't repeat.
        setup = status.setup_gbp
        first_day = self._first_running_day(month)
        pace = 0.0
        if first_day is not None and today >= first_day:
            running = max(status.spent_gbp - setup, 0.0)
            pace = running / (today - first_day + 1)
        forecast = status.spent_gbp + (pace * (days_in_month - today) if current else 0.0)

        accounts = [self.account(p) for p in PROVIDERS]
        known = [a for a in accounts if a["known"]]
        total_left = round(sum(a["left_gbp"] for a in known), 4) if known else None
        runs_out = None
        if total_left is not None and pace > 0 and current:
            days_left = max(total_left, 0.0) / pace
            if days_left < 3650:
                runs_out = (now_local.date() + timedelta(days=int(days_left))).isoformat()

        return {
            "month": month,
            "today": today,
            "days_in_month": days_in_month,
            "is_current_month": current,
            "cap_gbp": round(status.cap_gbp, 2),
            "spent_gbp": round(status.spent_gbp, 4),
            "setup_gbp": round(setup, 4),
            "reels_gbp": round(max(status.spent_gbp - setup, 0.0), 4),
            "reels_made": status.reels_made,
            "avg_reel_gbp": round(status.avg_reel_gbp, 4),
            "reel_cap_gbp": round(status.reel_cap_gbp, 4),
            "pace_gbp_per_day": round(pace, 4),
            "forecast_gbp": round(forecast, 4),
            "accounts": accounts,
            "total_left_gbp": total_left,
            "all_accounts_known": len(known) == len(accounts),
            "runs_out_on": runs_out,
            "usd_to_gbp": self.spend.usd_to_gbp,
            "daily": daily,
        }
