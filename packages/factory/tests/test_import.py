from __future__ import annotations

import subprocess

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import server


@pytest.fixture()
def mp4(tmp_path):
    path = tmp_path / "quick.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=0xd9b38c:s=1080x1920:d=4",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=330:duration=4",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(path),
        ],
        check=True,
    )
    return path


def _approved_page(factory):
    page = factory.pages.create("@lovedripworld")
    factory.pages.set_dna(page["id"], {"niche": "couples", "hashtags": ["#lovedrip"]})
    factory.pages.approve_dna(page["id"])
    return page


def test_quick_reel_into_pilot_queue(factory, mp4, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "factory", lambda: factory)
    client = TestClient(server.app)
    page = _approved_page(factory)
    with mp4.open("rb") as fh:
        r = client.post(
            "/reels/import",
            data={
                "hook": "He kept the receipt from our first date",
                "caption": "Some men just remember 🤍\n\n#couplegoals #softlife",
                "page_id": page["id"],
                "export_id": "abc",
            },
            files={"file": ("quick.mp4", fh, "video/mp4")},
        )
    assert r.status_code == 201, r.text
    reel = r.json()
    assert reel["status"] == "ready" and reel["page_id"] == page["id"]
    detail = client.get(f"/reels/{reel['id']}").json()
    assert detail["template_name"] == "Quick Reel"
    assert detail["plan"]["hashtags"] == ["#couplegoals", "#softlife"]
    assert detail["plan"]["captions"] == ["Some men just remember 🤍"]
    assert client.get(f"/reels/{reel['id']}/package").status_code == 200
    assert client.get(f"/reels/{reel['id']}/cover").status_code == 200
    # It counts as one of today's reels, so filling today only adds the rest.
    day = factory.pilot.day(page["id"])
    assert [x["id"] for x in day] == [reel["id"]]
    # Same review flow as factory reels.
    assert client.patch(f"/reels/{reel['id']}", json={"status": "approved"}).status_code == 200

    bad = tmp_path / "not-video.mp4"
    bad.write_text("nope")
    with bad.open("rb") as fh:
        r = client.post(
            "/reels/import", data={"hook": "x"}, files={"file": ("n.mp4", fh, "video/mp4")}
        )
    assert r.status_code == 422


def test_import_needs_approved_page(factory, mp4, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    client = TestClient(server.app)
    page = factory.pages.create("@lovedripworld")
    with mp4.open("rb") as fh:
        r = client.post(
            "/reels/import",
            data={"hook": "x", "page_id": page["id"]},
            files={"file": ("q.mp4", fh, "video/mp4")},
        )
    assert r.status_code == 409
