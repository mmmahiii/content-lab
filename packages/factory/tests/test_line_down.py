"""The internet drops while a reel is being made."""

from __future__ import annotations

import anthropic
import httpx
import pytest

from content_lab_factory.providers import llm


def _writer(factory):
    return llm.ClaudeWriter(
        spend=factory.spend, model="claude-haiku-5-5", enabled=True, client=object()
    )


def _down(times: int, error=anthropic.APIConnectionError):
    calls: list[int] = []

    def call(**_):
        calls.append(1)
        if len(calls) <= times:
            raise error(request=httpx.Request("POST", "https://example.test"))
        return "answer"

    return call, calls


def test_a_short_drop_is_waited_out(factory, monkeypatch):
    waits: list[int] = []
    monkeypatch.setattr(llm.time, "sleep", waits.append)
    call, _ = _down(3)
    assert _writer(factory)._reach(call) == "answer"
    assert waits == [5, 15, 30]


def test_a_long_one_is_waited_for_once(factory, monkeypatch):
    waits: list[int] = []
    monkeypatch.setattr(llm.time, "sleep", waits.append)
    writer = _writer(factory)
    call, calls = _down(99)
    for tries in (5, 6):
        with pytest.raises(anthropic.APIConnectionError):
            writer._reach(call)
        assert len(calls) == tries
    assert waits == list(llm.LINE_DOWN_WAITS)


def test_an_answer_that_took_too_long_is_not_asked_for_again(factory, monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda _: pytest.fail("waited"))
    call, calls = _down(1, anthropic.APITimeoutError)
    with pytest.raises(anthropic.APITimeoutError):
        _writer(factory)._reach(call)
    assert len(calls) == 1
