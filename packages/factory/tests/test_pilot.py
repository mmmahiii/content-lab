from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.pilot import dna as dna_mod
from content_lab_factory.pilot.pages import PageError
from content_lab_factory.reels.spec import SOFT_LUXURY_POV

FAST = SOFT_LUXURY_POV.model_copy(deep=True)
for beat in FAST.beats:
    beat.seconds = 1.2
FAST.min_seconds, FAST.max_seconds = 3, 5

CAPTIONS = """He still opens the door every time 🤍 #couplegoals #softlife #lovedrip

---

Sunday reset with my favourite person #softlife #couplegoals

---

POV: he planned the whole day #lovedrip #couplegoals"""


def _page_ready(factory, image_file, target=3):
    page = factory.pages.create("@LoveDripWorld", daily_target=target)
    assert page["handle"] == "@lovedripworld"
    assert factory.pages.add_captions(page["id"], CAPTIONS) == 3
    factory.pages.add_source(page["id"], kind="screenshot", file=image_file("grid.png"))
    dna, source = factory.pages.extract_dna(page["id"])
    assert source == "built-in"
    assert "couplegoals" in dna["niche_tags"] and "#couplegoals" in dna["hashtags"]
    dna |= {
        "niche": "Soft-luxury couples fashion",
        "personas": [
            {"role": "Girlfriend", "name": "Mila", "archetype": "quiet fashionable girlfriend"},
            {"role": "boyfriend", "name": "Theo", "archetype": "soft-luxury boyfriend"},
        ],
        "off_limits": ["cheating"],
    }
    factory.pages.set_dna(page["id"], dna)
    with pytest.raises(PageError):
        factory.pilot.fill(page["id"], run=False)  # DNA not approved yet
    factory.pages.approve_dna(page["id"])
    cast = factory.pages.cast_from_dna(page["id"])
    assert [c["id"] for c in cast] == ["PERSON_001", "PERSON_002"]
    assert cast[0]["profile"]["role_in_template"] == "girlfriend"
    assert factory.pages.cast_from_dna(page["id"]) == []  # no duplicates
    with pytest.raises(PageError):
        factory.pages.update_character("PERSON_001", status="approved")  # no reference yet
    for c in cast:
        factory.pages.make_reference(c["id"])
        factory.pages.update_character(c["id"], status="approved")
    template = factory.templates.create(name="Fast POV", spec=FAST)
    factory.pages.update(page["id"], template_id=template["id"])
    return factory.pages.require(page["id"])


def test_dna_rough_draft_and_clean():
    d = dna_mod.rough_draft(handle="@x", captions=["a b #One #two", "c #one"], notes=[])
    assert d.hashtags[0] == "#one" and d.open_questions
    cleaned = dna_mod.clean(
        dna_mod.PageDNA(niche="x", niche_tags=["Soft Life!"], hashtags=["fun", "#A b"])
    )
    assert cleaned.niche_tags == ["soft_life"] and cleaned.hashtags == ["#fun", "#ab"]


def test_pilot_day_post_and_results(factory, image_file, short_pov_preview):
    page = _page_ready(factory, image_file, target=2)
    ids = factory.pilot.fill(page["id"], run=False)
    assert len(ids) == 2 and factory.pilot.fill(page["id"], run=False) == []
    first = factory.line.make(ids[0])
    assert first["status"] == "ready", first["error"]
    # The cast was used: character pictures are tied to the page's people.
    plan_prompt_cast = {c["id"] for c in factory.pages.characters(page["id"])}
    scenes = factory.bank.list(kind="scene", page_id=page["id"])
    assert scenes and any(s["cast_ids"] for s in scenes)
    assert all(set(s["cast_ids"]) <= plan_prompt_cast for s in scenes)
    assert "#lovedrip" in first["plan"]["hashtags"] or "#couplegoals" in first["plan"]["hashtags"]

    # Kill the second one: filling again makes a replacement.
    factory.line.make(ids[1])
    factory.line.set_status(ids[1], "killed")
    [replacement] = factory.pilot.fill(page["id"], run=False)
    assert replacement not in ids

    with pytest.raises(PageError):
        factory.pilot.mark_posted(ids[0])  # not approved yet
    factory.line.set_status(ids[0], "approved")
    with pytest.raises(PageError):
        factory.pilot.mark_posted(ids[0], post_url="https://example.com/x")
    posted_at = (datetime.now(UTC) - timedelta(hours=50)).isoformat()
    reel = factory.pilot.mark_posted(
        ids[0], post_url="https://www.instagram.com/reel/abc/", posted_at=posted_at
    )
    assert reel["status"] == "posted"
    status = factory.pilot.status(page["id"])
    assert status["pilot_start"] and status["posted"] == 1 and status["goal"] == 14
    assert [d["id"] for d in status["results_due"]] == [ids[0]]

    result = factory.pilot.add_result(
        ids[0], {"views": "1200", "shares": 14, "follows": 9, "avg_watch_seconds": 1.8}
    )
    assert result["views"] == 1200 and result["retention_pct"] > 0
    assert result["hours_after_post"] >= 49
    status = factory.pilot.status(page["id"])
    assert status["recorded"] == 1 and not status["results_due"]
    table = factory.pilot.results_table(page["id"])
    assert table["measured"] == 1 and table["averages"]["views"] == 1200
    with pytest.raises(Exception):  # noqa: B017 - posted reels stay posted
        factory.line.set_status(ids[0], "killed")


def test_paused_page_blocks(factory, image_file):
    page = _page_ready(factory, image_file)
    factory.pages.update(page["id"], status="paused")
    with pytest.raises(PageError):
        factory.pilot.fill(page["id"], run=False)


def test_pilot_endpoints(factory, image_file, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    client = TestClient(server.app)
    r = client.post("/pages", json={"handle": "lovedripworld"})
    assert r.status_code == 201
    pid = r.json()["id"]
    assert client.post("/pages", json={"handle": "@lovedripworld"}).status_code == 409
    r = client.post(f"/pages/{pid}/sources", data={"kind": "captions", "text": CAPTIONS})
    assert r.json()["added"] == 3
    with image_file("s.png").open("rb") as fh:
        r = client.post(
            f"/pages/{pid}/sources", data={"kind": "screenshot"}, files={"file": ("s.png", fh)}
        )
    assert r.status_code == 201
    sid = r.json()["source"]["id"]
    assert client.get(f"/pages/{pid}/sources/{sid}/file").status_code == 200
    assert client.post(f"/pages/{pid}/dna/approve").status_code == 409
    dna = client.post(f"/pages/{pid}/dna/extract").json()["dna"]
    dna["personas"] = [{"role": "girlfriend", "name": "Mila", "archetype": "x"}]
    dna["niche"] = "Soft-luxury couples"
    assert client.put(f"/pages/{pid}/dna", json=dna).status_code == 200
    assert (
        client.post("/reels/batch", json={"template_id": "TPL_001", "page_id": pid}).status_code
        == 409
    )
    assert client.post(f"/pages/{pid}/dna/approve").json()["dna_status"] == "approved"
    [ch] = client.post(f"/pages/{pid}/cast/from-dna").json()["characters"]
    with image_file("ref.png", alpha=True).open("rb") as fh:
        r = client.post(f"/characters/{ch['id']}/references", files={"file": ("ref.png", fh)})
    assert r.status_code == 201
    assert client.patch(f"/characters/{ch['id']}", json={"status": "approved"}).status_code == 200
    page = client.get(f"/pages/{pid}").json()
    assert page["template_name"] and len(page["sources"]) == 4 and page["characters"]
    assert client.get(f"/characters/{ch['id']}").json()["references"]
    assert client.patch(f"/pages/{pid}", json={"status": "paused"}).json()["status"] == "paused"
    assert client.post(f"/pages/{pid}/pilot/fill", json={}).status_code == 409
    client.patch(f"/pages/{pid}", json={"status": "active"})
    status = client.get(f"/pages/{pid}/pilot").json()
    assert status["goal"] == 21 and status["posted"] == 0
    overview = client.get("/overview").json()
    assert "@lovedripworld" in [p["handle"] for p in overview["pages"]]
