"""The internet drops now and then. A call that never left the laptop is made again when it is back."""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from typing import TypeVar

from content_lab_factory.providers.gemini import retry_notice

T = TypeVar("T")
# REEL_0080 lost its drawings to 30 seconds without internet. After these waits, in seconds, the
# reel goes back in the queue with everything it has paid for, and is tried again later.
WAITS = (5, 15, 30, 60)
MESSAGE = "No internet, carrying on when it is back"
_gave_up_at: float | None = None


def never_left(exc: BaseException) -> bool:
    """No connection was made at all, so the request was not sent and can't have cost anything.

    By name: the SDKs are built on httpx or on httpx2, whose errors are other classes. A dropped
    answer (ReadError) is not one of these: it may have been paid for."""

    seen: list[int] = []
    at: BaseException | None = exc
    while at is not None and id(at) not in seen:
        seen.append(id(at))
        if type(at).__name__ in ("ConnectError", "ConnectTimeout"):
            return True
        at = at.__cause__
    return bool(re.search(r"getaddrinfo|name resolution", str(exc), re.IGNORECASE))


def reach(call: Callable[[], T]) -> T:
    """Make the call, and wait a little for the internet when it is gone."""

    global _gave_up_at
    # When it was just found to be down for longer, the next call doesn't wait all over again.
    recent = _gave_up_at is not None and time.monotonic() - _gave_up_at < 120
    for wait in (*(() if recent else WAITS), None):
        try:
            return call()
        except Exception as exc:
            if not never_left(exc):
                raise
            if wait is None:
                _gave_up_at = time.monotonic()
                raise
            logging.getLogger(__name__).warning("No internet, trying again in %s s", wait)
        notice = retry_notice.get()
        if notice:
            notice(MESSAGE)
        try:
            time.sleep(wait)
        finally:
            if notice:
                notice(None)
    raise AssertionError("unreachable")
