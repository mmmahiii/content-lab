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


def _down(times: int, cause: Exception, error=anthropic.APIConnectionError):
    calls: list[int] = []

    def call(**_):
        calls.append(1)
        if len(calls) <= times:
            raise error(request=httpx.Request("POST", "https://example.test")) from cause
        return "answer"

    return call, calls


OFFLINE = httpx.ConnectError("getaddrinfo failed")


def test_a_short_drop_is_waited_out(factory, monkeypatch):
    waits: list[int] = []
    monkeypatch.setattr(llm.time, "sleep", waits.append)
    call, _ = _down(3, OFFLINE)
    assert _writer(factory)._reach(call) == "answer"
    assert waits == [5, 15, 30]


def test_a_long_one_is_waited_for_once(factory, monkeypatch):
    waits: list[int] = []
    monkeypatch.setattr(llm.time, "sleep", waits.append)
    writer = _writer(factory)
    call, calls = _down(99, OFFLINE)
    for tries in (5, 6):
        with pytest.raises(anthropic.APIConnectionError):
            writer._reach(call)
        assert len(calls) == tries
    assert waits == list(llm.LINE_DOWN_WAITS)


@pytest.mark.parametrize(
    ("cause", "error"),
    [
        (httpx.ReadError("cut off"), anthropic.APIConnectionError),
        (httpx.ReadTimeout("slow"), anthropic.APITimeoutError),
    ],
)
def test_a_request_that_may_have_been_paid_for_is_not_sent_again(
    factory, monkeypatch, cause, error
):
    monkeypatch.setattr(llm.time, "sleep", lambda _: pytest.fail("waited"))
    call, calls = _down(1, cause, error)
    with pytest.raises(error):
        _writer(factory)._reach(call)
    assert len(calls) == 1


def test_the_real_client_says_when_it_could_not_connect(factory, monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)
    # Whichever of httpx and httpx2 the installed SDK is built on.
    net = getattr(anthropic._base_client, "httpx2", None) or httpx
    asked: list[int] = []

    def offline(request):
        asked.append(1)
        raise net.ConnectError("getaddrinfo failed", request=request)

    http = net.Client(transport=net.MockTransport(offline))
    client = anthropic.Anthropic(api_key="test", max_retries=0, http_client=http)
    with pytest.raises(anthropic.APIConnectionError):
        _writer(factory)._reach(
            client.messages.create,
            model="claude-haiku-5-5",
            max_tokens=1,
            messages=[{"role": "user", "content": "hi"}],
        )
    assert len(asked) == 1 + len(llm.LINE_DOWN_WAITS)
