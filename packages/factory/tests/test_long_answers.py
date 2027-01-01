"""A style's own drawing parts take minutes to write. The first real one was given three, sent three
times and counted as free."""

import json

import anthropic
import httpx
import pytest

from content_lab_factory.providers import llm
from content_lab_factory.studio.kitmaker import Kit

NET = getattr(anthropic._base_client, "httpx2", None) or httpx
SHAPE = {"name": "ring", "use": "a number", "code": "function ring(p, t, d) {}"}
SCENE = {"like": 1, "said": "Twelve hours in a day", "picture": {"kind": "ring"}}
KIT = {"recipe": "r", "how": "h", "colours": ["#000000"], "fonts": ["inter"], "speech": "sentence", "things": "none",
       "second_language": "", "shared": "", "back": "b", "words": "w", "page": "p", "scenes": [SCENE], "shapes": [SHAPE]}  # fmt: skip


def _events(text, stop):
    yield "message_start", {"message": {"id": "m", "type": "message", "role": "assistant", "model": "claude-opus-5-5", "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1000, "output_tokens": 1}}}  # fmt: skip
    yield "content_block_start", {"index": 0, "content_block": {"type": "tool_use", "id": "t", "name": "answer", "input": {}}}  # fmt: skip
    for i in range(0, len(text), 50):
        yield "content_block_delta", {"index": 0, "delta": {"type": "input_json_delta", "partial_json": text[i : i + 50]}}  # fmt: skip
    yield "content_block_stop", {"index": 0}
    yield "message_delta", {"delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 9000}}  # fmt: skip
    yield "message_stop", {}


def _ask(factory, answer):
    sent = []

    def handle(request):
        sent.append(json.loads(request.content))
        return answer(request)

    client = anthropic.Anthropic(api_key="test", http_client=NET.Client(transport=NET.MockTransport(handle)))  # fmt: skip
    writer = llm.ClaudeWriter(spend=factory.spend, model="claude-opus-5-5", enabled=True, client=client)
    call = {"purpose": "copy_style_kit", "system": "s", "prompt": "p", "output": Kit, "subject": "COPYSTYLE-good-1-", "max_tokens": 18_000}  # fmt: skip
    return sent, lambda: writer.structured(**call)


def _stream(text, stop):
    body = "".join(f"event: {k}\ndata: {json.dumps({'type': k, **d})}\n\n" for k, d in _events(text, stop))
    return lambda _: NET.Response(200, headers={"content-type": "text/event-stream"}, text=body)


def test_it_arrives_piece_by_piece(factory):
    sent, ask = _ask(factory, _stream(json.dumps(KIT), "tool_use"))
    assert ask().shapes[0].code == SHAPE["code"]
    assert [s["stream"] for s in sent] == [True]
    [row] = factory.db.all("SELECT units, status FROM spend")
    assert row["status"] == "ok" and '"output_tokens": 9000' in str(row["units"]).replace("'", '"')


def test_what_arrived_before_the_limit_is_used(factory):
    text = json.dumps({**KIT, "shapes": [SHAPE, {**SHAPE, "name": "scale", "code": "function scale(" + "x" * 300}]})
    _, ask = _ask(factory, _stream(text[:-120], "max_tokens"))
    assert [s.name for s in ask().shapes] == ["ring"]


@pytest.mark.parametrize("error", [NET.ReadTimeout, NET.ReadError])
def test_an_answer_that_never_came_is_sent_once_and_counted(factory, error):
    def lost(request):
        raise error("gone", request=request)

    sent, ask = _ask(factory, lost)
    with pytest.raises(llm.WriterUnavailable):
        ask()
    assert len(sent) == 1
    [row] = factory.db.all("SELECT cost_gbp, status FROM spend")
    assert row["status"] == "failed" and row["cost_gbp"] > 0.28


@pytest.mark.parametrize("error", [NET.ReadTimeout, NET.ReadError])
def test_a_line_that_drops_half_way_is_counted(factory, error):
    class Half(NET.SyncByteStream):
        def __iter__(self):
            kind, data = next(iter(_events("", "")))
            yield f"event: {kind}\ndata: {json.dumps({'type': kind, **data})}\n\n".encode()
            raise error("gone")

    sent, ask = _ask(factory, lambda _: NET.Response(200, headers={"content-type": "text/event-stream"}, stream=Half()))  # fmt: skip
    with pytest.raises(llm.WriterUnavailable):
        ask()
    assert len(sent) == 1 and factory.spend.reserved_gbp() == 0
    assert factory.db.one("SELECT SUM(cost_gbp) AS c FROM spend")["c"] > 0.28


def test_a_refused_request_costs_nothing(factory):
    body = {"type": "error", "error": {"type": "invalid_request_error", "message": "Your credit balance is too low to access the Anthropic API."}}  # fmt: skip
    sent, ask = _ask(factory, lambda _: NET.Response(400, json=body))
    with pytest.raises(llm.WriterUnavailable, match="credit"):
        ask()
    assert len(sent) == 1
    assert factory.db.one("SELECT SUM(cost_gbp) AS c FROM spend")["c"] == 0
