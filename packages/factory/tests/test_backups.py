from content_lab_factory.backups import Backups
from content_lab_factory.db import Database


def test_live_restore(tmp_path):
    db = Database(tmp_path / "factory.db")
    b = Backups(db, tmp_path)
    keys = tmp_path / "keys.json"
    keys.write_text("secret")
    media = tmp_path / "files" / "reels" / "R1"
    media.mkdir(parents=True)
    video = media / "reel.mp4"
    video.write_bytes(b"original")
    (media / "R1.zip").touch()
    db.execute("insert into settings values ('test','old')")
    first = b.save(True)
    assert b.save(True) == first
    assert not list(b.folder.rglob("keys.json"))
    assert not list(b.folder.rglob("*.zip"))
    for _ in range(6):
        b.save()
    db.execute("update settings set value='new'")
    video.write_bytes(b"new")
    b.restore(first[0])
    assert len(b.names()) == 7
    assert db.scalar("select value from settings where key='test'") == "old"
    assert video.read_bytes() == b"original"
    assert (media / "R1.zip").is_file()
    assert keys.read_text() == "secret"
    b.restore(b.names()[0])
    assert db.scalar("select value from settings where key='test'") == "new"
    assert video.read_bytes() == b"new"
    db.close()
