"""Offline phone recordings, including a short swipe and a return to a previous reel."""

import subprocess
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from content_lab_factory import scroll, server
from content_lab_factory.eyes import ReelReading


def _swipe(old, new):
    """The next reel pushes the last one up, as on a phone."""
    out = []
    for y in (20, 90, 160):
        picture = old.copy()
        picture.paste(old, (0, -y))
        picture.paste(new, (0, 200 - y))
        out.append(picture)
    return out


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
        "10",
        "-i",
        "pipe:0",
        "-c:v",
        "mpeg4",
        str(movie),
    ]
    reel = lambda *colours: [Image.new("RGB", (100, 200), c) for c in colours]
    # Red darkens over two seconds, then cuts to green inside the same reel.
    red = reel(*["red"] * 10, *[(240, 10, 0)] * 10, *[(229, 20, 0)] * 8, *["green"] * 6)
    blue = reel(*["blue"] * 30)
    again = reel(*["red"] * 12)
    pictures = [*red, *_swipe(red[-1], blue[0]), *blue, *_swipe(blue[-1], again[0]), *again]
    subprocess.run(cmd, input=b"".join(p.tobytes() for p in pictures), check=True)
    monkeypatch.setattr(server, "factory", lambda: factory)
    monkeypatch.setattr(scroll._pool, "submit", lambda fn, *args: fn(*args))
    monkeypatch.setattr(factory.writer.claude, "enabled", True)
    reader = Mock(
        return_value=ReelReading(
            is_reel=True,
            likes="2.3K",
            comments="",
            hook_text="Secret quote",
            first_frame="A hand lifts a pan lid under the words SECRET QUOTE",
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
            assert "secret quote" not in str(reading).lower()
            assert reading["hook_text"] == ""  # never counted as a hook somebody wrote
        with Image.open(factory.eyes.path(rows[-1]["id"])) as sheet:
            assert sheet.size == (1520, 800)
            assert sheet.getpixel((440, 500))[0] < 10
            assert sheet.getpixel((1480, 500))[0] > 220
            reds = [sheet.getpixel((x, 200))[0] for x in [200, 680, 1160]]
            assert reds[0] > reds[1] > reds[2]


def _reader(factory, usd):
    """Stands in for Claude: writes the real cost of a reading, as the writer does."""

    def read(**kw):
        factory.spend.record(
            provider="anthropic",
            model=kw["model"],
            purpose=kw["purpose"],
            cost_usd=usd,
            subject=kw["subject"],
        )
        return ReelReading(is_reel=True)

    return Mock(side_effect=read)


def test_daily_limit_and_pause_apply_to_retries(factory, image_file, monkeypatch):
    monkeypatch.setattr(factory.writer.claude, "enabled", True)
    sdk = Mock()
    monkeypatch.setattr(factory.writer.claude, "_client", sdk)
    factory.spend.set_paused(True)
    path = image_file("sheet.jpg")
    row = scroll.read_confirmed(factory.eyes, path)
    assert row["status"] == "waiting"
    factory.spend.set_paused(False)
    reader = _reader(factory, 0.03 / factory.spend.usd_to_gbp)
    monkeypatch.setattr(factory.writer, "structured", reader)
    assert scroll.read_confirmed(factory.eyes, path)["status"] == "read"
    assert scroll.read_confirmed(factory.eyes, path)["status"] == "read"
    assert "3p" in factory.eyes.reread(row["id"], run=False)["error"]
    reader.assert_called_once()
    assert not sdk.mock_calls


def test_recordings_share_the_3p_with_other_learning(factory, image_file, monkeypatch):
    monkeypatch.setattr(factory.writer.claude, "enabled", True)
    reader = _reader(factory, 0.0005)
    monkeypatch.setattr(factory.writer, "structured", reader)
    assert scroll.read_confirmed(factory.eyes, image_file("a.jpg"))["status"] == "read"
    # The real cost counts, not the larger amount held back before each reading.
    assert factory.spend.learning_today() == pytest.approx(factory.spend.to_gbp(0.0005))
    factory.spend.record(
        provider="gemini",
        model="gemini-3.1-flash-lite",
        purpose="feed_watch",
        cost_usd=0.029 / factory.spend.usd_to_gbp,
        subject="FEED_other",
    )
    blocked = scroll.read_confirmed(factory.eyes, image_file("b.jpg", (700, 900)))
    assert blocked["status"] == "waiting" and "3p" in blocked["error"]
    reader.assert_called_once()


def test_a_restart_deletes_a_half_scanned_recording(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    with TestClient(server.app) as client:
        token = client.post("/scroll").json()["id"]
        client.post(f"/scroll/{token}/chunk?offset=0", files={"file": b"private"})
        movie = scroll._jobs[token].movie
        assert movie.exists()
        assert scroll.workspace(factory.config.data_dir) in movie.parents
    with TestClient(server.app):  # the app starts again
        assert not movie.exists()
