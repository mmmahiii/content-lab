"""A rejected upload must not start any paid work."""

from unittest.mock import Mock

from fastapi.testclient import TestClient

from content_lab_factory import server


def test_eyes_validates_the_whole_upload_before_scheduling(factory, image_file, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    submit = Mock()
    monkeypatch.setattr(factory.eyes._pool, "submit", submit)
    png = image_file().read_bytes()
    good = ("files", ("ok.png", png, "image/png"))
    with TestClient(server.app) as client:
        for invalid in ("broken.png", "movie.mp4", "phone.heic"):
            bad = ("files", (invalid, b"not an image", "application/octet-stream"))
            response = client.post("/eyes/screenshots", files=[good, bad])
            assert response.status_code == 422
            assert factory.eyes.list() == []
        too_many = client.post("/eyes/screenshots", files=[good] * 21)
        assert too_many.status_code == 422 and "20" in too_many.json()["detail"]
        assert not factory.eyes.list()
        submit.assert_not_called()

        # A duplicate or another press on Read while queued should not cost extra.
        response = client.post("/eyes/screenshots", files=[good] * 20)
        assert response.status_code == 201
        ids = {row["id"] for row in response.json()["added"]}
        assert len(ids) == 1
        sid = ids.pop()
        assert client.post(f"/eyes/sightings/{sid}/read").json()["status"] == "reading"
        submit.assert_called_once()
        factory.eyes._read_safely(sid)
        assert factory.eyes.require(sid)["status"] == "waiting"
        assert client.post(f"/eyes/sightings/{sid}/read").json()["status"] == "reading"
        assert submit.call_count == 2


def test_eyes_rejects_one_truncated_jpeg_before_reading_the_other_file(
    factory, image_file, monkeypatch
):
    monkeypatch.setattr(server, "factory", lambda: factory)
    submit = Mock()
    monkeypatch.setattr(factory.eyes._pool, "submit", submit)
    png = image_file().read_bytes()
    jpeg = image_file("phone.jpg").read_bytes()
    files = [
        ("files", ("ok.png", png, "image/png")),
        ("files", ("missing-end.jpg", jpeg[:-128], "image/jpeg")),
    ]
    with TestClient(server.app) as client:
        response = client.post("/eyes/screenshots", files=files)
    assert response.status_code == 422 and "File 2" in response.json()["detail"]
    assert not factory.eyes.list()
    submit.assert_not_called()


def test_reupload_matches_pictures_saved_on_windows(factory, image_file, monkeypatch):
    submit = Mock()
    monkeypatch.setattr(factory.eyes._pool, "submit", submit)
    screenshot = image_file()
    first = factory.eyes.add_screenshot(screenshot)
    assert first["file"].startswith("eyes/")
    windows_path = first["file"].replace("/", "\\")
    factory.db.execute("UPDATE sightings SET file = ? WHERE id = ?", (windows_path, first["id"]))
    assert factory.eyes.add_screenshot(screenshot)["id"] == first["id"]
    submit.assert_called_once()
