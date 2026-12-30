"""Shared limits for Gemini pictures and Veo requests."""

import random
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from contextvars import ContextVar
from typing import TypeVar

T = TypeVar("T")
# A timed-out request still occupies its slot until the SDK actually returns.
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="gemini")
BUSY_WAITS_S = (2, 5, 10)
RETRY_MESSAGE = "Gemini busy, retrying"
retry_notice: ContextVar[Callable[[str | None], None] | None] = ContextVar(
    "retry_notice", default=None
)


# Quota that will not come back within minutes: a key with no picture quota at all
# ("limit: 0", usually billing is off) or a used-up daily quota. Waiting won't help.
_LASTING_LIMIT = re.compile(r"limit:\s*0\b|per[ _]?day", re.IGNORECASE)


def is_busy(exc: Exception) -> bool:
    """A passing overload or per-minute rate limit: nothing was made or billed, and trying
    again soon can work. A timeout is not one, since that request may still be billed."""

    if isinstance(exc, TimeoutError) or _LASTING_LIMIT.search(str(exc)):
        return False
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if str(status).isdigit():
        return str(status) in {"429", "500", "502", "503"}
    return bool(
        re.search(
            r"\b(?:429|503)\b|service[ _]unavailable|high demand|overload|resource[ _]exhausted"
            r"|rate[ _-]?limit|too many requests|client has been closed",
            str(exc),
            re.IGNORECASE,
        )
    )


def is_used_up(exc: Exception) -> bool:
    """A limit that won't come back within minutes, such as today's."""

    return bool(
        _LASTING_LIMIT.search(str(exc))
        and re.search(r"\b429\b|quota|exhausted|rate[ _-]?limit", str(exc), re.IGNORECASE)
    )


class SlotsBusy(RuntimeError):
    """Gave up waiting for a free slot before the request was sent (nothing billed)."""


def request(
    call: Callable[[], T],
    *,
    waits: tuple[int, ...] = BUSY_WAITS_S,
    deadline: float | None = None,
    pool: ThreadPoolExecutor | None = None,
) -> T:
    for wait in (*waits, None):
        future = (pool or _pool).submit(call)
        try:
            return future.result(timeout=deadline)
        except FutureTimeout:
            if future.cancel():
                # Still waiting for a free slot: never sent, so nothing can be billed.
                raise SlotsBusy(f"no free Gemini slot within {deadline:.0f}s") from None
            raise
        except Exception as exc:
            if wait is None or not is_busy(exc):
                raise
        notice = retry_notice.get()
        if notice:
            notice(RETRY_MESSAGE)
        try:
            time.sleep(random.uniform(wait / 2, wait))
        finally:
            if notice:
                notice(None)
    raise AssertionError("unreachable")
