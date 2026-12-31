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
    assert names == ["Basil", "Nova", "Pip", "Noor"]
    pip = npcs[2]
    assert [p["handle"] for p in pip["pages"]] == ["@marvelfan.lore", "@dcfan.lore"]
    assert all(p["dna_status"] == "approved" for n in npcs for p in n["pages"])
    # once only
    assert len(client.get("/npcs").json()["npcs"]) == 4
    detail = client.get(f"/npcs/{npcs[0]['id']}").json()
    assert detail["messages"][0]["role"] == "npc"
    assert detail["questions_list"]


def test_kinds_split_templates(client):
    data = client.get("/studio/kinds").json()
    kinds = {t["kind"] for t in data["templates"]}
    assert kinds == {"text"}
    assert data["kinds"][-1]["status"] == "not built"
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
    assert suggest_angles("why your chips go soggy", 30) == []
    assert kind_of({"text": {"look": "note"}, "reel_type": "x"}) == "text"


def test_one_npc_makes_every_kind(client, factory):
    basil = client.get("/npcs").json()["npcs"][0]
    page = basil["pages"][0]
    # Real-life video is switched off until it's built: listed, but with no formats.
    assert page["kinds"]["real"] == 0
    assert page["kinds"]["text"] > 0 and page["kinds"]["animation"] == 0
    made = client.post(
        f"/npcs/{basil['id']}/make",
        json={"page_id": page["id"], "count": 12, "topic": "crispy tacos"},
    ).json()
    from content_lab_factory.studio.formats import template_kind

    kinds = {template_kind(factory.db, factory.templates.require(t["id"])) for t in made["templates"]}
    assert kinds == {"text"}
    assert any(call["template_id"] is None for call in factory.line.queue_calls)


HOOKS = """1. nobody tells you this about the joker
- POV: you finally read the comics
Stop doing this with your batman figures
Top 5 villains ranked worst to best
Why does nobody talk about Darkseid?
unpopular opinion: superman is boring
what they don't want you to know about thanos | 1.2M likes
how to start reading marvel in 2026
Nobody tells you this about the joker
@somepage
12.4K
"""


def test_hook_drop_learns_and_changes_next_videos(client, factory):
    from content_lab_factory.studio.hookdrop import next_shapes, shape_of, split_hooks

    assert shape_of("POV: you burnt the rice") == "pov"
    assert shape_of("nobody tells you this about pasta") == "secret"
    assert shape_of("Why is my bread flat?") == "question"
    lines = split_hooks(HOOKS)
    assert len(lines) == 8  # duplicates, handles and bare numbers dropped
    assert lines[6] == "what they don't want you to know about thanos"
    plan = next_shapes({"secret": 50, "pov": 50}, 20)
    assert sum(p["count"] for p in plan) == 20
    assert sum(p["count"] for p in plan if p["why"] == "proven") == 14

    pip = client.get("/npcs").json()["npcs"][2]
    out = client.post("/eyes/hooks", json={"text": HOOKS, "npc_id": pip["id"]}).json()
    assert out["added"] == 8 and out["niche"] == "comics"
    assert out["read_by"] == "rules"
    report = out["reports"][0]["report"]
    assert report["studied"]["new_hooks"] == 8
    assert sum(p["count"] for p in report["hook_plan"]) == 20
    assert report["learned"] and "secret" in report["learned"][0].lower()
    # pasting the same pile again adds nothing
    again = client.post("/eyes/hooks", json={"text": HOOKS, "npc_id": pip["id"]}).json()
    assert again["added"] == 0
    # hooks reach the Eyes path the script writer reads
    assert "how to start reading marvel in 2026" in factory.eyes.hooks_for("x", niche="comics", limit=20)
    # and the next batch opens with learned hook shapes
    angles = client.post(
        "/studio/angles", json={"topic": "villain origin stories", "count": 10, "page_id": pip["pages"][0]["id"]}
    ).json()
    assert angles["by"] == "learned" and len(angles["angles"]) == 10
    assert sum(shape["count"] for shape in angles["hook_plan"]) == 10
    learning = client.get("/studio/learning").json()
    assert learning["hooks"]["pasted"] == 8
    assert {m["id"] for m in learning["modes"]} >= {"chaos", "mutation", "explore", "exploit"}


def test_never_rules_reach_page_dna_and_cooking_briefs(client, factory):
    from content_lab_factory.reels.planner import PlanContext, draft_plan

    basil = client.get("/npcs").json()["npcs"][0]
    page_id = basil["pages"][0]["id"]
    client.patch(f"/npcs/{basil['id']}", json={"never": ["faces", "pineapple"]})
    assert "pineapple" in factory.pages.get(page_id)["dna"]["off_limits"]
    client.patch(f"/npcs/{basil['id']}", json={"never": ["faces"]})
    assert "pineapple" not in factory.pages.get(page_id)["dna"]["off_limits"]

    cooking = next(t for t in factory.templates.list() if (t["spec"] or {}).get("niche") == "cooking")
    from content_lab_factory.reels.spec import TemplateSpec

    spec = TemplateSpec.model_validate(cooking["spec"])
    ctx = PlanContext(seed="x", brief={"topic": "crispy tacos", "angle": "tacos in 5 minutes", "themes": []})
    plan = draft_plan(spec, ctx)
    assert "taco" in plan.hook


def test_batch_preview_spreads_kinds(client, factory):
    pip = client.get("/npcs").json()["npcs"][2]
    out = client.post(
        "/studio/preview",
        json={"page_id": pip["pages"][0]["id"], "count": 6, "topic": "villain origin stories"},
    ).json()
    assert out["count"] == 6
    assert {v["kind"] for v in out["videos"]} == {"text", "animation"}
    assert {v["angle"] for v in out["videos"]} == {""}  # the writer finds its own
    assert not factory.line.queue_calls  # nothing was made


def test_reel_brief_and_eyes_lists_screenshots_only(client, factory):
    pip = client.get("/npcs").json()["npcs"][2]
    client.post("/eyes/hooks", json={"text": "POV: you read the comics\nnobody tells you this about batman", "npc_id": pip["id"]})
    made = client.post(
        "/studio/batch", json={"page_id": pip["pages"][0]["id"], "count": 1, "topic": "villain origin stories"}
    ).json()
    brief = client.get(f"/studio/reels/{made['reel_ids'][0]}/brief").json()
    assert brief["topic"] == "villain origin stories"
    assert brief["npc"]["name"] == "Pip"
    assert brief["angle"] == "" and brief["hook_shape"]
    eyes = client.get("/eyes").json()
    assert eyes["pasted"] == 2
    assert all(s["source"] != "pasted" for s in eyes["sightings"])


def test_animation_quality_changes_nothing_else_in_the_order(client, factory):
    pip = client.get("/npcs").json()["npcs"][2]
    order = {"page_id": pip["pages"][0]["id"], "count": 2, "topic": "villain origin stories"}

    def briefs(**more) -> list[dict]:
        made = client.post("/studio/batch", json=order | more).json()["reel_ids"]
        saved = [factory.db.get_setting(f"reel_brief:{reel_id}") for reel_id in made]
        return sorted(saved, key=lambda b: b["kind"])

    drawn, text = briefs(quality="3d")
    assert drawn["kind"] == "animation" and drawn["quality"] == "3d"
    assert "quality" not in text
    for usual in (briefs(), briefs(quality="cinema")):
        assert usual[0].keys() == drawn.keys() - {"quality"}
    levels = client.get("/studio/kinds").json()["qualities"]
    assert levels[0]["id"] == "standard"
    assert all(x["typical_gbp"] > 0 for x in levels)


def test_filming_that_this_month_cannot_pay_for_is_refused_up_front(client, factory):
    pip = client.get("/npcs").json()["npcs"][2]
    order = {"page_id": pip["pages"][0]["id"], "count": 4, "topic": "villain origin stories"}
    order |= {"kinds": ["animation"], "quality": "filmed"}
    factory.spend.set_cap(2)
    refused = client.post("/studio/batch", json=order)
    assert refused.status_code == 409 and "Make fewer" in refused.json()["detail"]
    factory.spend.set_cap(100)
    made = client.post("/studio/batch", json=order).json()
    assert made["estimate_gbp"]["typical_gbp"] > 4
    assert factory.db.get_setting(f"reel_brief:{made['reel_ids'][0]}")["quality"] == "filmed"


def test_cartoon_scenes_keep_the_figure_and_learn_counts_own_topic(client, factory):
    from content_lab_factory.studio.formats import visionary_templates

    for _name, spec in visionary_templates():
        for beat in spec.beats:
            if "cartoon" in beat.shot.action_hint:
                assert beat.shot.route == "scene_still"
    import json

    db = factory.store.db if hasattr(factory, "store") else factory.db
    now = "2999-01-01T00:00:00"
    for i, niche in enumerate(["cooking"] * 2 + ["comics"] * 3 + [""]):
        db.execute(
            "INSERT INTO sightings(id, source, file, link, note, status, reading, created_at, updated_at)"
            " VALUES (?, 'screenshot', NULL, '', '', 'read', ?, ?, ?)",
            (f"SEEN_T{i}", json.dumps({"niche": niche}), now, now),
        )
    basil, _nova, pip, _noor = client.get("/npcs").json()["npcs"]
    a = client.post(f"/npcs/{basil['id']}/learn").json()
    b = client.post(f"/npcs/{pip['id']}/learn").json()
    ra = (a.get("report") or a.get("brain", {}).get("last_report") or {})
    rb = (b.get("report") or b.get("brain", {}).get("last_report") or {})
    assert ra["studied"]["eyes_new"] == 3  # 2 cooking + 1 with no topic
    assert rb["studied"]["eyes_new"] == 4  # 3 comics + 1 with no topic


def test_learning_cost_is_kept_apart_from_reels(client, factory):
    spend = client.get("/npcs") and factory.line.maker.spend
    for subject in ("SEEN_0001", "hooks", "NPC_001", "REEL_0009", "SETUP:PAGE_1"):
        spend.record(provider="anthropic", model="m", purpose="t", cost_usd=0.01, subject=subject)
    cost = client.get("/studio/learning").json()["cost"]
    assert cost["calls"] == 3
    assert cost["eyes"] > 0 and cost["hooks"] > 0 and cost["npcs"] > 0
    assert abs(cost["total_gbp"] - (cost["eyes"] + cost["hooks"] + cost["npcs"])) < 1e-3


def test_learning_refreshes_old_plans(client):
    npc = client.get("/npcs").json()["npcs"][0]
    hooks = "\n".join(f"{n} ingredients for dinner" for n in range(3, 23))
    client.post("/eyes/hooks", json={"text": hooks, "npc_id": npc["id"]}).raise_for_status()
    from content_lab_factory.studio.hookdrop import next_shapes
    from content_lab_factory.studio.routes import _store

    store = _store()
    brain = store.brain(npc["id"])
    brain["last_report"]["hook_plan"] = [{"id": "list", "count": 14}]
    store.save_brain(npc["id"], brain)
    data = client.get("/studio/learning", params={"npc_id": npc["id"]}).json()
    assert data["hooks"]["shares"] == {"list": 100}
    assert data["npcs"][0]["report"]["hook_plan"] == next_shapes({"list": 100}, 20)


def test_non_text_history_is_hidden_and_cannot_be_picked(client, factory):
    from content_lab_factory.studio.formats import template_kind

    page = client.get("/npcs").json()["npcs"][0]["pages"][0]["id"]
    visible = {row["id"] for row in client.get("/templates").json()["templates"]}
    hidden = {template_kind(factory.db, t): t for t in factory.templates.list()
              if template_kind(factory.db, t) != "text"}
    assert set(hidden) == {"animation", "real"}
    for row in hidden.values():
        tid = row["id"]
        assert row["status"] == "archived" and tid not in visible
        assert client.get(f"/templates/{tid}").status_code == 404
        assert client.post("/reels/batch", json={"template_id": tid}).status_code == 409
        payload = {"page_id": page, "count": 1, "template_ids": [tid]}
        assert client.post("/studio/batch", json=payload).status_code == 409
    assert not factory.line.queue_calls
