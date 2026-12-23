"""Exercise the screenshot-to-batch path offline, including Claude's schema and billing."""

import base64
import io
import socket
from collections import Counter
from types import SimpleNamespace
from unittest.mock import Mock

import anthropic
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from content_lab_factory import server
from content_lab_factory.eyes import READER_MODEL, ReelReading
from content_lab_factory.studio.chat import Lessons


def test_haiku_gets_a_fixed_schema_but_manual_readings_keep_defaults():
    # Haiku rejected the combinations of optional fields with HTTP 400.
    schema = anthropic.transform_schema(ReelReading)
    assert set(schema["required"]) == set(schema["properties"])
    manual = ReelReading(is_reel=True, hook_text="Why does rice stick?")
    assert manual.hook_style == manual.format == "other"
    assert manual.likes == manual.page_handle == ""


def screenshots():
    """Map each PNG to the reading the mocked vision API should return for those bytes."""
    shots = {}
    for niche, style, hook, count in [
        ("cooking", "question", "Why does pasta stick? Tip", 8),
        ("cooking", "secret", "My secret for crisp potatoes", 2),
        ("comics", "list", "Marvel comics ranked, part", 10),
        ("comics", "hot_take", "DC comics hot take", 10),
    ]:
        for i in range(count):
            text = f"{hook} {i + 1}"
            image = Image.new("RGB", (180, 320), "navy")
            ImageDraw.Draw(image).text((8, 120), text, fill="white")
            png = io.BytesIO()
            image.save(png, "PNG")
            shots[png.getvalue()] = ReelReading(
                is_reel=True, hook_text=text, hook_style=style, niche=niche
            )
    return shots


def test_screenshots_change_the_next_ten_queued_briefs(factory, monkeypatch):
    shots = screenshots()

    def parse(*, model, messages, output_format, **kwargs):
        if output_format is ReelReading:
            image = messages[0]["content"][0]["source"]
            result = shots[base64.b64decode(image["data"])]
        else:
            assert output_format is Lessons
            result = Lessons(lessons=["Try questions."])
        return SimpleNamespace(
            model=model,
            parsed_output=result,
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=1000, output_tokens=200),
        )

    connect = Mock(side_effect=AssertionError("offline"))
    monkeypatch.setattr(server, "factory", lambda: factory)
    sdk = Mock()
    sdk.beta.messages.parse.side_effect = parse
    monkeypatch.setattr(factory.writer.claude, "_client", sdk)
    monkeypatch.setattr(factory.writer.claude, "enabled", True)
    submit = Mock()
    monkeypatch.setattr(factory.line._pool, "submit", submit)  # keep queueing, skip renders

    with TestClient(server.app) as client:
        # Block the network only once the client is up: on Windows the event loop
        # starts with a local socket pair, which must still be allowed to connect.
        monkeypatch.setattr(socket.socket, "connect", connect)
        npcs = client.get("/npcs").json()["npcs"]
        basil = next(n for n in npcs if n["name"] == "Basil")
        batch = {"page_id": basil["pages"][0]["id"], "topic": "crispy tacos", "count": 10}
        assert client.post("/studio/angles", json=batch).json()["by"] == "built-in"

        files = [("files", (f"{i}.png", data, "image/png")) for i, data in enumerate(shots)]
        ids = []
        for group in (files[:10], files[10:20], files[20:], files[:1]):
            response = client.post("/eyes/screenshots", files=group)
            assert response.status_code == 201
            ids.extend(row["id"] for row in response.json()["added"])
        factory.eyes.wait_idle()
        assert len(set(ids)) == 30 and ids[-1] == ids[0]
        assert client.get("/studio/learning").json()["hooks"]["screenshots"] == 30
        readings = client.get("/eyes").json()["sightings"]
        expected_hooks = {r.hook_text for r in shots.values()}
        assert {r["reading"]["hook_text"] for r in readings} == expected_hooks

        npc = f"/npcs/{basil['id']}"
        report = client.post(f"{npc}/learn").json()["report"]
        assert report["studied"]["hooks_total"] == 10  # exclude the 20 comics screenshots
        shares = client.get(npc).json()["brain"]["hook_shares"]
        assert shares == {"question": 80, "secret": 20}
        angles = client.post("/studio/angles", json=batch).json()
        assert angles["by"] == "learned"
        plan = angles["hook_plan"]
        proven = {v["id"]: v["count"] for v in plan if v["why"] == "proven"}
        assert proven == {"question": 4, "secret": 1}
        preview = client.post("/studio/preview", json=batch).json()["videos"]
        submit.assert_not_called()
        response = client.post("/studio/batch", json=batch)
        assert response.status_code == 202

    queued = response.json()
    reel_ids = queued["reel_ids"]
    assert len(set(reel_ids)) == len(reel_ids) == 10
    assert [call.args[1] for call in submit.call_args_list] == reel_ids
    briefs = [factory.db.get_setting(f"reel_brief:{rid}") for rid in reel_ids]
    assert {b["topic"] for b in briefs} == {batch["topic"]}
    assert {b["kind"] for b in briefs} == {"text", "animation"}  # real-life video is switched off
    assert [b["angle"] for b in briefs] == queued["angles"]
    # Preview and queue shuffle independently, but must honour the same allocations.
    allocation = {v["label"]: v["count"] for v in plan}
    for lines in ([v["angle"] for v in preview], queued["angles"]):
        assert Counter(s.split(" hook: ")[0] for s in lines) == allocation
    # The learned shape says how to open, never what the reel is about.
    assert not any("tacos" in line for line in queued["angles"])
    assert not any(" hook: " in idea for idea in angles["angles"])

    connect.assert_not_called()
    assert sdk.beta.messages.parse.call_count == 31
    ledger = factory.spend.ledger()
    assert Counter(r["purpose"] for r in ledger) == {"eyes_read": 30, "npc_learn": 1}
    assert {r["model"] for r in ledger} == {READER_MODEL}
    # Haiku charges $0.10/M input and $0.50/M output tokens.
    per_call = (1000 * 0.10 + 200 * 0.50) / 1_000_000 * factory.config.usd_to_gbp
    assert factory.spend.status().spent_gbp == pytest.approx(31 * per_call)
