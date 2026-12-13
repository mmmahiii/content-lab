"""The monthly spend cap.

Every paid call asks :meth:`SpendGuard.authorize` first with its estimated cost. The guard
refuses when the network is paused or when the call would take this month's spend past the
cap, and records the refusal. After the call, :meth:`SpendGuard.record` writes the real cost
(from token counts or the image price). Costs are estimates in GBP; the providers' bills
are the source of truth.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from content_lab_factory.db import Database, dumps, now_iso

# USD per million tokens: (input, output, cache read, cache write). First-party list prices.
LLM_PRICES_USD: dict[str, tuple[float, float, float, float]] = {
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-fable-5-2": (8.00, 40.00, 0.20, 10.00),
}
# USD per generated image at about 1K resolution.
IMAGE_PRICES_USD: dict[str, float] = {
    "gemini-nano-banana-2.1": 0.0336,
    "gemini-nano-banana-3": 0.0336,
    "gemini-3.1-flash-lite-image": 0.0336,
    "gemini-3.1-flash-image": 0.067,
    "gemini-3-pro-image": 0.134,
    "gemini-2.5-flash-image": 0.039,
}
_FALLBACK_LLM = LLM_PRICES_USD["claude-opus-5-5"]
_FALLBACK_IMAGE_USD = 0.134


class SpendBlocked(RuntimeError):
    """A paid call was refused: paused, or over the monthly cap."""

    def __init__(self, message: str, *, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class SpendStatus:
    month: str
    spent_gbp: float
    cap_gbp: float
    paused: bool
    calls: int
    blocked_calls: int

    @property
    def remaining_gbp(self) -> float:
        return max(self.cap_gbp - self.spent_gbp, 0.0)

    def as_dict(self) -> dict[str, Any]:
        return {
            "month": self.month,
            "spent_gbp": round(self.spent_gbp, 4),
            "cap_gbp": round(self.cap_gbp, 2),
            "remaining_gbp": round(self.remaining_gbp, 4),
            "paused": self.paused,
            "calls": self.calls,
            "blocked_calls": self.blocked_calls,
            "used_pct": round(100 * self.spent_gbp / self.cap_gbp, 1) if self.cap_gbp else 100.0,
        }


def llm_cost_usd(
    model: str,
    *,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> float:
    price_in, price_out, price_read, price_write = LLM_PRICES_USD.get(model, _FALLBACK_LLM)
    return (
        input_tokens * price_in
        + output_tokens * price_out
        + cache_read_tokens * price_read
        + cache_write_tokens * price_write
    ) / 1_000_000


def image_cost_usd(model: str, count: int = 1) -> float:
    return IMAGE_PRICES_USD.get(model, _FALLBACK_IMAGE_USD) * count


class SpendGuard:
    def __init__(self, db: Database, *, usd_to_gbp: float, default_cap_gbp: float, tz: str):
        self.db = db
        self.usd_to_gbp = usd_to_gbp
        self.default_cap_gbp = default_cap_gbp
        self.tz = ZoneInfo(tz)
        # Estimates of paid calls that are running right now, so overlapping calls can't
        # all pass against the same remaining budget. Released by record() or release().
        self._lock = threading.Lock()
        self._reserved: dict[str, tuple[float, float]] = {}  # token -> (gbp, expires)

    RESERVATION_TTL_S = 15 * 60

    def reserved_gbp(self) -> float:
        now = time.monotonic()
        for token in [t for t, (_gbp, exp) in self._reserved.items() if exp < now]:
            self._reserved.pop(token, None)
        return sum(gbp for gbp, _exp in self._reserved.values())

    def would_allow(self, estimate_gbp: float) -> bool:
        """Whether a call of this estimate would pass right now (checks only, spends nothing)."""

        with self._lock:
            status = self.status()
            return (
                not status.paused
                and status.spent_gbp + self.reserved_gbp() + estimate_gbp <= status.cap_gbp
            )

    def release(self, reservation: str | None) -> None:
        if reservation:
            with self._lock:
                self._reserved.pop(reservation, None)

    def month(self, at: datetime | None = None) -> str:
        return (at or datetime.now(UTC)).astimezone(self.tz).strftime("%Y-%m")

    def to_gbp(self, usd: float) -> float:
        return usd * self.usd_to_gbp

    @property
    def cap_gbp(self) -> float:
        return float(self.db.get_setting("monthly_cap_gbp", self.default_cap_gbp))

    def set_cap(self, cap_gbp: float) -> None:
        if cap_gbp < 0:
            raise ValueError("cap must be zero or more")
        self.db.set_setting("monthly_cap_gbp", round(float(cap_gbp), 2))
        self.db.log_event("network", "cap_changed", {"cap_gbp": cap_gbp})

    @property
    def paused(self) -> bool:
        return bool(self.db.get_setting("network_paused", False))

    def set_paused(self, paused: bool) -> None:
        self.db.set_setting("network_paused", bool(paused))
        self.db.log_event("network", "paused" if paused else "resumed", {})

    def status(self, month: str | None = None) -> SpendStatus:
        month = month or self.month()
        row = self.db.one(
            "SELECT COALESCE(SUM(CASE WHEN status != 'blocked' THEN cost_gbp END), 0) AS spent,"
            " SUM(CASE WHEN status != 'blocked' THEN 1 ELSE 0 END) AS calls,"
            " SUM(CASE WHEN status = 'blocked' THEN 1 ELSE 0 END) AS blocked"
            " FROM spend WHERE month = ?",
            (month,),
        )
        assert row is not None
        return SpendStatus(
            month=month,
            spent_gbp=float(row["spent"] or 0),
            cap_gbp=self.cap_gbp,
            paused=self.paused,
            calls=int(row["calls"] or 0),
            blocked_calls=int(row["blocked"] or 0),
        )

    def authorize(
        self,
        *,
        provider: str,
        model: str | None,
        purpose: str,
        estimate_gbp: float,
        subject: str | None = None,
    ) -> str:
        """Reserve the estimate and return a reservation token, or raise
        :class:`SpendBlocked` (and log it) if this call must not run. Pass the token to
        :meth:`record` (or :meth:`release`) when the call ends."""

        with self._lock:
            status = self.status()
            reserved = self.reserved_gbp()
            reason: str | None = None
            if status.paused:
                reason = "paused"
                message = "Everything is paused from the control panel, so no paid calls run."
            elif status.spent_gbp + reserved + estimate_gbp > status.cap_gbp:
                reason = "cap"
                message = (
                    f"This month's £{status.cap_gbp:.2f} cap is reached "
                    f"(£{status.spent_gbp:.2f} spent"
                    + (f", £{reserved:.2f} in calls still running" if reserved else "")
                    + "), so paid calls are stopped until next month or until the cap is raised."
                )
            if reason is None:
                token = uuid.uuid4().hex
                self._reserved[token] = (estimate_gbp, time.monotonic() + self.RESERVATION_TTL_S)
                return token
        self._insert(
            provider=provider,
            model=model,
            purpose=purpose,
            cost_gbp=0.0,
            units={"estimate_gbp": round(estimate_gbp, 4), "reason": reason},
            subject=subject,
            status="blocked",
        )
        raise SpendBlocked(message, reason=reason)

    def record(
        self,
        *,
        provider: str,
        model: str | None,
        purpose: str,
        cost_usd: float,
        units: dict[str, Any] | None = None,
        subject: str | None = None,
        status: str = "ok",
        reservation: str | None = None,
    ) -> float:
        cost_gbp = self.to_gbp(cost_usd)
        with self._lock:
            self._reserved.pop(reservation or "", None)
            self._insert(
                provider=provider,
                model=model,
                purpose=purpose,
                cost_gbp=cost_gbp,
                units={**(units or {}), "cost_usd": round(cost_usd, 6)},
                subject=subject,
                status=status,
            )
        return cost_gbp

    def _insert(
        self,
        *,
        provider: str,
        model: str | None,
        purpose: str,
        cost_gbp: float,
        units: dict[str, Any],
        subject: str | None,
        status: str,
    ) -> None:
        self.db.execute(
            "INSERT INTO spend(at, month, provider, model, purpose, units, cost_gbp, subject,"
            " status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                now_iso(),
                self.month(),
                provider,
                model,
                purpose,
                dumps(units),
                round(cost_gbp, 6),
                subject,
                status,
            ),
        )

    def ledger(self, month: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        return self.db.all(
            "SELECT * FROM spend WHERE month = ? ORDER BY id DESC LIMIT ?",
            (month or self.month(), limit),
        )

    def by_purpose(self, month: str | None = None) -> list[dict[str, Any]]:
        return self.db.all(
            "SELECT purpose, COUNT(*) AS calls, ROUND(SUM(cost_gbp), 4) AS cost_gbp FROM spend"
            " WHERE month = ? AND status != 'blocked' GROUP BY purpose ORDER BY cost_gbp DESC",
            (month or self.month(),),
        )

    def spent_on(self, subject: str) -> float:
        value = self.db.scalar(
            "SELECT COALESCE(SUM(cost_gbp), 0) FROM spend WHERE subject = ? AND status != 'blocked'",
            (subject,),
        )
        return float(value or 0)
