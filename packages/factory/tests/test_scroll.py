"""Offline phone recordings, including a short swipe and a return to a previous reel."""

import subprocess
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from content_lab_factory import scroll, server
from content_lab_factory.eyes import ReelReading


@pytest.mark.parametrize("suffix", ["mov", "mp4"])
def test_confirm_recording(factory, tmp_path, monkeypatch, suffix):
    movie = tmp_path / f"phone.{suffix}"
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgb24",
        "-video_size",
        "100x200",
        "-framerate",
        "5",
        "-i",
        "pipe:0",
        "-c:v",
        "mpeg4",
        str(movie),
    ]
    colors = (
        ["red"] * 5
        + [(240, 10, 0)] * 5
        + [(229, 20, 0)] * 4
        + ["green"] * 2
        + ["blue"] * 15
        + ["red"] * 6
    )
    subprocess.run(
        cmd, input=b"".join(Image.new("RGB", (100, 200), c).tobytes() for c in colors), check=True
    )
    monkeypatch.setattr(server, "factory", lambda: factory)
    monkeypatch.setattr(scroll._pool, "submit", lambda fn, *args: fn(*args))
    monkeypatch.setattr(factory.writer.claude, "enabled", True)
    reader = Mock(
        return_value=ReelReading(
            is_reel=True,
            likes="2.3K",
            comments="",
            hook_text="Secret quote",
            why_it_works="Reveal the result before showing the steps.",
            niche="cooking",
        )
    )
    monkeypatch.setattr(factory.writer, "structured", reader)
    with TestClient(server.app) as client:
        url = "/scroll/" + client.post("/scroll").json()["id"]
        assert client.post(url + "/read").status_code == 409
        data = movie.read_bytes()
        for offset in range(0, len(data), 1024):
            assert client.post(
                url + f"/chunk?offset={offset}", files={"file": data[offset : offset + 1024]}
            ).is_success
        job = scroll._jobs[url.split("/")[-1]]
        preview = client.post(url + "/scan").json()
        assert preview["stage"] == "ready" and preview["found"] == 2 and preview["pence"] > 0
        assert not job.movie.exists()
        reader.assert_not_called()
        assert not factory.eyes.list()
        result = client.post(url + "/read").json()
        assert result["learned"] == 2 and "error" not in result
        assert client.post(url + "/read").status_code == 409
        assert reader.call_count == 2
        rows = factory.eyes.list()
        assert len(rows) == 2
        for row in rows:
            assert row["source"] == "recording" and row["status"] == "read"
            reading = row["reading"]
            assert reading["likes"] == "2.3K" and reading["comments"] == ""
            assert reading["lesson"].startswith("Reveal")
            assert "Secret quote" not in str(reading)
        with Image.open(factory.eyes.path(rows[-1]["id"])) as sheet:
            assert sheet.size == (1520, 800)
            assert sheet.getpixel((440, 500))[0] < 10
            assert sheet.getpixel((1480, 500))[0] > 220
            reds = [sheet.getpixel((x, 200))[0] for x in [200, 680, 1160]]
            assert reds[0] > reds[1] > reds[2]


def test_daily_limit_and_pause_apply_to_retries(factory, image_file, monkeypatch):
    monkeypatch.setattr(factory.writer.claude, "enabled", True)
    sdk = Mock()
    monkeypatch.setattr(factory.writer.claude, "_client", sdk)
    factory.spend.set_paused(True)
    path = image_file("sheet.jpg")
    row = scroll.read_confirmed(factory.eyes, path)
    assert row["status"] == "waiting"
    factory.spend.set_paused(False)
    monkeypatch.setattr(scroll, "LIMIT", scroll.price(factory.spend))
    reader = Mock(return_value=ReelReading(is_reel=True))
    monkeypatch.setattr(factory.writer, "structured", reader)
    assert scroll.read_confirmed(factory.eyes, path)["status"] == "read"
    assert scroll.read_confirmed(factory.eyes, path)["status"] == "read"
    assert "3p" in factory.eyes.reread(row["id"], run=False)["error"]
    reader.assert_called_once()
    assert not sdk.mock_calls
