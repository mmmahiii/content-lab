from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.studio.chat import parse_make
from content_lab_factory.studio.formats import kind_of
from content_lab_factory.studio.npcs import split_count, suggest_angles


@pytest.fixture()
def client(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    factory.line.queue_calls = []
    real_queue = factory.line.queue

    def fake_queue(**kw):  # never render in tests
        kw["run"] = False
        kw.pop("brief", None)
        factory.line.queue_calls.append(kw)
        return real_queue(**kw)

    monkeypatch.setattr(factory.line, "queue", fake_queue)
    return TestClient(server.app)


def test_demo_npcs_and_pages(client, factory):
    npcs = client.get("/npcs").json()["npcs"]
    names = [n["name"] for n in npcs]
    assert names == ["Basil", "Nova", "Pip"]
    pip = npcs[2]
    assert [p["handle"] for p in pip["pages"]] == ["@marvelfan.lore", "@dcfan.lore"]
    assert all(p["dna_status"] == "approved" for n in npcs for p in n["pages"])
    # once only
    assert len(client.get("/npcs").json()["npcs"]) == 3
    detail = client.get(f"/npcs/{npcs[0]['id']}").json()
    assert detail["messages"][0]["role"] == "npc"
    assert detail["questions_list"]


def test_kinds_split_templates(client):
    data = client.get("/studio/kinds").json()
    kinds = {t["kind"] for t in data["templates"]}
    assert kinds == {"text", "animation", "real"}
    assert [k["id"] for k in data["kinds"]] == ["text", "animation", "real"]


def test_chat_proposal_then_make(client, factory):
    pip = client.get("/npcs").json()["npcs"][2]
    out = client.post(
        f"/npcs/{pip['id']}/chat",
        json={"text": "make 20 videos about villain origin stories, always end with a question"},
    ).json()["messages"]
    proposal = out[1]["meta"]["proposal"]
    assert proposal["count"] == 20
    assert proposal["topic"] == "villain origin stories"
    assert "end with a question" in proposal["themes"]
    made = client.post(
        f"/npcs/{pip['id']}/make",
        json={
            "page_id": proposal["page_id"],
            "count": 20,
            "topic": proposal["topic"],
            "themes": proposal["themes"],
            "message_id": out[1]["id"],
        },
    )
    assert made.status_code == 202, made.text
    body = made.json()
    assert len(body["reel_ids"]) == 20
    used = {c["template_id"] for c in factory.line.queue_calls}
    assert len(used) >= 4  # spread over formats
    assert factory.db.get_setting(f"reel_brief:{body['reel_ids'][0]}")["topic"] == "villain origin stories"
    msgs = client.get(f"/npcs/{pip['id']}").json()["messages"]
    assert any(m["meta"].get("proposal", {}).get("status") == "made" for m in msgs)


def test_remember_theme_and_learn(client):
    basil = client.get("/npcs").json()["npcs"][0]
    client.post(f"/npcs/{basil['id']}/chat", json={"text": "always use a cast iron pan"})
    detail = client.get(f"/npcs/{basil['id']}").json()
    assert "a cast iron pan" in detail["brain"]["themes"]
    learned = client.post(f"/npcs/{basil['id']}/learn").json()
    assert learned["lessons"]
    q = detail["questions_list"][0]
    client.post(f"/npcs/{basil['id']}/answer", json={"question_id": q["id"], "answer": "Followers"})


def test_setup_interview_creates_npc(client):
    q = client.get("/setup/next").json()["question"]
    assert q["id"] == "about"
    made = client.post(
        "/npcs",
        json={
            "name": "Zed",
            "handle": "@gym.facts",
            "look": {"color": "#00ff88", "shape": "ghost", "eyes": "wide", "accessory": "cap"},
            "answers": {"about": "gym myths busted", "kind": "Text formats", "themes": "a red dumbbell"},
        },
    )
    assert made.status_code == 201, made.text
    npc = made.json()
    assert npc["pages"][0]["handle"] == "@gym.facts"
    assert npc["themes"] == ["a red dumbbell"]


def test_helpers():
    assert parse_make("can you make 30 reels about cheap pasta with lemon") == {
        "count": 30,
        "topic": "cheap pasta",
        "themes": ["lemon"],
        "kind": "",
    }
    assert parse_make("hello") is None
    assert sum(n for _, n in split_count(50, ["a", "b", "c"], {"a": 1.0})) == 50
    assert dict(split_count(50, ["a", "b", "c"], {"a": 1.0}))["a"] > 17
    assert len(suggest_angles("tacos", 30)) == 16
    assert "tacos, ranked worst to best" in suggest_angles("tacos", 30, "comics")
    assert kind_of({"text": {"look": "note"}, "reel_type": "x"}) == "text"
