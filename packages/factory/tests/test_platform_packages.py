import io
import json
import subprocess
from zipfile import ZipFile

from fastapi.testclient import TestClient
from PIL import Image

from content_lab_factory import platform_packages as kits
from content_lab_factory import server


def test_limits():
    for platform, (limit, *_) in kits.PROFILES.items():
        plan = {"captions": ["🎬" * 6000], "hook": "<hi>" * 300, "hashtags": ["#video"] * 100}
        files = kits.copy_for(plan, platform)
        assert len(files["caption.txt"].encode()) <= limit
        assert files["caption.txt"].endswith(files["hashtags.txt"])
        assert "<" not in files.get("title.txt", "")
        assert len(files.get("title.txt", "")) <= 100


def test_packages(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    client = TestClient(server.app)
    folder = factory.config.files_dir / "reels/R1"
    folder.mkdir(parents=True)
    video = folder / "reel.mp4"
    subprocess.run(
        [
            factory.config.ffmpeg_bin,
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=270x480:rate=10:duration=2",
            str(video),
        ],
        check=True,
    )
    plan = {
        "captions": ["One", "Two", "Three"],
        "hook": "Opening",
        "beats": [{"say": "Narration"}],
        "hashtags": ["#lake"],
    }
    factory.db.execute(
        """INSERT INTO reels (id,status,plan,package_dir,created_at,updated_at)
        VALUES ('R1','ready',?,'reels/R1','now','now')""",
        (json.dumps(plan),),
    )
    monkeypatch.setattr(kits, "read_boxes", lambda _: [(450, 400, 5, 20)])
    covers = set()
    for platform, caption in zip(kits.PROFILES, plan["captions"], strict=True):
        response = client.get("/reels/R1/platform/" + platform)
        assert response.status_code == 200, response.text[:100]
        assert ("WARNING" in response.headers["x-text-check"]) == (platform != "instagram")
        with ZipFile(io.BytesIO(response.content)) as files:
            assert files.read("reel.mp4") == video.read_bytes()
            assert caption in files.read("caption.txt").decode()
            assert b"#lake" in files.read("hashtags.txt")
            assert ("title.txt" in files.namelist()) == (platform == "shorts")
            cover = files.read("cover.jpg")
            covers.add(cover)
            assert Image.open(io.BytesIO(cover)).size == (
                (420, 654) if platform == "instagram" else (540, 960)
            )
    assert len(covers) == 3
    assert client.get("/reels/R1/platform/other").status_code == 404
