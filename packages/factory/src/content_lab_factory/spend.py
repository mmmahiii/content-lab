"""The monthly spend cap.

Every paid call asks :meth:`SpendGuard.authorize` first with its estimated cost. The guard
refuses when the network is paused or when the call would take this month's spend past the
cap, and records the refusal. After the call, :meth:`SpendGuard.record` writes the real cost
(from token counts or the image price). Costs are estimates in GBP; the providers' bills
are the source of truth.
"""

from __future__ import annotations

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
    # ChatGPT at the same price as Claude Haiku 5.5 (developers.openai.com, Dec 2026).
    "gpt-6-luna": (0.10, 0.50, 0.01, 0.125),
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
# USD per million tokens for what image models read and think: (input, thinking/text out).
IMAGE_TOKEN_PRICES_USD: dict[str, tuple[float, float]] = {
    "gemini-nano-banana-2.1": (1.50, 7.50),
    "gemini-nano-banana-3": (1.50, 7.50),
    "gemini-3.1-flash-lite-image": (0.25, 1.50),
    "gemini-3.1-flash-image": (0.50, 3.00),
}
_FALLBACK_IMAGE_TOKENS = (2.00, 12.00)
PROMPT_TOKENS = 600
REFERENCE_IMAGE_TOKENS = 1300  # a 1K reference picture read in
THINKING_ALLOWANCE_TOKENS = 1000
_FALLBACK_LLM = LLM_PRICES_USD["claude-opus-5-5"]
_FALLBACK_IMAGE_USD = 0.134


# Mahi, 2026-12-24: the AI-filmed 3D level may go over the per-reel limit, that level only. It has
# this limit of its own, which nothing else may use, so a reel that goes wrong can't run away. The
# rest of a filmed reel (script, voice, design) keeps the usual limit; the month's cap and the
# pause button count for all of it.
FILM_PURPOSE = "film_reel"
FILM_CAP_GBP = 2.00

# A strong model can plan an animation reel's scenes, but its plan (about 5p) rarely fits in what
# the script and the voice leave of the per-reel limit. Off until it is switched on in the control
# panel; then that one job is paid from this separate allowance and nothing else may use it.
SCENES_PURPOSE = "design_reel"
SCENES_MODEL = "claude-sonnet-5-5"
SCENES_CAP_GBP = 0.08

# Mahi, 30 December 2026: a narrated Informative reel may cost up to 16p, every other kind stays at the
# usual limit ("thats not sustainable long term", so it is a ceiling to bring down, not a target).
INFORMATIVE_CAP_GBP = 0.16

#: The most a person can add at a time so that a stopped or weak reel gets another go at its pictures.
MORE_GBP = 0.03
#: The same for a reel that stopped at a line of its script, before its voice and pictures were paid for.
FINISH_GBP = 0.05


def is_informative(brief: dict[str, Any] | None) -> bool:
    """The usual narrated reel: not glowing lines, a style copied from a reel, or a 3D level."""

    from content_lab_factory.reels import quality

    brief = brief or {}
    return (
        brief.get("kind") == "animation"
        and brief.get("telling") == "informative"
        and not brief.get("reel_style")
        and quality.known(brief.get("quality")) not in quality.CLIPS
    )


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
    reel_cap_gbp: float = 0.10
    informative_cap_gbp: float = INFORMATIVE_CAP_GBP
    reels_made: int = 0
    avg_reel_gbp: float = 0.0
    top_reel_gbp: float = 0.0
    setup_gbp: float = 0.0
    strong_scenes: bool = False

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
            "reel_cap_gbp": round(self.reel_cap_gbp, 4),
            "informative_cap_gbp": round(self.informative_cap_gbp, 4),
            "reels_made": self.reels_made,
            "avg_reel_gbp": round(self.avg_reel_gbp, 4),
            "top_reel_gbp": round(self.top_reel_gbp, 4),
            "setup_gbp": round(self.setup_gbp, 4),
            "strong_scenes": self.strong_scenes,
            "strong_scenes_gbp": SCENES_CAP_GBP,
        }


def _pence(gbp: float) -> str:
    return f"{gbp * 100:.1f}p" if gbp < 1 else f"£{gbp:.2f}"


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


def image_cost_usd(
    model: str,
    count: int = 1,
    *,
    references: int = 0,
    input_tokens: int | None = None,
    thought_tokens: int | None = None,
) -> float:
    """Cost of ``count`` pictures. With token counts from a finished call it is exact;
    without them it is the most a call can cost (prompt, ``references`` pictures read
    in, and an allowance for thinking)."""

    per_image = IMAGE_PRICES_USD.get(model, _FALLBACK_IMAGE_USD)
    price_in, price_think = IMAGE_TOKEN_PRICES_USD.get(model, _FALLBACK_IMAGE_TOKENS)
    if input_tokens is None:
        input_tokens = PROMPT_TOKENS + references * REFERENCE_IMAGE_TOKENS
    if thought_tokens is None:
        thought_tokens = THINKING_ALLOWANCE_TOKENS
    return count * per_image + (input_tokens * price_in + thought_tokens * price_think) / 1e6


class SpendGuard:
    def __init__(
        self,
        db: Database,
        *,
        usd_to_gbp: float,
        default_cap_gbp: float,
        tz: str,
        default_reel_cap_gbp: float = 0.10,
    ):
        self.db = db
        self.default_reel_cap_gbp = default_reel_cap_gbp
        self.usd_to_gbp = usd_to_gbp
        self.default_cap_gbp = default_cap_gbp
        self.tz = ZoneInfo(tz)

    # Paid calls that are running right now hold their estimate in spend_holds, so overlapping
    # calls can't all pass against the same remaining budget. record() and release() end a hold.
    RESERVATION_TTL_S = 15 * 60

    def reserved_gbp(self, subject: str | None = None, purpose: str | None = None) -> float:
        return float(
            self.db.scalar(
                "SELECT COALESCE(SUM(gbp), 0) FROM spend_holds"
                " WHERE expires >= ? AND (? IS NULL OR subject = ?) AND (? IS NULL OR purpose = ?)",
                (time.time(), subject, subject, purpose, purpose),
            )
        )

    def settle_unfinished(self) -> int:
        """On start-up: calls the app was closed in the middle of. The provider may well have
        charged for them, so each counts at the most it could have cost."""

        with self.db.tx() as conn:
            holds = conn.execute("SELECT * FROM spend_holds WHERE gbp > 0").fetchall()
            for hold in holds:
                self._insert(
                    provider=hold["provider"],
                    model=hold["model"],
                    purpose=hold["purpose"],
                    cost_gbp=hold["gbp"],
                    units={"reason": "the app closed during this call", "hold": hold["token"]},
                    subject=hold["subject"],
                    status="failed",
                )
            conn.execute("DELETE FROM spend_holds")
        return len(holds)

    def would_allow(self, estimate_gbp: float, subject: str | None = None) -> bool:
        """Whether a call of this estimate would pass right now (checks only, spends nothing)."""

        with self.db.tx():
            status = self.status()
            return (
                not status.paused
                and status.spent_gbp + self.reserved_gbp() + estimate_gbp <= status.cap_gbp
                and self._reel_left(subject) >= estimate_gbp
            )

    # ---- per-reel limit -------------------------------------------------------------
    # Every paid call made for a reel carries the reel's id as its subject. A reel may
    # never cost more than this limit: calls that would pass it are refused, and the
    # reel line reuses what's in the bank (or stops) instead.

    @property
    def reel_cap_gbp(self) -> float:
        return float(self.db.get_setting("per_reel_cap_gbp", self.default_reel_cap_gbp))

    def set_reel_cap(self, cap_gbp: float) -> None:
        if cap_gbp < 0:
            raise ValueError("limit must be zero or more")
        self.db.set_setting("per_reel_cap_gbp", round(float(cap_gbp), 4))
        self.db.log_event("network", "reel_cap_changed", {"reel_cap_gbp": cap_gbp})

    @property
    def informative_cap_gbp(self) -> float:
        return float(self.db.get_setting("informative_cap_gbp", INFORMATIVE_CAP_GBP))

    def set_informative_cap(self, cap_gbp: float) -> None:
        if cap_gbp < 0:
            raise ValueError("limit must be zero or more")
        self.db.set_setting("informative_cap_gbp", round(float(cap_gbp), 4))
        self.db.log_event("network", "informative_cap_changed", {"informative_cap_gbp": cap_gbp})

    def cap_for(self, brief: dict[str, Any] | None) -> float:
        """The most one reel made from this brief may cost."""

        return self.informative_cap_gbp if is_informative(brief) else self.reel_cap_gbp

    def reel_cap_of(self, reel_id: str) -> float:
        more = float(self.db.get_setting(f"more_for:{reel_id}", 0.0) or 0.0)
        return self.cap_for(self.db.get_setting(f"reel_brief:{reel_id}")) + more

    @staticmethod
    def is_reel(subject: str | None) -> bool:
        return bool(subject) and str(subject).startswith("REEL_")

    def spent_before(self, reel_id: str) -> float:
        """What the stopped reels this one finishes had spent, all the way back: one limit for every go."""

        spent, seen = 0.0, {reel_id}
        while (old := self.db.get_setting(f"script_from:{reel_id}")) and old not in seen:
            seen.add(old)
            spent += self.spent_on(str(old))
            reel_id = str(old)
        return spent

    def _reel_left(self, subject: str | None) -> float:
        """Money this reel may still spend (infinite for anything that isn't a reel)."""

        if not self.is_reel(subject):
            return float("inf")
        assert subject is not None
        # Filming has its own limit and never eats into this one.
        spent = self.spent_on(subject) - self.spent_on(subject, FILM_PURPOSE)
        spent += self.spent_before(subject)
        held = self.reserved_gbp(subject) - self.reserved_gbp(subject, FILM_PURPOSE)
        apart = min(self._scenes_used(subject), SCENES_CAP_GBP) if self._scenes_on(subject) else 0.0
        return self.reel_cap_of(subject) - spent - held + apart

    @property
    def strong_scenes(self) -> bool:
        return bool(self.db.get_setting("strong_scenes", False))

    def set_strong_scenes(self, on: bool) -> None:
        self.db.set_setting("strong_scenes", bool(on))
        self.db.log_event("network", "strong_scenes_changed", {"on": bool(on)})

    def _scenes_on(self, subject: str | None) -> bool:
        if not self.strong_scenes or not self.is_reel(subject):
            return False
        return (self.db.get_setting(f"reel_brief:{subject}") or {}).get("kind") == "animation"

    def _scenes_used(self, subject: str) -> float:
        """What the strong model's scene plans for this reel have cost, or are holding."""

        who = (subject, SCENES_PURPOSE, SCENES_MODEL)
        spent = self.db.scalar(
            "SELECT COALESCE(SUM(cost_gbp), 0) FROM spend WHERE status != 'blocked'"
            " AND subject = ? AND purpose = ? AND model = ?", who,
        )
        held = self.db.scalar(
            "SELECT COALESCE(SUM(gbp), 0) FROM spend_holds WHERE subject = ? AND purpose = ?"
            " AND model = ? AND expires >= ?", (*who, time.time()),
        )
        return float(spent) + float(held)

    def scenes_left_gbp(self, subject: str) -> float:
        """What the strong model may still spend planning this reel's scenes, outside its limit."""

        with self.db.tx():
            return max(SCENES_CAP_GBP - self._scenes_used(subject), 0.0) if self._scenes_on(subject) else 0.0

    def _film_left(self, subject: str | None) -> float:
        """Money this reel may still spend on being filmed: none unless that was picked for it."""

        if not self.is_reel(subject):
            return 0.0
        brief = self.db.get_setting(f"reel_brief:{subject}") or {}
        if brief.get("quality") != "filmed":
            return 0.0
        used = self.spent_on(str(subject), FILM_PURPOSE) + self.reserved_gbp(subject, FILM_PURPOSE)
        return FILM_CAP_GBP - used

    def check_film(self, price_gbp: float, subject: str) -> None:
        """Refuse before the first penny if the whole film can't be paid for."""

        self.release(
            self.authorize(
                provider="gemini",
                model=None,
                purpose=FILM_PURPOSE,
                estimate_gbp=price_gbp,
                subject=subject,
            )
        )

    def reel_left_gbp(self, subject: str) -> float:
        with self.db.tx():
            return max(self._reel_left(subject), 0.0)

    def release(self, reservation: str | None) -> None:
        if reservation:
            self.db.execute("DELETE FROM spend_holds WHERE token = ?", (reservation,))

    def month(self, at: datetime | None = None) -> str:
        return (at or datetime.now(UTC)).astimezone(self.tz).strftime("%Y-%m")

    # Everything the app studies by itself (random videos, watched pages) shares this much a
    # day. Mahi approved it on 2026-12-23. Screenshots pasted by hand don't count.
    LEARNING_DAILY_GBP = 0.03

    def learning_today(self, npc_id: str = "") -> float:
        """Spent on learning since midnight, by everyone or by one NPC."""

        day = datetime.now(self.tz).replace(hour=0, minute=0, second=0, microsecond=0)
        return float(
            self.db.scalar(
                "SELECT COALESCE(SUM(cost_gbp), 0) FROM spend WHERE status != 'blocked'"
                " AND (subject LIKE 'FEED%' OR subject LIKE 'IG%') AND at >= ?"
                " AND (? = '' OR subject LIKE 'FEED_' || ? || '_%')",
                (day.astimezone(UTC).isoformat(timespec="seconds"), npc_id, npc_id),
            )
        )

    @staticmethod
    def is_learning(subject: str | None) -> bool:
        return str(subject or "").startswith(("FEED", "IG"))

    def _learning_held(self) -> float:
        return float(
            self.db.scalar(
                "SELECT COALESCE(SUM(gbp), 0) FROM spend_holds WHERE expires >= ?"
                " AND (subject LIKE 'FEED%' OR subject LIKE 'IG%')",
                (time.time(),),
            )
        )

    def learning_left(self) -> float:
        return self.LEARNING_DAILY_GBP - self.learning_today()

    # The one-off catch-up run (catch_up.py) has its own money, outside the daily learning limit.
    # Pressing its button approves a stage; the second amount includes the first. Never renewed.
    CATCH_UP_GBP = {"first": 0.06, "rest": 0.45}

    @staticmethod
    def is_catch_up(subject: str | None) -> bool:
        return str(subject or "").startswith("CATCHUP")

    # The one-off test of the NPCs' own ideas (full_test.py), approved by its button. Never renewed.
    FULL_TEST_GBP = 0.85
    # The same for the first run of standouts.py.
    STANDOUTS_GBP = 0.40
    # Studying one uploaded reel to copy its style (studio/copycat.py): pressing its button approves
    # up to this much, for each reel.
    STYLE_GBP = 0.15
    # The good copy, which writes drawing parts for the style and corrects them (studio/kitmaker.py).
    GOOD_STYLE_GBP = 0.60

    def purse_spent(self, purse: str) -> float:
        return float(
            self.db.scalar(
                "SELECT COALESCE(SUM(cost_gbp), 0) FROM spend"
                " WHERE status != 'blocked' AND subject LIKE ? || '%'",
                (purse,),
            )
        )

    def _purse_held(self, purse: str) -> float:
        return float(
            self.db.scalar(
                "SELECT COALESCE(SUM(gbp), 0) FROM spend_holds"
                " WHERE expires >= ? AND subject LIKE ? || '%'",
                (time.time(), purse),
            )
        )

    def purse_left(self, subject: str | None) -> float | None:
        """What a one-off run may still spend. None for everything else."""

        if self.is_catch_up(subject):
            return self.catch_up_left()
        if str(subject or "").startswith("FULLTEST"):
            approved = (self.db.get_setting("full_test") or {}).get("approved")
            limit = self.FULL_TEST_GBP if approved else 0.0
            return limit - self.purse_spent("FULLTEST") - self._purse_held("FULLTEST")
        if str(subject or "").startswith("STANDOUTS"):
            approved = (self.db.get_setting("standouts") or {}).get("approved")
            limit = self.STANDOUTS_GBP if approved else 0.0
            return limit - self.purse_spent("STANDOUTS") - self._purse_held("STANDOUTS")
        if str(subject or "").startswith("COPYSTYLE-"):
            limit = self.GOOD_STYLE_GBP if str(subject).startswith("COPYSTYLE-good-") else self.STYLE_GBP
            return limit - self.purse_spent(str(subject)) - self._purse_held(str(subject))
        return None

    def catch_up_spent(self) -> float:
        return self.purse_spent("CATCHUP")

    def catch_up_left(self) -> float:
        stage = str(self.db.get_setting("catch_up_approved") or "")
        return (
            self.CATCH_UP_GBP.get(stage, 0.0) - self.catch_up_spent() - self._purse_held("CATCHUP")
        )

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
            " COALESCE(SUM(CASE WHEN status != 'blocked' AND subject LIKE 'SETUP:%'"
            " THEN cost_gbp END), 0) AS setup,"
            " SUM(CASE WHEN status != 'blocked' THEN 1 ELSE 0 END) AS calls,"
            " SUM(CASE WHEN status = 'blocked' THEN 1 ELSE 0 END) AS blocked"
            " FROM spend WHERE month = ?",
            (month,),
        )
        assert row is not None
        reels = self.db.one(
            "SELECT COUNT(*) AS n, COALESCE(AVG(cost_gbp), 0) AS avg,"
            " COALESCE(MAX(cost_gbp), 0) AS top FROM reels"
            " WHERE substr(created_at, 1, 7) = ? AND status IN"
            " ('ready', 'approved', 'posted', 'killed', 'failed')"
            ' AND recipe NOT LIKE \'%"made_in": "Quick Reel"%\'',
            (month,),
        )
        return SpendStatus(
            month=month,
            spent_gbp=float(row["spent"] or 0),
            cap_gbp=self.cap_gbp,
            paused=self.paused,
            calls=int(row["calls"] or 0),
            blocked_calls=int(row["blocked"] or 0),
            reel_cap_gbp=self.reel_cap_gbp,
            informative_cap_gbp=self.informative_cap_gbp,
            reels_made=int(reels["n"] or 0) if reels else 0,
            avg_reel_gbp=float(reels["avg"] or 0) if reels else 0.0,
            top_reel_gbp=float(reels["top"] or 0) if reels else 0.0,
            setup_gbp=float(row["setup"] or 0),
            strong_scenes=self.strong_scenes,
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

        with self.db.tx() as conn:
            conn.execute("DELETE FROM spend_holds WHERE expires < ?", (time.time(),))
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
            elif purpose == FILM_PURPOSE and self._film_left(subject) < estimate_gbp:
                reason = "film_cap"
                message = (
                    f"Filming {subject} could cost {_pence(estimate_gbp)} more, over the"
                    f" {_pence(FILM_CAP_GBP)} limit for AI-filmed reels"
                    f" ({_pence(max(self._film_left(subject), 0.0))} left)."
                )
            elif (
                purpose != FILM_PURPOSE
                and self._reel_left(subject) < estimate_gbp
                and not (
                    subject
                    and purpose == SCENES_PURPOSE
                    and model == SCENES_MODEL
                    and self.scenes_left_gbp(subject) >= estimate_gbp
                )
            ):
                reason = "reel_cap"
                left = max(self._reel_left(subject), 0.0)
                message = (
                    f"{subject} would go over the {_pence(self.reel_cap_of(str(subject)))} per-reel limit"
                    f" ({_pence(left)} left, this call could cost up to {_pence(estimate_gbp)})."
                )
            elif (
                self.is_learning(subject)
                and self.learning_left() - self._learning_held() < estimate_gbp
            ):
                reason = "learning"
                message = f"Today's {_pence(self.LEARNING_DAILY_GBP)} for learning is used up."
            elif (own_money := self.purse_left(subject)) is not None and own_money < estimate_gbp:
                reason = "learning"
                message = "This run has reached the price limit you approved."
            if reason is None:
                token = uuid.uuid4().hex
                conn.execute(
                    "INSERT INTO spend_holds(token, gbp, expires, provider, model, purpose, subject)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        token,
                        estimate_gbp,
                        time.time() + self.RESERVATION_TTL_S,
                        provider,
                        model,
                        purpose,
                        subject,
                    ),
                )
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
        with self.db.tx() as conn:
            ended = conn.execute("DELETE FROM spend_holds WHERE token = ?", (reservation or "",))
            if reservation and not ended.rowcount:
                # Another copy of the app started meanwhile and counted this call at its most.
                # It was still running: the real cost takes that charge's place.
                conn.execute(
                    "DELETE FROM spend WHERE status = 'failed' AND units LIKE ?",
                    (f'%"hold": "{reservation}"%',),
                )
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

    def spent_on(self, subject: str, purpose: str | None = None) -> float:
        value = self.db.scalar(
            "SELECT COALESCE(SUM(cost_gbp), 0) FROM spend WHERE subject = ? AND status != 'blocked'"
            " AND (? IS NULL OR purpose = ?)",
            (subject, purpose, purpose),
        )
        return float(value or 0)
