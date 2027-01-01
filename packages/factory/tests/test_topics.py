"""Topic ideas ("Choose for me") on the Create page. No real provider calls."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.providers.llm import WriterUnavailable
from content_lab_factory.reels import looks
from content_lab_factory.reels.asked import TOPIC_CHARS, gist
from content_lab_factory.spend import SpendBlocked, llm_cost_usd
from content_lab_factory.studio import routes
from content_lab_factory.studio.topics import (
    BUILT_IN,
    TOPIC_MODEL,
    TopicIdea,
    TopicIdeas,
    same_topic,
)


@pytest.fixture()
def client(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    return TestClient(server.app)


def answers(*topics):
    return TopicIdeas(
        ideas=[TopicIdea(topic=t, first_picture="a pan", why="it fits") for t in topics]
    )


def use_writer(monkeypatch, *outputs):
    writer = SimpleNamespace(enabled=True, structured=Mock(side_effect=outputs))
    monkeypatch.setattr(routes._brain(), "writer", writer)
    return writer


def basil_page(client):
    basil = client.get("/npcs").json()["npcs"][0]
    return basil["id"], basil["pages"][0]["id"]


def add_reel(factory, page_id, topic, status="approved"):
    store = routes._store()
    out = store.make(page_id=page_id, count=1, topic=topic, kind="text")
    factory.db.execute("UPDATE reels SET status = ? WHERE id = ?", (status, out["reel_ids"][0]))


@pytest.fixture()
def no_render(factory, monkeypatch):
    real = factory.line.queue

    def queue(*, brief=None, **kw):
        return real(**{**kw, "run": False}, brief=brief)

    monkeypatch.setattr(factory.line, "queue", queue)


def test_topics_use_what_the_page_knows_and_never_repeat(client, factory, monkeypatch, no_render):
    npc_id, page_id = basil_page(client)
    client.patch(f"/npcs/{npc_id}", json={"never": ["pineapple"]})
    add_reel(factory, page_id, "why your roast potatoes go soggy", "killed")
    writer = use_writer(
        monkeypatch,
        answers(
            "why roast potatoes always go soggy",  # just made
            "pineapple on a burnt pizza",  # on the never list
            "the skipped garlic bread",  # just skipped
            "a burnt pan rescued with one lemon",
            "one lemon that rescued a burnt pan",  # same idea twice
        ),
    )
    before = factory.db.scalar("SELECT COUNT(*) FROM reels")
    out = client.post(
        "/studio/topic",
        json={"page_id": page_id, "count": 5, "skipped": ["the skipped garlic bread"]},
    )
    assert out.status_code == 200, out.text
    assert [i["topic"] for i in out.json()["ideas"]] == ["a burnt pan rescued with one lemon"]
    call = writer.structured.call_args.kwargs
    assert call["model"] == TOPIC_MODEL
    for known in ("pineapple", "roast potatoes", "killed", "skipped garlic bread"):
        assert known in call["prompt"]
    # Suggesting never makes anything.
    assert factory.db.scalar("SELECT COUNT(*) FROM reels") == before


def test_costs_a_fraction_of_a_penny(factory):
    # Even a full-length answer to a long prompt.
    usd = llm_cost_usd(TOPIC_MODEL, input_tokens=6000, output_tokens=2000)
    assert factory.spend.to_gbp(usd) < 0.002


def test_works_without_a_key_on_known_niches(client):
    _, page_id = basil_page(client)
    out = client.post("/studio/topic", json={"page_id": page_id}).json()
    assert out["by"] == "built-in"
    skipped = [i["topic"] for i in out["ideas"]]
    assert skipped
    done = client.post("/studio/topic", json={"page_id": page_id, "skipped": skipped})
    assert done.status_code == 409 and "key" in done.json()["detail"]


def test_provider_failure_falls_back_but_a_pause_is_said(client, monkeypatch):
    _, page_id = basil_page(client)
    use_writer(monkeypatch, WriterUnavailable("down"), SpendBlocked("Paused", reason="paused"))
    assert client.post("/studio/topic", json={"page_id": page_id}).json()["by"] == "built-in"
    paused = client.post("/studio/topic", json={"page_id": page_id})
    assert paused.status_code == 402 and paused.json()["detail"]["reason"] == "paused"
    assert client.post("/studio/topic", json={"page_id": "nope"}).status_code == 404


def test_same_topic():
    assert same_topic("why your roast potatoes go soggy", "Soggy roast potato, explained")
    assert not same_topic("crispy potatoes", "crispy eggs")
    assert not same_topic("tacos", "the taco that broke a food truck")
    for pool in BUILT_IN.values():
        topics = [i.topic for i in pool]
        assert not any(same_topic(a, b) for i, a in enumerate(topics) for b in topics[i + 1 :])


LONG = "Why chips go soggy in the oven. " + "Say what steam does, and avoid frying. " * 24


def test_a_long_brief_reaches_the_writer_whole(client, factory, no_render):
    page_id = factory.pages.list()[0]["id"]
    body = {"page_id": page_id, "count": 1, "topic": LONG, "kind": "text"}
    made = client.post("/studio/batch", json=body)
    assert made.status_code == 202, made.text
    brief = factory.db.get_setting(f"reel_brief:{made.json()['reel_ids'][0]}")
    assert 900 < len(LONG) <= TOPIC_CHARS and brief["topic"] == LONG.strip()
    assert client.post("/studio/batch", json=body | {"topic": "a" * (TOPIC_CHARS + 1)}).status_code == 422


def test_a_long_brief_is_matched_on_how_it_starts():
    assert gist("tacos") == "tacos" and len(gist("a" * 999)) == 200
    assert LONG.startswith(gist(LONG)) and len(gist(LONG)) <= 200
    assert same_topic(LONG, "why chips go soggy")
    rambling = LONG + " Rank nothing, and leave out cheap rice dinners."
    assert not same_topic(rambling, "cheap rice dinners")
    assert looks.suiting(rambling) == looks.suiting(gist(LONG))
