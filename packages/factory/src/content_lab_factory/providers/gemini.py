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


def is_busy(exc: Exception) -> bool:
    if isinstance(exc, TimeoutError):
        return False
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if str(status).isdigit():
        return str(status) in {"429", "500", "502", "503"}
    return bool(
        re.search(
            r"\b(?:429|503)\b|service[ _]unavailable|high demand|overload|resource[ _]exhausted"
            r"|rate[ _-]?limit|too many requests|client has been closed",
            str(exc),
            re.I,
        )
    )


def request(
    call: Callable[[], T], *, waits: tuple[int, ...] = BUSY_WAITS_S, deadline: float | None = None
) -> T:
    for wait in (*waits, None):
        future = _pool.submit(call)
        try:
            return future.result(timeout=deadline)
        except FutureTimeout:
            future.cancel()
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
