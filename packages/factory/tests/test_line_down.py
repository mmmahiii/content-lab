"""The internet drops while a reel is being made."""

from __future__ import annotations

import anthropic
import httpx
import pytest

from content_lab_factory.providers import connection, llm
from content_lab_factory.reels import design as art

OFFLINE = httpx.ConnectError("getaddrinfo failed")


@pytest.fixture()
def waits(monkeypatch):
    out: list[int] = []
    monkeypatch.setattr(connection.time, "sleep", out.append)
    monkeypatch.setattr(connection, "_gave_up_at", None)
    return out


def _down(times: int, cause: Exception, error=anthropic.APIConnectionError):
    calls: list[int] = []

    def call():
        calls.append(1)
        if len(calls) <= times:
            raise error(request=httpx.Request("POST", "https://example.test")) from cause
        return "answer"

    return call, calls


def test_a_short_drop_is_waited_out(waits):
    call, _ = _down(3, OFFLINE)
    assert connection.reach(call) == "answer"
    assert waits == [5, 15, 30]


def test_a_long_one_is_waited_for_once(waits):
    call, calls = _down(99, OFFLINE)
    for tries in (5, 6):
        with pytest.raises(anthropic.APIConnectionError):
            connection.reach(call)
        assert len(calls) == tries
    assert waits == list(connection.WAITS)


@pytest.mark.parametrize(
    ("cause", "error"),
    [
        (httpx.ReadError("cut off"), anthropic.APIConnectionError),
        (httpx.ReadTimeout("slow"), anthropic.APITimeoutError),
    ],
)
def test_a_request_that_may_have_been_paid_for_is_not_sent_again(waits, cause, error):
    call, calls = _down(1, cause, error)
    with pytest.raises(error):
        connection.reach(call)
    assert len(calls) == 1 and not waits


def _offline_writer(factory):
    # Whichever of httpx and httpx2 the installed SDK is built on.
    net = getattr(anthropic._base_client, "httpx2", None) or httpx

    def offline(request):
        raise net.ConnectError("getaddrinfo failed", request=request)

    http = net.Client(transport=net.MockTransport(offline))
    client = anthropic.Anthropic(api_key="test", max_retries=0, http_client=http)
    return llm.ClaudeWriter(
        spend=factory.spend, model="claude-haiku-5-5", enabled=True, client=client
    )


def test_no_made_up_drawings_when_there_is_no_internet(factory, waits):
    scenes = [{"role": "hook", "seconds": 3.0, "said": "Strangers show up", "lines": [], "timed": [], "action": "", "media": 0, "picture": ""}]  # fmt: skip
    with pytest.raises(llm.NoConnection):
        art.design_reel(
            writer=_offline_writer(factory), script={"glows": True, "subject": "launches"},
            scenes=scenes, kind="animation", reel_id="REEL_0001", recent_looks=[], page=None,
        )  # fmt: skip
    assert waits == list(connection.WAITS)
    assert factory.spend.reserved_gbp() == 0


def test_a_reel_waits_in_the_queue_and_carries_on(factory, monkeypatch):
    [reel_id] = factory.line.queue(template_id=None, page_id=None, brief={"kind": "animation"}, run=False)  # fmt: skip
    later: list[str] = []
    monkeypatch.setattr(factory.line, "_retry_later", later.append)

    def gone(_):
        raise llm.NoConnection(connection.MESSAGE)

    monkeypatch.setattr(factory.line, "make", gone)
    factory.line._run_safely(reel_id)
    row = factory.line.require(reel_id)
    assert (row["status"], row["error"], later) == ("queued", connection.MESSAGE, [reel_id])
    made: list[str] = []
    monkeypatch.setattr(factory.line, "make", made.append)
    factory.line._retry_if_waiting(reel_id)
    assert made == [reel_id]
