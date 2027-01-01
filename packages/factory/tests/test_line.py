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
    row = factory.templates.create(name="Fast POV", spec=FAST)
    factory.db.set_setting(f"template_kind:{row['id']}", "text")
    return row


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
        assert zf.getinfo(f"{reel_id}/reel.mp4").compress_type == zipfile.ZIP_STORED
        assert zf.read(f"{reel_id}/reel.mp4") == (folder / "reel.mp4").read_bytes()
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


def test_second_reel_reuses_parts(factory, short_pov_preview):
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


def test_what_a_check_says_against_a_script_is_a_warning_on_a_finished_reel(factory):
    spec = FAST.model_copy(deep=True)
    spec.avoid = ["the", "he", "i", "nobody", "thing", "his", "kept", "found"]
    t = factory.templates.create(name="Strict", spec=spec)
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    reel = factory.line.make(reel_id)
    assert reel["status"] == "needs_look" and "off-limits" in reel["error"]
    assert (factory.config.files_dir / reel["package_dir"] / "reel.mp4").exists()
    assert {f["severity"] for f in reel["qa"]["findings"] if f["check"] == "off_limits"} == {"warning"}
    # Whoever reads the warning can still choose to post it.
    assert factory.line.set_status(reel_id, "approved")["status"] == "approved"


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


def test_half_made_reels_resume_after_a_restart(factory, config, short_pov_preview):
    from content_lab_factory.factory import Factory
    from content_lab_factory.providers.images import PlaceholderImageProvider

    t = _template(factory)
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    factory.db.execute("UPDATE reels SET status = 'rendering' WHERE id = ?", (reel_id,))
    again = Factory.build(config, image_provider=PlaceholderImageProvider(), resume=False)
    assert again.line.require(reel_id)["status"] == "queued"
    assert again.line.make(reel_id)["status"] == "ready"
    again.db.close()


def test_failed_reel_cannot_sneak_back_to_approval(factory, short_pov_preview):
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


def test_reel_draws_missing_places_at_the_monthly_cap(config, short_pov_preview):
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
    assert reel["status"] == "ready", reel["error"]
    assert any(d["decision"] == "draw" for b in reel["recipe"]["beats"] for d in b["decisions"])
    status = f.spend.status()
    assert status.spent_gbp <= status.cap_gbp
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


def test_reel_never_goes_over_its_limit(config, short_pov_preview):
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


def test_reel_draws_instead_of_overspending(config, short_pov_preview):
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
    # Without a usable bank or any budget, every new shot should be drawn locally.
    f.spend.set_reel_cap(0.0)
    f.db.execute("UPDATE assets SET status = 'retired' WHERE kind IN ('scene', 'background')")
    [second] = f.line.queue(template_id=t["id"])
    f.line.wait_idle()
    reel = f.line.require(second)
    assert f.spend.spent_on(second) == 0
    assert reel["status"] == "ready", reel["error"]
    assert all(b["decisions"][-1]["decision"] == "draw" for b in reel["recipe"]["beats"])
    assert any(f["check"] == "assets" for f in reel["qa"]["findings"])
    f.db.close()


def test_a_down_image_service_falls_back_to_the_bank(config, short_pov_preview):
    from content_lab_factory.factory import Factory
    from content_lab_factory.providers.images import ImageProviderError, PlaceholderImageProvider

    class Down(PlaceholderImageProvider):
        name = "fake-paid"

        def generate(self, prompt, **kw):
            raise ImageProviderError("503 high demand")

    f = Factory.build(config, image_provider=PlaceholderImageProvider())
    # Shares the mood of the shots but not the place: close enough only when nothing new
    # can be made. The unrelated pictures must never be used.
    near = {
        f.maker.make(
            kind="scene", description=f"s{i}", tags={"mood": ["warm"]}, status="approved"
        )["id"]
        for i in range(3)
    }
    for i in range(3):
        f.maker.make(kind="scene", description=f"u{i}", tags=["zzz"], status="approved")
    f.maker.provider = Down()
    t = f.templates.create(name="Fast POV", spec=FAST)
    [reel_id] = f.line.queue(template_id=t["id"], run=False)
    reel = f.line.make(reel_id)
    assert reel["status"] == "ready", reel["error"]
    used = {p["asset_id"] for b in reel["recipe"]["beats"] for p in b["parts"]}
    assert used == near  # three different, related pictures from the bank
    f.db.close()


def test_places_past_the_starter_set_are_not_bought(config, short_pov_preview):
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


def test_stand_ins_never_guide_a_real_picture(config, short_pov_preview):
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


def test_castless_scenes_buy_no_place_and_carry_no_stray_people(factory, short_pov_preview):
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


def test_ten_reels_finish_after_eight_wait_for_gemini(factory, monkeypatch):
    from unittest.mock import Mock

    from content_lab_factory.providers.images import GeminiImageProvider
    from content_lab_factory.reels import line

    # Keep the real queue, planning, asset resolution, spending and packaging.
    # Skip encoding and media inspection, covered by test_make_reel_end_to_end.
    monkeypatch.setattr(
        line, "render_reel", lambda cuts, captions, path, **kw: path.write_bytes(b"mock video")
    )
    monkeypatch.setattr(line.qa, "check_media", lambda *a, **kw: ([], {}))
    monkeypatch.setattr(line.frame_check, "inspect", lambda *a, **kw: ([], {}))
    monkeypatch.setattr(factory.line, "_soundtrack", lambda *a, **kw: (None, {}))
    # The offline planner comes with six hooks. Give it enough for ten distinct scripts.
    for hook in ("A rainy commute", "Our secret garden", "Half a croissant", "Dinner for two"):
        factory.bank.create(kind="hook", title=hook, text=hook)
    delayed = []
    original = factory.maker.provider
    client = Mock()
    client.interactions.create.side_effect = RuntimeError("429 resource_exhausted")
    busy = GeminiImageProvider("unused", factory.config.image_model, client=client)
    busy.BUSY_WAITS_S = (0, 0)
    factory.maker.provider = busy

    def delay(reel_id):
        delayed.append(reel_id)

    monkeypatch.setattr(factory.line, "_retry_later", delay)
    template_id = _template(factory)["id"]
    ids = factory.line.queue(template_id=template_id, count=8)
    factory.line.wait_idle()
    assert sorted(delayed) == ids
    factory.maker.provider = original
    ids.extend(factory.line.queue(template_id=template_id, count=2))
    factory.line.wait_idle()
    assert len({factory.line.require(i)["plan"]["hook"] for i in ids}) == 10
    assert client.interactions.create.call_count >= 8 * 3
    assert factory.spend.reserved_gbp() == 0
    for reel_id in delayed:
        row = factory.line.require(reel_id)
        assert row["status"] == "queued" and row["error"] == "Gemini busy, retrying"
    for i in ids[8:]:
        assert factory.line.require(i)["status"] == "ready", factory.line.require(i)["error"]

    monkeypatch.setattr(line, "plan_reel", Mock(side_effect=AssertionError("bought another plan")))
    for reel_id in delayed:
        factory.line._pool.submit(factory.line._retry_if_waiting, reel_id)
    factory.line.wait_idle()
    for reel_id in ids:
        row = factory.line.require(reel_id)
        assert row["status"] == "ready", (row["error"], row["qa"])
        assert row["error"] is None and row["package_dir"]


def test_busy_requeues_wait_longer_each_time(factory, monkeypatch):
    from content_lab_factory.reels import line

    waits = []

    class Timer:
        def __init__(self, seconds, *a, **kw):
            waits.append(seconds / 60)

        def start(self):
            pass

    monkeypatch.setattr(line.threading, "Timer", Timer)
    for _ in range(7):
        factory.line._retry_later("REEL_X")
    assert waits == [1, 2, 5, 10, 15, 15, 15]


def test_reel_0018_stock_misses_nearly_beat_and_budget_is_tight(factory, monkeypatch):
    from content_lab_factory.reels import line
    from content_lab_factory.reels.clips import ClipSource
    from content_lab_factory.reels.cooking import COOKING_LIBRARY

    spec = dict(COOKING_LIBRARY)["5-minute timeline"].model_copy(deep=True)
    template = factory.templates.create(name="Nearly", spec=spec)
    factory.maker.provider = _paid_provider(0.06)  # one picture fits, two would fit without script
    monkeypatch.setitem(factory.config.env, "PIXABAY_API_KEY", "fake")
    monkeypatch.setattr(ClipSource, "from_stock", lambda *a, **kw: None)
    monkeypatch.setattr(line, "render_reel", lambda c, t, path, **kw: path.write_bytes(b"movie"))
    monkeypatch.setattr(line.qa, "check_media", lambda *a, **kw: ([], {}))
    monkeypatch.setattr(line.frame_check, "inspect", lambda *a, **kw: ([], {"frames": 6}))
    monkeypatch.setattr(factory.line, "_soundtrack", lambda *a, **kw: (None, {}))
    [rid] = factory.line.queue(template_id=template["id"], brief={"kind": "real"}, run=False)
    factory.spend.record(
        provider="test", model="fake", purpose="plan_reel", subject=rid, cost_usd=0.02
    )
    reel = factory.line.make(rid)
    assert reel["status"] == "ready", reel["error"]
    beats = reel["recipe"]["beats"]
    assert beats[2]["role"] == "nearly"
    assert beats[2]["decisions"][0]["decision"] == "reuse"
    assert beats[3]["decisions"][-1]["decision"] == "draw"
    assert 0 < reel["cost_gbp"] <= 0.10
    assert factory.spend.status().blocked_calls == factory.spend.reserved_gbp() == 0
    assert sum(r["purpose"] == "make_asset" for r in factory.spend.ledger()) == 1


def test_a_reel_the_art_director_missed_is_never_ready(factory, monkeypatch):
    t = _template(factory)
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    monkeypatch.setattr(
        factory.line, "_designed", lambda *a, **k: {"rendered": False, "weaker": "no answer"}
    )
    reel = factory.line.make(reel_id)
    assert reel["status"] == "needs_look"
    assert "simpler built-in design" in reel["error"] and "no answer" in reel["error"]
    assert not reel["qa"]["postable"]


def test_a_still_or_voiceless_animation_is_never_ready(factory, monkeypatch) -> None:
    """REEL_0039 was marked ready with five stills and no voice."""

    from content_lab_factory.providers import voice

    template = _template(factory)
    made = {"rendered": False, "kind": "animation", "still_scenes": [0]}
    monkeypatch.setattr(factory.line, "_designed", lambda *a, **k: dict(made))
    monkeypatch.setattr(voice, "build_voice", lambda _c: object())
    monkeypatch.setattr(factory.line, "_narrate", lambda plan, *a, **k: [None] * len(plan.beats))
    [reel_id] = factory.line.queue(
        template_id=template["id"], brief={"kind": "animation"}, run=False
    )
    reel = factory.line.make(reel_id)
    assert reel["status"] == "needs_look"
    blocked = {f["check"] for f in reel["qa"]["findings"] if f["severity"] == "blocker"}
    assert {"animation", "narration"} <= blocked


def test_every_reel_says_what_kind_it_is() -> None:
    from content_lab_factory.server import _reel_kind

    row = {"id": "R", "template_id": "T", "recipe": {"design": {"kind": "animation"}}}
    assert _reel_kind(row, {"T": "text"}) == "animation"
    assert _reel_kind({**row, "recipe": {}}, {"T": "text"}) == "text"
    assert _reel_kind({**row, "recipe": {}}, {"T": "text", "R": "real"}) == "real"
    assert _reel_kind({**row, "recipe": {}, "template_id": None}, {}) is None


def test_a_finished_video_with_a_fault_is_for_a_person_to_judge(factory, monkeypatch, short_pov_preview):
    from content_lab_factory.reels import qa
    from content_lab_factory.reels.planner import Finding

    t = _template(factory)
    quiet = [Finding("sound", "blocker", "sound is near silent (-60 dB)")]
    monkeypatch.setattr(qa, "check_media", lambda *a, **k: (quiet, {"duration": 8.0}))
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    reel = factory.line.make(reel_id)
    assert reel["status"] == "needs_look" and "near silent" in reel["error"] and reel["package_dir"]
    assert factory.line.set_status(reel_id, "ready")["status"] == "needs_look"
