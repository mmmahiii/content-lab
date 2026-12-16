from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from content_lab_factory.eyes import EXPLOIT_SHARE, ReelReading, parse_count, weight
from content_lab_factory.factory import Factory
from content_lab_factory.pilot.pages import MIX
from content_lab_factory.providers.images import PlaceholderImageProvider
from content_lab_factory.reels.planner import PlanContext, police
from content_lab_factory.reels.spec import TemplateSpec


class FakeReader:
    """Stands in for Claude: returns the next reading and records each call."""

    def __init__(self, readings: list[ReelReading]) -> None:
        self.readings = list(readings)
        self.calls: list[dict] = []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            parsed_output=self.readings.pop(0),
            stop_reason="end_turn",
            model=kwargs["model"],
            usage=SimpleNamespace(
                input_tokens=1500,
                output_tokens=300,
                cache_read_input_tokens=0,
                cache_creation_input_tokens=0,
            ),
        )


def build(config, readings):
    reader = FakeReader(readings)
    client = SimpleNamespace(beta=SimpleNamespace(messages=reader))
    f = Factory.build(config, llm_client=client, image_provider=PlaceholderImageProvider())
    return f, reader


def reading(template: str = "", **kw) -> ReelReading:
    base = {
        "is_reel": True,
        "hook_text": "pov: he still asks if i've eaten",
        "hook_style": "pov",
        "format": "notes_app",
        "likes": "12.4K",
        "comments": "310",
        "closest_template": template,
    }
    return ReelReading.model_validate(base | kw)


def test_parse_count():
    assert parse_count("12.4K") == 12400
    assert parse_count("1,204") == 1204
    assert parse_count("1.2M") == 1_200_000
    assert parse_count("") is None
    assert parse_count("Like") is None


def test_weight_rewards_numbers_and_comments_and_fades():
    now = datetime.now(UTC)
    fresh = now.isoformat()
    plain = weight({}, created_at=fresh, now=now)
    big = weight({"likes": "200K", "comments": "100"}, created_at=fresh, now=now)
    chatty = weight({"likes": "200K", "comments": "9K"}, created_at=fresh, now=now)
    old = weight(
        {"likes": "200K", "comments": "9K"},
        created_at=(now - timedelta(days=28)).isoformat(),
        now=now,
    )
    assert plain == 1.0
    assert plain < big < chatty
    assert old == pytest.approx(chatty / 4, rel=0.01)


def test_screenshot_is_read_cheaply_and_ranked(config, image_file):
    f, reader = build(config, [])
    templates = [t["id"] for t in f.templates.list(status="active")]
    reader.readings = [
        reading(templates[0]),
        reading(templates[0], hook_text="the way he...", comments="2K"),
        reading("", format="skit", hook_style="dialogue", hook_text="me: / him:"),
        reading("", format="skit", hook_style="dialogue", hook_text="him: what's wrong"),
    ]
    for i in range(4):
        f.eyes.add_screenshot(image_file(f"s{i}.png", size=(300 + i, 600)), run=False)
    # The cheapest Claude reads, whatever writes the reels.
    assert {c["model"] for c in reader.calls} == {"claude-haiku-5-5"}
    rows = f.eyes.list()
    assert [r["status"] for r in rows] == ["read"] * 4
    board = f.eyes.board()
    assert board["sightings"] == 4
    assert board["formats"][0]["id"] in ("notes_app", "skit")
    assert board["templates"][0]["id"] == templates[0]
    assert board["templates"][0]["count"] == 2
    # A winning look with no template becomes a suggestion.
    assert board["gaps"][0]["id"] == "skit+dialogue"
    assert board["steering"] is False  # 2 matched sightings: not enough yet
    status = f.spend.status()
    assert status.calls == 4
    assert status.spent_gbp < 0.01  # well under a penny for four
    f.db.close()


def test_same_screenshot_twice_is_one_sighting(config, image_file):
    f, reader = build(config, [reading()])
    path = image_file("same.png")
    a = f.eyes.add_screenshot(path, run=False)
    b = f.eyes.add_screenshot(path, run=False)
    assert a["id"] == b["id"] and len(reader.calls) == 1
    f.db.close()


def test_without_a_key_the_screenshot_waits(factory, image_file):
    row = factory.eyes.add_screenshot(image_file(), run=False)
    assert row["status"] == "waiting"
    assert "Claude key" in row["error"]


def test_owner_can_fix_a_reading(config, image_file):
    f, _ = build(config, [reading(likes="")])
    row = f.eyes.add_screenshot(image_file(), run=False)
    fixed = f.eyes.fix(row["id"], {"likes": "45K", "format": "text_thread"})
    assert fixed["reading"]["likes"] == "45K" and fixed["reading"]["format"] == "text_thread"
    with pytest.raises(ValueError):
        f.eyes.fix(row["id"], {"format": "dance"})
    f.db.close()


def test_mix_leans_on_evidence(config, image_file):
    f, reader = build(config, [])
    favourite = max(t["id"] for t in f.templates.list(status="active"))
    reader.readings = [reading(favourite, hook_text=f"hook {i}") for i in range(4)]
    for i in range(4):
        f.eyes.add_screenshot(image_file(f"e{i}.png", size=(300 + i, 600)), run=False)
    board = f.eyes.board()
    assert board["steering"] is True and board["matched"] == 4 and board["needed"] == 3
    preview = f.eyes.preview()
    assert preview["template"] == favourite and preview["chances"][0]["pct"] > 70
    assert preview["hooks"][0].startswith("hook")
    picks = [f.line._next_in_mix("p", seed=f"REEL_{i:04d}") for i in range(200)]
    share = picks.count(favourite) / len(picks)
    # ~70% follow the evidence, plus its turn in the round-robin for the rest.
    assert EXPLOIT_SHARE - 0.1 < share < EXPLOIT_SHARE + 0.2
    assert len(set(picks)) > 3  # still exploring the others
    f.line.queue(template_id=MIX, page_id=None, count=1, run=False)
    f.db.close()


def test_feed_hooks_guide_but_cannot_be_copied(config, image_file):
    f, _ = build(config, [reading(hook_text="pov: he still asks if i've eaten")])
    f.eyes.add_screenshot(image_file(), run=False)
    hooks = f.eyes.hooks_for("TPL_X")
    assert hooks == ["pov: he still asks if i've eaten"]
    template = TemplateSpec.model_validate(f.templates.list(status="active")[0]["spec"])
    from content_lab_factory.reels.planner import draft_plan

    ctx = PlanContext(feed_hooks=hooks, seed="x")
    plan = draft_plan(template, ctx)
    plan = plan.model_copy(update={"hook": "pov: he still asks if I've eaten"})
    _, findings = police(plan, template, ctx)
    assert any(x.check == "copying" and x.severity == "blocker" for x in findings)
    f.db.close()


def test_eyes_api(config, image_file, monkeypatch):
    from content_lab_factory import server

    f, _ = build(config, [reading(), reading()])
    monkeypatch.setattr(server, "factory", lambda: f)
    client = TestClient(server.app)
    with image_file("api.png").open("rb") as fh:
        r = client.post(
            "/eyes/screenshots",
            files=[("files", ("a.png", fh, "image/png"))],
            data={"note": "stopped me"},
        )
    assert r.status_code == 201, r.text
    sid = r.json()["added"][0]["id"]
    f.eyes.wait_idle()
    data = client.get("/eyes").json()
    assert data["sightings"][0]["status"] == "read" and data["board"]["sightings"] == 1
    assert client.get(f"/eyes/sightings/{sid}/file").status_code == 200
    assert (
        client.patch(f"/eyes/sightings/{sid}", json={"likes": "9K"}).json()["reading"]["likes"]
        == "9K"
    )
    assert client.patch(f"/eyes/sightings/{sid}", json={"format": "dance"}).status_code == 422
    assert client.post(f"/eyes/sightings/{sid}/read").status_code == 200
    f.eyes.wait_idle()
    assert client.delete(f"/eyes/sightings/{sid}").json() == {"ok": True}
    assert client.get("/eyes").json()["sightings"] == []
    f.db.close()


def test_reading_cut_off_by_a_restart_can_be_retried(config, image_file):
    f, _ = build(config, [])
    row = f.eyes.add_screenshot(image_file(), run=False)
    f.db.execute("UPDATE sightings SET status = 'reading' WHERE id = ?", (row["id"],))
    f.db.close()
    again = Factory.build(config, image_provider=PlaceholderImageProvider())
    assert again.eyes.require(row["id"])["status"] == "waiting"
    again.db.close()


def test_a_cooking_page_only_studies_cooking_reels(config, image_file):
    f, _ = build(
        config,
        [
            reading(hook_text="pov: he still asks if i've eaten", niche="couples"),
            reading(hook_text="3 ingredients, 10 mins, no washing up", niche="cooking"),
        ],
    )
    f.eyes.add_screenshot(image_file("a.png", size=(300, 600)), run=False)
    f.eyes.add_screenshot(image_file("b.png", size=(301, 600)), run=False)
    kitchen = next(p for p in f.pages.list() if p["test_page"])
    kin = set(f.line.mix_templates(kitchen["id"]))
    assert f.eyes.hooks_for("TPL_X", niche="cooking", kin=kin) == [
        "3 ingredients, 10 mins, no washing up"
    ]
    assert len(f.eyes.hooks_for("TPL_X")) == 2
    f.db.close()
