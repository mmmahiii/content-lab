"""Read what an AI account really spent each day, from the provider's own bill.

An ordinary API key can't see the account's balance or other keys' spending. An *admin*
key can read the organisation's daily cost report, which covers every key and every tool
(Codex, scripts, the provider's own playground), so "money left" can count spending that
happened outside Content Lab.

- Claude: ``GET https://api.anthropic.com/v1/organizations/cost_report`` with an Admin API
  key (``sk-ant-admin01-…``, made at platform.claude.com/keys/admin-keys). Daily buckets in
  UTC; ``amount`` is a decimal string in cents. A day shows only after it ends.
- OpenAI: ``GET https://api.openai.com/v1/organization/costs`` with an admin key (made at
  platform.openai.com/settings/organization/admin-keys). Daily buckets; ``amount.value``
  in dollars. Treated the same way: only finished UTC days are used.
- Gemini: Google has no simple equivalent (only a BigQuery billing export), so it stays an
  estimate.

Reading a cost report is free: it isn't a model call. Results are cached for a while so
opening the control panel doesn't hit the providers every time.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any, ClassVar

# provider -> (env var holding its admin key, label, where to make one)
ADMIN_KEYS: dict[str, tuple[str, str, str]] = {
    "anthropic": (
        "ANTHROPIC_ADMIN_KEY",
        "Claude",
        "https://platform.claude.com/keys/admin-keys",
    ),
    "openai": (
        "OPENAI_ADMIN_KEY",
        "OpenAI",
        "https://platform.openai.com/settings/organization/admin-keys",
    ),
}

ANTHROPIC_URL = "https://api.anthropic.com/v1/organizations/cost_report"
ANTHROPIC_VERSION = "2023-06-01"
OPENAI_URL = "https://api.openai.com/v1/organization/costs"

OK_TTL = 30 * 60  # seconds a good report is reused
FAIL_TTL = 5 * 60  # seconds before a failed read is tried again
MAX_PAGES = 20

# (url, headers) -> parsed JSON. Swapped out in tests; never makes a model call.
Getter = Callable[[str, dict[str, str]], dict[str, Any]]


class BillingError(RuntimeError):
    """A cost report couldn't be read. ``str()`` is a plain-English reason."""


def _http_get(url: str, headers: dict[str, str]) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={**headers, "User-Agent": "content-lab"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise BillingError(
                "the admin key was refused. Check it's an admin key (not a normal one) and"
                " that it hasn't expired"
            ) from exc
        if exc.code == 429:
            raise BillingError("the provider asked us to slow down; trying again soon") from exc
        raise BillingError(f"the provider answered with an error ({exc.code})") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BillingError("couldn't reach the provider (no internet?)") from exc
    except json.JSONDecodeError as exc:
        raise BillingError("the provider sent something unreadable") from exc


def _day(value: Any) -> str:
    """A bucket start (RFC 3339 text or unix seconds) as a UTC date string."""

    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, UTC).date().isoformat()
    text = str(value).replace("Z", "+00:00")
    at = datetime.fromisoformat(text)
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    return at.astimezone(UTC).date().isoformat()


def anthropic_daily_usd(key: str, start: date, end: date, get: Getter) -> dict[str, float]:
    """Dollars spent on each UTC day from ``start`` up to (not including) ``end``."""

    out: dict[str, float] = {}
    params: dict[str, Any] = {
        "starting_at": f"{start.isoformat()}T00:00:00Z",
        "ending_at": f"{end.isoformat()}T00:00:00Z",
        "bucket_width": "1d",
        "limit": 31,
    }
    headers = {"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION}
    for _ in range(MAX_PAGES):
        data = get(f"{ANTHROPIC_URL}?{urllib.parse.urlencode(params)}", headers)
        for bucket in data.get("data") or []:
            cents = sum(float(r.get("amount") or 0) for r in bucket.get("results") or [])
            day = _day(bucket["starting_at"])
            out[day] = out.get(day, 0.0) + cents / 100.0
        if not data.get("has_more") or not data.get("next_page"):
            break
        params["page"] = data["next_page"]
    return out


def openai_daily_usd(key: str, start: date, end: date, get: Getter) -> dict[str, float]:
    """Dollars spent on each UTC day from ``start`` up to (not including) ``end``."""

    def unix(d: date) -> int:
        return int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp())

    out: dict[str, float] = {}
    params: dict[str, Any] = {
        "start_time": unix(start),
        "end_time": unix(end),
        "bucket_width": "1d",
        "limit": 180,
    }
    headers = {"Authorization": f"Bearer {key}"}
    for _ in range(MAX_PAGES):
        data = get(f"{OPENAI_URL}?{urllib.parse.urlencode(params)}", headers)
        for bucket in data.get("data") or []:
            usd = 0.0
            for r in bucket.get("results") or []:
                amount = r.get("amount") or {}
                if str(amount.get("currency") or "usd").lower() == "usd":
                    usd += float(amount.get("value") or 0)
            day = _day(bucket["start_time"])
            out[day] = out.get(day, 0.0) + usd
        if not data.get("has_more") or not data.get("next_page"):
            break
        params["page"] = data["next_page"]
    return out


READERS = {"anthropic": anthropic_daily_usd, "openai": openai_daily_usd}


class Billing:
    """Cached daily-cost reads for the accounts that have an admin key."""

    _cache: ClassVar[dict[tuple[str, str, str, str], tuple[float, dict[str, Any]]]] = {}
    _lock: ClassVar[threading.Lock] = threading.Lock()

    def __init__(self, env: dict[str, str] | None = None, get: Getter | None = None) -> None:
        self.env = env or {}
        self.get = get or _http_get

    def key(self, provider: str) -> str | None:
        meta = ADMIN_KEYS.get(provider)
        return (self.env.get(meta[0]) or None) if meta else None

    def has_key(self, provider: str) -> bool:
        return bool(self.key(provider))

    @classmethod
    def forget(cls) -> None:
        with cls._lock:
            cls._cache.clear()

    def daily_usd(self, provider: str, start: date, end: date) -> dict[str, Any]:
        """``{"ok": True, "days": {date: usd}, "checked_at": …}`` or ``{"ok": False, …}``.

        Covers finished UTC days ``start`` .. ``end - 1``. Never raises.
        """

        key = self.key(provider)
        if not key:
            return {"ok": False, "error": "no admin key"}
        if end <= start:
            return {"ok": True, "days": {}, "checked_at": None}
        cache_key = (provider, key[-6:], start.isoformat(), end.isoformat())
        now = time.monotonic()
        with self._lock:
            hit = self._cache.get(cache_key)
        if hit:
            at, result = hit
            if now - at < (OK_TTL if result["ok"] else FAIL_TTL):
                return result
        try:
            days = READERS[provider](key, start, end, self.get)
            result: dict[str, Any] = {
                "ok": True,
                "days": days,
                "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
            }
        except BillingError as exc:
            result = {"ok": False, "error": str(exc)}
        except Exception as exc:  # noqa: BLE001 - a broken report must never break the panel
            result = {"ok": False, "error": f"couldn't read the cost report ({type(exc).__name__})"}
        with self._lock:
            self._cache[cache_key] = (now, result)
        return result

    def check(self, provider: str, *, today: date | None = None) -> dict[str, Any]:
        """A free test read of yesterday's costs, for the Settings "Check" button."""

        if not self.key(provider):
            return {"ok": False, "message": "No admin key yet."}
        today = today or datetime.now(UTC).date()
        try:
            days = READERS[provider](self.key(provider), today - timedelta(days=1), today, self.get)
        except BillingError as exc:
            return {"ok": False, "message": f"Couldn't read the bill: {exc}."}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": f"Couldn't read the bill ({type(exc).__name__})."}
        spent = sum(days.values())
        return {"ok": True, "message": f"Works: yesterday's bill was ${spent:.2f}."}
