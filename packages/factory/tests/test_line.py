from __future__ import annotations

import json
import zipfile

from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.reels.spec import SOFT_LUXURY_POV

FAST = SOFT_LUXURY_POV.model_copy(deep=True)
for beat in FAST.beats:
    beat.seconds = 1.2
FAST.min_seconds, FAST.max_seconds = 3, 5


def _template(factory):
    return factory.templates.create(name="Fast POV", spec=FAST)


def test_make_reel_end_to_end(factory):
    t = _template(factory)
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    reel = factory.line.make(reel_id)
    assert reel["status"] == "ready", reel["error"]
    assert reel["plan"]["source"] == "built-in"
    folder = factory.config.files_dir / reel["package_dir"]
    for name in ("reel.mp4", "cover.jpg", "captions.txt", "recipe.json", f"{reel_id}.zip"):
        assert (folder / name).exists(), name
    assert "Caption A:" in (folder / "captions.txt").read_text()
    with zipfile.ZipFile(folder / f"{reel_id}.zip") as zf:
        assert f"{reel_id}/reel.mp4" in zf.namelist()
    recipe = json.loads((folder / "recipe.json").read_text())
    assert len(recipe["beats"]) == 3
    assert all(b["parts"] for b in recipe["beats"])
    qa = reel["qa"]
    assert qa["media"]["width"] == 1080 and qa["media"]["height"] == 1920
    assert qa["postable"] is False  # stand-in pictures
    assert any(f["check"] == "stand_in" for f in qa["findings"])
    # Parts were made, saved and their use recorded; the hook became a reusable asset.
    scenes = factory.bank.list(kind="scene")
    assert scenes and all("unreviewed" in s["flags"] for s in scenes)
    assert factory.bank.usage(scenes[-1]["id"])
    assert factory.bank.list(kind="hook")[0]["attrs"]["text"] == reel["plan"]["hook"]


def test_second_reel_reuses_parts(factory):
    t = _template(factory)
    first, second = factory.line.queue(template_id=t["id"], count=2, run=False)
    factory.line.make(first)
    made_before = len(factory.bank.list(kind="scene")) + len(factory.bank.list(kind="background"))
    reel = factory.line.make(second)
    assert reel["status"] == "ready", reel["error"]
    decisions = [d["decision"] for b in reel["recipe"]["beats"] for d in b["decisions"]]
    assert "reuse_with_transform" in decisions or "reuse" in decisions
    assert reel["plan"]["hook"] != factory.line.require(first)["plan"]["hook"]
    made_after = len(factory.bank.list(kind="scene")) + len(factory.bank.list(kind="background"))
    assert made_after - made_before < made_before  # far fewer new pictures the second time


def test_plan_blockers_stop_before_render(factory):
    spec = FAST.model_copy(deep=True)
    spec.avoid = ["the", "he", "i", "nobody", "thing", "his", "kept", "found"]
    t = factory.templates.create(name="Strict", spec=spec)
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    reel = factory.line.make(reel_id)
    assert reel["status"] == "failed" and reel["package_dir"] is None
    assert any(f["check"] == "off_limits" for f in reel["qa"]["findings"])


def test_reel_endpoints(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    client = TestClient(server.app)
    t = _template(factory)
    res = client.post("/reels/batch", json={"template_id": t["id"], "count": 1})
    assert res.status_code == 202
    [reel_id] = res.json()["reel_ids"]
    factory.line.wait_idle()
    detail = client.get(f"/reels/{reel_id}").json()
    assert detail["status"] == "ready", detail["error"]
    assert detail["template_name"] == "Fast POV"
    assert client.get(f"/reels/{reel_id}/video").headers["content-type"] == "video/mp4"
    assert client.get(f"/reels/{reel_id}/cover").status_code == 200
    pkg = client.get(f"/reels/{reel_id}/package")
    assert pkg.headers["content-type"] == "application/zip"
    assert (
        client.patch(f"/reels/{reel_id}", json={"status": "approved"}).json()["status"]
        == "approved"
    )
    assert client.patch(f"/reels/{reel_id}", json={"status": "posted"}).status_code == 409
    assert client.get("/reels").json()["reels"][0]["id"] == reel_id
    assert client.get("/overview").json()["reels"] == {"approved": 1}
    draft = client.post(
        "/templates/draft", json={"description": "Three quick gym tips with bold captions"}
    )
    assert draft.json()["source"] == "built-in"
    made = client.post("/templates", json={"name": "Gym", "spec": draft.json()["spec"]})
    assert made.status_code == 201
    assert (
        client.patch(f"/templates/{made.json()['id']}", json={"status": "archived"}).json()[
            "status"
        ]
        == "archived"
    )
    client.put("/settings", json={"paused": True})
    assert client.post("/reels/batch", json={"template_id": t["id"]}).status_code == 409
