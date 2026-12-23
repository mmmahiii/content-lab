"""Claude's thinking counts towards the token limit, so a short answer can be cut off.
Checks lost this way (reel 38's video check, reel 42's intention check) must be asked again."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from content_lab_factory.providers.llm import AnswerCutOff, ClaudeWriter, WriterUnavailable
from content_lab_factory.reels.intent import Match
from content_lab_factory.spend import SpendBlocked


def _writer(factory, parse):
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse)))
    return ClaudeWriter(
        spend=factory.spend, model="claude-haiku-5-5", enabled=True, client=client
    )


def _answer(parsed, stop="end_turn"):
    usage = SimpleNamespace(input_tokens=100, output_tokens=50)
    return SimpleNamespace(
        parsed_output=parsed, stop_reason=stop, usage=usage, model="claude-haiku-5-5"
    )


def _cut_off(**kw):
    Match.model_validate_json('{"lands": 1, "missing": "the note')  # what the SDK does


ASK = {"purpose": "intention_check", "system": "s", "prompt": "p", "output": Match}


def test_a_cut_off_check_is_asked_again_with_more_room(factory):
    limits = []

    def parse(**kw):
        limits.append(kw["max_tokens"])
        return _cut_off() if len(limits) == 1 else _answer(Match(lands=2))

    result = _writer(factory, parse).structured(**ASK, subject="REEL_0001", max_tokens=400)
    assert result.lands == 2 and limits == [400, 1200]
    assert factory.spend.reserved_gbp() == 0
    rows = factory.db.all("SELECT status FROM spend WHERE purpose='intention_check' ORDER BY id")
    assert [r["status"] for r in rows] == ["failed", "ok"]


def test_the_token_limit_without_an_answer_counts_as_cut_off(factory):
    parse = Mock(side_effect=[_answer(None, "max_tokens"), _answer(Match(lands=1))])
    assert _writer(factory, parse).structured(**ASK, max_tokens=400).lands == 1


def test_it_asks_once_more_and_no_further(factory):
    parse = Mock(side_effect=_cut_off)
    with pytest.raises(AnswerCutOff):
        _writer(factory, parse).structured(**ASK, max_tokens=400)
    assert parse.call_count == 2


def test_big_calls_and_other_failures_are_not_bought_twice(factory):
    parse = Mock(side_effect=_cut_off)
    with pytest.raises(WriterUnavailable):
        _writer(factory, parse).structured(**ASK, max_tokens=8000)
    assert parse.call_count == 1
    refused = Mock(return_value=_answer(None, "refusal"))
    with pytest.raises(WriterUnavailable, match="declined"):
        _writer(factory, refused).structured(**ASK, max_tokens=400)
    assert refused.call_count == 1


def test_no_money_for_the_second_try_is_an_ordinary_failure(factory, monkeypatch):
    writer = _writer(factory, Mock(side_effect=_cut_off))
    real, calls = factory.spend.authorize, []

    def authorize(**kw):
        calls.append(kw)
        if len(calls) > 1:
            raise SpendBlocked("over the reel limit", reason="reel_cap")
        return real(**kw)

    monkeypatch.setattr(factory.spend, "authorize", authorize)
    with pytest.raises(WriterUnavailable, match="incomplete"):
        writer.structured(**ASK, max_tokens=400)
