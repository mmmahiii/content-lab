"""Money left on each AI account, and the month's spend over time.

Neither Anthropic nor Google lets an ordinary API key read the account's prepaid balance:
Anthropic shows credits only in its Console, and Google shows Gemini prepay credits only
in AI Studio / Cloud Billing. So the person types in what their console shows (once), and
adds each later top-up. From then on the factory knows every paid call it makes, so:

    money left = balance typed in + top-ups since − tracked spend since

Without more, that is an estimate: calls made outside Content Lab (Codex, scripts) with the
same account are not seen. So for Claude and OpenAI the person can also paste an optional
*admin* key: then the provider's own daily cost report (see ``billing.py``) replaces the
app's guess for every finished day, which counts all spending on the account, whoever made
it. Today's spending still comes from the app's own record until the provider's bill shows
the day (it does once the UTC day ends). Gemini has no simple equivalent, so it stays an
estimate and the person can type a fresh balance at any time to re-sync.
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any

from content_lab_factory.billing import ADMIN_KEYS, Billing
from content_lab_factory.db import Database, now_iso
from content_lab_factory.spend import SpendGuard

PROVIDERS: dict[str, dict[str, str]] = {
    "anthropic": {
        "label": "Claude",
        "role": "writes plans and scripts",
        "console": "https://console.anthropic.com/settings/billing",
        "default_currency": "USD",
    },
    "openai": {
        "label": "ChatGPT",
        "role": "writes when ChatGPT is chosen",
        "console": "https://platform.openai.com/settings/organization/billing/overview",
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
  provider TEXT NOT NULL,               -- anthropic | openai | gemini
  kind TEXT NOT NULL,                   -- balance (what the console shows now) | topup
  amount REAL NOT NULL,
  currency TEXT NOT NULL,               -- GBP | USD
  spend_after INTEGER NOT NULL DEFAULT 0 -- spend rows with a higher id came after this
);
CREATE INDEX IF NOT EXISTS credits_provider ON credits(provider, at);
"""


class Money:
    def __init__(self, db: Database, spend: SpendGuard, billing: Billing | None = None) -> None:
        self.db = db
        self.spend = spend
        self.billing = billing or Billing()
        for statement in SCHEMA.split(";"):
            if statement.strip():
                db.execute(statement)

    def shown_providers(self) -> list[str]:
        """The accounts to show. ChatGPT appears once an OpenAI key is added (or it already
        has a balance or spending), so a person without one isn't asked for its balance."""

        out = []
        for provider in PROVIDERS:
            if provider == "openai" and not (
                self.billing.env.get("OPENAI_API_KEY")
                or self.entries(provider)
                or self.db.scalar("SELECT 1 FROM spend WHERE provider = 'openai' LIMIT 1")
            ):
                continue
            out.append(provider)
        return out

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

    def _app_spend_by_day(self, provider: str, after_id: int | None, day_from: str) -> dict:
        """The app's own tracked spend (GBP) per UTC day, from ``day_from`` on."""

        sql = (
            "SELECT at, cost_gbp FROM spend WHERE provider = ? AND status != 'blocked' AND at >= ?"
        )
        args: list[Any] = [provider, day_from]
        if after_id is not None:
            sql += " AND id > ?"
            args.append(after_id)
        out: dict[str, float] = defaultdict(float)
        for row in self.db.all(sql, tuple(args)):
            at = datetime.fromisoformat(row["at"])
            if at.tzinfo is None:
                at = at.replace(tzinfo=UTC)
            out[at.astimezone(UTC).date().isoformat()] += float(row["cost_gbp"] or 0)
        return out

    def _spent(self, provider: str, start: dict[str, Any], now: datetime) -> dict[str, Any]:
        """Spend since ``start`` (the entry that began the count), and how sure we are.

        With an admin key the provider's bill gives every finished UTC day exactly (all
        keys, all tools). The day the balance was typed in is split by time: the share of
        that day's outside spending after the moment of typing is counted. Today comes
        from the app's own record until the bill shows it.
        """

        after_id = int(start["spend_after"])
        tracked = self._spent_since(provider, after_id)
        has_admin = provider in ADMIN_KEYS
        base: dict[str, Any] = {
            "spent_gbp": tracked,
            "accuracy": "estimate",
            "outside_gbp": None,
            "exact_through": None,
            "billing_checked_at": None,
            "billing_error": None,
            "admin_key": has_admin and self.billing.has_key(provider),
            "admin_key_possible": has_admin,
        }
        if not base["admin_key"]:
            return base

        typed_at = datetime.fromisoformat(start["at"])
        if typed_at.tzinfo is None:
            typed_at = typed_at.replace(tzinfo=UTC)
        typed_at = typed_at.astimezone(UTC)
        first_day = typed_at.date()
        today = now.astimezone(UTC).date()
        if first_day >= today:
            # Nothing finished yet since the balance was typed: the bill has no days to add.
            return {**base, "accuracy": "waiting"}

        report = self.billing.daily_usd(provider, first_day, today)
        if not report["ok"]:
            return {**base, "billing_error": report["error"]}

        bill = {d: self.spend.usd_to_gbp * usd for d, usd in report["days"].items()}
        mine_after = self._app_spend_by_day(provider, after_id, first_day.isoformat())
        mine_all_first = self._app_spend_by_day(provider, None, first_day.isoformat()).get(
            first_day.isoformat(), 0.0
        )

        # A day the bill doesn't show yet, or shows less than the app itself spent, hasn't
        # fully arrived (providers can lag). For those, keep the app's own record, and
        # only call the figure exact up to the last day before the first such gap.
        def arrived(iso: str, mine: float) -> bool:
            return iso in bill and bill[iso] + 1e-9 >= mine

        # The first day: the app's own calls after typing, plus the outside share after it.
        first = first_day.isoformat()
        midnight = datetime(first_day.year, first_day.month, first_day.day, tzinfo=UTC)
        after_share = 1 - (typed_at - midnight).total_seconds() / 86400
        spent = mine_after.get(first, 0.0)
        outside = 0.0
        exact_through: str | None = None
        complete = arrived(first, mine_all_first)
        if complete:
            outside = (bill[first] - mine_all_first) * after_share
            spent += outside
            exact_through = first

        day = first_day + timedelta(days=1)
        while day < today:
            iso = day.isoformat()
            mine = mine_after.get(iso, 0.0)
            if arrived(iso, mine):
                spent += bill[iso]
                outside += bill[iso] - mine
                if complete:
                    exact_through = iso
            else:
                spent += mine
                complete = False
            day += timedelta(days=1)
        spent += mine_after.get(today.isoformat(), 0.0)  # today: the app's own record

        if exact_through is None:
            return {**base, "accuracy": "waiting"}
        return {
            **base,
            "spent_gbp": spent,
            "accuracy": "exact",
            "outside_gbp": round(outside, 4),
            "exact_through": exact_through,
            "billing_checked_at": report.get("checked_at"),
        }

    def account(self, provider: str, *, now: datetime | None = None) -> dict[str, Any]:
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
            "admin_key_possible": provider in ADMIN_KEYS,
            "admin_key": provider in ADMIN_KEYS and self.billing.has_key(provider),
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
                "accuracy": None,
                "outside_gbp": None,
                "exact_through": None,
                "billing_checked_at": None,
                "billing_error": None,
            }
        # The latest typed balance resets the count; with none, count from the first top-up.
        start = 0
        for i, entry in enumerate(entries):
            if entry["kind"] == "balance":
                start = i
        counted = entries[start:]
        loaded = sum(self.to_gbp(e["amount"], e["currency"]) for e in counted)
        detail = self._spent(provider, counted[0], now or datetime.now(UTC))
        spent = detail.pop("spent_gbp")
        left = loaded - spent
        return {
            **out,
            **detail,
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

        accounts = [self.account(p, now=now) for p in self.shown_providers()]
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
            "all_exact": bool(known) and all(a["accuracy"] == "exact" for a in known),
            "usd_to_gbp": self.spend.usd_to_gbp,
            "daily": daily,
        }
