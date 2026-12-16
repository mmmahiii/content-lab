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


def test_half_made_reels_resume_after_a_restart(factory, config):
    from content_lab_factory.factory import Factory
    from content_lab_factory.providers.images import PlaceholderImageProvider

    t = _template(factory)
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    factory.db.execute("UPDATE reels SET status = 'rendering' WHERE id = ?", (reel_id,))
    again = Factory.build(config, image_provider=PlaceholderImageProvider(), resume=False)
    assert again.line.require(reel_id)["status"] == "queued"
    assert again.line.make(reel_id)["status"] == "ready"
    again.db.close()


def test_failed_reel_cannot_sneak_back_to_approval(factory):
    import pytest

    from content_lab_factory.reels.line import ReelError

    t = _template(factory)
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    factory.line.make(reel_id)
    factory.db.execute(
        "UPDATE reels SET status = 'failed', qa = ? WHERE id = ?",
        ('{"findings": [{"check": "format", "severity": "blocker", "message": "x"}]}', reel_id),
    )
    factory.line.set_status(reel_id, "killed")
    assert factory.line.set_status(reel_id, "ready")["status"] == "failed"
    with pytest.raises(ReelError):
        factory.line.set_status(reel_id, "approved")


def test_reel_stops_cleanly_at_the_cap(config):
    from content_lab_factory.factory import Factory
    from content_lab_factory.providers.images import GeneratedImage, PlaceholderImageProvider

    class Paid(PlaceholderImageProvider):
        name = "fake-paid"
        model = "gemini-3-pro-image"

        def estimate_usd(self, count=1):
            return 0.134 * count

        def generate(self, prompt, **kw):
            img = super().generate(prompt, **kw)
            return GeneratedImage(png=img.png, provider=self.name, model=self.model, cost_usd=0.134)

    f = Factory.build(config, image_provider=Paid())
    f.spend.set_cap(0.15)  # room for one picture, not a whole reel
    f.spend.set_reel_cap(1.0)  # test the monthly cap on its own
    t = f.templates.create(name="Fast POV", spec=FAST)
    [reel_id] = f.line.queue(template_id=t["id"])
    f.line.wait_idle()
    reel = f.line.require(reel_id)
    assert reel["status"] == "failed" and "cap" in reel["error"]
    status = f.spend.status()
    assert status.spent_gbp <= status.cap_gbp  # it stopped before going over
    assert f.spend.reserved_gbp() == 0
    f.db.close()


def _paid_provider(cost_usd):
    from content_lab_factory.providers.images import GeneratedImage, PlaceholderImageProvider

    class Paid(PlaceholderImageProvider):
        name = "fake-paid"
        model = "gemini-nano-banana-2.1"

        def estimate_usd(self, count=1):
            return cost_usd * count

        def generate(self, prompt, **kw):
            img = super().generate(prompt, **kw)
            return GeneratedImage(
                png=img.png, provider=self.name, model=self.model, cost_usd=cost_usd
            )

    return Paid()


def test_reel_never_goes_over_its_limit(config):
    from content_lab_factory.factory import Factory

    f = Factory.build(config, image_provider=_paid_provider(0.0336))  # ~2.7p a picture
    t = f.templates.create(name="Fast POV", spec=FAST)
    [first] = f.line.queue(template_id=t["id"])
    f.line.wait_idle()
    reel = f.line.require(first)
    assert reel["status"] == "ready", reel["error"]
    assert 0 < reel["cost_gbp"] <= 0.10
    # The next reel reuses the pictures the first one paid for.
    [second] = f.line.queue(template_id=t["id"])
    f.line.wait_idle()
    assert f.line.require(second)["cost_gbp"] < reel["cost_gbp"]
    status = f.spend.status().as_dict()
    assert status["reel_cap_gbp"] == 0.10 and status["reels_made"] == 2
    assert status["top_reel_gbp"] <= 0.10
    f.db.close()


def test_reel_stops_rather_than_overspend(config):
    from content_lab_factory.factory import Factory

    f = Factory.build(config, image_provider=_paid_provider(0.0336))
    f.spend.set_reel_cap(0.03)  # room for one picture per reel
    t = f.templates.create(name="Fast POV", spec=FAST)
    [first] = f.line.queue(template_id=t["id"])
    f.line.wait_idle()
    # The page's starter set never lets one job go past the per-reel limit: the reel's own
    # spend plus starter pictures bought for it stay inside it (real-key QA found 10.6p).
    st = f.spend.status()
    assert f.spend.spent_on(first) + st.setup_gbp <= 0.03 + 1e-9
    # Once the starter set exists, a reel that would need more stops instead.
    f.spend.set_reel_cap(0.0)
    f.db.execute("UPDATE assets SET status = 'retired' WHERE kind IN ('scene', 'background')")
    [second] = f.line.queue(template_id=t["id"])
    f.line.wait_idle()
    reel = f.line.require(second)
    assert f.spend.spent_on(second) == 0
    assert reel["status"] == "failed" and "limit" in reel["error"]
    f.db.close()


def test_a_down_image_service_falls_back_to_the_bank(config):
    from content_lab_factory.factory import Factory
    from content_lab_factory.providers.images import ImageProviderError, PlaceholderImageProvider

    class Down(PlaceholderImageProvider):
        name = "fake-paid"

        def generate(self, prompt, **kw):
            raise ImageProviderError("503 high demand")

    f = Factory.build(config, image_provider=PlaceholderImageProvider())
    for i in range(3):
        f.maker.make(kind="scene", description=f"s{i}", tags=["zzz"], status="approved")
    f.maker.provider = Down()
    t = f.templates.create(name="Fast POV", spec=FAST)
    [reel_id] = f.line.queue(template_id=t["id"], run=False)
    reel = f.line.make(reel_id)
    assert reel["status"] == "ready", reel["error"]
    used = {p["asset_id"] for b in reel["recipe"]["beats"] for p in b["parts"]}
    assert len(used) == 3  # three different pictures from the bank
    f.db.close()


def test_places_past_the_starter_set_are_not_bought(config):
    from content_lab_factory.factory import Factory

    f = Factory.build(config, image_provider=_paid_provider(0.0366))
    for i in range(3):
        f.maker.make(kind="background", description=f"p{i}", tags=["zzz"], status="approved")
    t = f.templates.create(name="Fast POV", spec=FAST)
    [reel_id] = f.line.queue(template_id=t["id"], run=False)
    reel = f.line.make(reel_id)
    assert reel["status"] == "ready", reel["error"]
    assert len(f.bank.list(kind="background")) == 3
    assert len(f.bank.list(kind="scene")) == 3
    assert reel["cost_gbp"] <= 0.10
    f.db.close()


def test_stand_ins_never_guide_a_real_picture(config):
    from content_lab_factory.factory import Factory
    from content_lab_factory.providers.images import PlaceholderImageProvider

    f = Factory.build(config, image_provider=PlaceholderImageProvider())
    t = f.templates.create(name="Fast POV", spec=FAST)
    stand_ins = {
        f.maker.make(kind="background", description=s, tags={"setting": [s]}, status="approved")[
            "id"
        ]
        for s in ("hotel", "car", "cafe")
    }
    f.maker.provider = _paid_provider(0.0336)
    [reel_id] = f.line.queue(template_id=t["id"], run=False)
    reel = f.line.make(reel_id)
    assert reel["status"] == "ready", reel["error"]
    scenes = f.bank.list(kind="scene")
    assert scenes
    assert not any(stand_ins & set(s["provenance"].get("source_asset_ids") or []) for s in scenes)
    f.db.close()


def test_castless_scenes_buy_no_place_and_carry_no_stray_people(factory):
    spec = FAST.model_copy(deep=True)
    spec.cast = []
    for beat in spec.beats:
        beat.shot.route = "scene_still"
        beat.shot.cast_roles = []
    t = factory.templates.create(name="Drawn, nobody in it", spec=spec)
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    reel = factory.line.make(reel_id)
    assert reel["status"] == "ready", reel["error"]
    # Only scene pictures: no "place" reference was bought alongside each one.
    assert factory.bank.list(kind="background") == []
    assert all(not b["shot"]["cast_roles"] for b in reel["plan"]["beats"])
