import json
import os
import subprocess
import sys
import threading

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import backups, server
from content_lab_factory.backups import BackupError, Backups, finish_interrupted_restore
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
    assert len(b.names()) == 8  # the seven newest and the one being restored
    assert db.scalar("select value from settings where key='test'") == "old"
    assert video.read_bytes() == b"original"
    assert (media / "R1.zip").is_file()
    assert keys.read_text() == "secret"
    b.restore(b.names()[0])
    assert db.scalar("select value from settings where key='test'") == "new"
    assert video.read_bytes() == b"new"
    db.close()


def _with_file(tmp_path, value="old"):
    db = Database(tmp_path / "factory.db")
    db.set_setting("test", value)
    media = tmp_path / "files" / "assets"
    media.mkdir(parents=True)
    (media / "a.png").write_text(value)
    return db, media / "a.png", Backups(db, tmp_path)


def test_a_backup_taken_while_the_app_writes_is_consistent(tmp_path):
    db, _, b = _with_file(tmp_path)
    folder = tmp_path / "files" / "assets"
    stop = threading.Event()

    def write():
        n = 0
        while not stop.is_set():
            n += 1
            name = f"{n}.png"
            (folder / name).write_text(name)
            with db.tx() as conn:  # two rows that must always agree
                conn.execute("INSERT OR REPLACE INTO settings VALUES ('left', ?)", (str(n),))
                conn.execute("INSERT OR REPLACE INTO settings VALUES ('right', ?)", (str(n),))

    writer = threading.Thread(target=write)
    writer.start()
    try:
        taken = [b.save()[0] for _ in range(5)]
    finally:
        stop.set()
        writer.join()
    for name in taken:
        b.restore(name)
        left = db.get_setting("left")
        assert left == db.get_setting("right")
        for n in range(1, (left or 0) + 1):  # every file the database knows of came back whole
            assert (folder / f"{n}.png").read_text() == f"{n}.png"
    db.close()


@pytest.mark.parametrize("stop_at", ["first move", "second move", "database", "cleaning up"])
def test_the_app_closing_mid_restore_loses_nothing(tmp_path, stop_at):
    """The update script ends the app with taskkill, which can land anywhere in a restore."""

    db, picture, b = _with_file(tmp_path)
    name = b.save()[0]
    db.set_setting("test", "new")
    picture.write_text("new")
    db.close()
    script = f"""
import os, sqlite3, sys
from pathlib import Path
from content_lab_factory import backups
from content_lab_factory.db import Database
root, stop_at = Path(sys.argv[1]), sys.argv[2]
real, rmtree, moves = backups._rename, backups.shutil.rmtree, []
def rename(source, target):
    real(source, target)
    if target.name in ("previous", "files"):
        moves.append(1)
        if stop_at == ["first move", "second move"][len(moves) - 1]:
            os._exit(9)
def cleaning(path, **kw):
    if Path(path).name == "restore-in-progress":
        os.unlink(Path(path) / "token") if stop_at == "cleaning up" else None
        os._exit(9)
    rmtree(path, **kw)
backups._rename = rename
backups.shutil.rmtree = cleaning
db = Database(root / "factory.db")
backups.Backups(db, root).restore({name!r})
"""
    done = subprocess.run([sys.executable, "-c", script, str(tmp_path), stop_at], check=False)
    assert done.returncode == 9
    finish_interrupted_restore(tmp_path)
    db = Database(tmp_path / "factory.db")
    # The database and the media always belong together, on one side or the other.
    expected = "new" if stop_at in ("first move", "second move") else "old"
    assert db.get_setting("test") == expected
    assert picture.read_text() == expected
    assert not list(tmp_path.glob("restore-*"))
    db.close()


@pytest.mark.parametrize("fails", ["_rename", "_rebuild_zips", "_copy"])
def test_a_failed_restore_leaves_the_data_alone(tmp_path, monkeypatch, fails):
    db, picture, b = _with_file(tmp_path)
    name = b.save()[0]
    db.set_setting("test", "new")
    picture.write_text("new")
    real, calls = getattr(backups, fails), []

    def fail(*args):
        calls.append(args)
        # For the moves, only the second one of the swap fails.
        if fails != "_rename" or (args[1].name == "files" and args[0].name == "files"):
            monkeypatch.setattr(backups, fails, real)
            raise OSError("disk full")
        return real(*args)

    monkeypatch.setattr(backups, fails, fail)
    with pytest.raises(OSError, match="disk full"):
        b.restore(name)
    assert db.get_setting("test") == "new"
    assert picture.read_text() == "new"
    assert not list(tmp_path.glob("restore-*"))
    b.restore(name)  # and it works on the next try
    assert picture.read_text() == "old"
    db.close()


def test_a_damaged_backup_is_refused(tmp_path):
    db, picture, b = _with_file(tmp_path)
    name = b.save()[0]
    (b.folder / name / "factory.db").write_bytes(b"not a database" * 100)
    db.set_setting("test", "new")
    with pytest.raises(BackupError, match="damaged"):
        b.restore(name)
    assert db.get_setting("test") == "new"
    assert picture.read_text() == "old"
    db.close()


def test_unchanged_files_take_no_extra_space_and_stay_separate_from_live(tmp_path):
    db, picture, b = _with_file(tmp_path)
    first = b.save()[0]
    second = b.save()[0]
    copies = [b.folder / n / "files/assets/a.png" for n in (first, second)]
    assert os.path.samefile(*copies)
    assert not os.path.samefile(picture, copies[0])
    b.restore(first)
    picture.write_text("edited in place")
    assert [c.read_text() for c in copies] == ["old", "old"]
    db.close()


def test_many_copies_in_one_day_keep_the_earlier_days(tmp_path):
    db, _, b = _with_file(tmp_path)
    name = b.save()[0]
    for day in range(1, 10):
        (b.folder / name).rename(b.folder / f"2020-01-0{day}_10-00-00-000000")
        name = b.save()[0]
    for _ in range(9):
        b.save()
    days = {n[:10] for n in b.names()}
    assert days >= {f"2020-01-0{d}" for d in range(4, 10)}
    assert len(b.names()) == 13
    db.close()


def test_onedrive_does_not_upload_a_week_of_copies(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    inside = tmp_path / "OneDrive" / "Documents" / "content-lab" / ".content-lab"
    assert backups.backup_folder(inside) == tmp_path / "Content Lab backups"
    assert backups.backup_folder(tmp_path / "data") == tmp_path / "data" / "backups"


def test_restore_through_the_app(factory, monkeypatch):
    """Keys stay out, money spent stays spent, numbers aren't reused, models follow the backup."""

    monkeypatch.setattr(server, "factory", lambda: factory)
    client = TestClient(server.app)
    factory.keys.save({"anthropic": "sk-ant-verysecret-0123456789"})
    factory.set_models({"anthropic": "claude-haiku-5-5"})

    def reel(status):
        reel_id = factory.db.next_id("REEL")
        factory.db.execute(
            "INSERT INTO reels(id, status, created_at, updated_at) VALUES (?, ?, 'now', 'now')",
            (reel_id, status),
        )
        return reel_id

    half_made = reel("rendering")
    name = client.post("/backups").json()[0]
    folder = factory.config.data_dir / "backups"
    assert not any(b"verysecret" in p.read_bytes() for p in folder.rglob("*") if p.is_file())

    url = f"/backups/{name}/restore"
    refused = client.post(url, json={"restore": name})
    assert refused.status_code == 409
    assert "being made" in json.dumps(refused.json())

    factory.db.execute("UPDATE reels SET status = 'ready'")
    later = reel("ready")
    factory.set_models({"anthropic": "claude-opus-5-5"})
    factory.db.execute(
        "INSERT INTO spend(at, month, provider, purpose, cost_gbp) VALUES ('t', 'm', 'x', 'y', 5)"
    )
    call = {"provider": "x", "model": "m", "purpose": "learn", "subject": "FEED_1"}
    held = factory.spend.authorize(**call, estimate_gbp=0.01)
    assert client.post(url, json={"restore": name}).status_code == 200
    assert factory.spend.reserved_gbp() == 0.01  # a call running through the restore
    factory.spend.release(held)
    assert factory.line.get(later) is None
    assert factory.line.get(half_made)["status"] == "failed"
    assert factory.db.scalar("SELECT SUM(cost_gbp) FROM spend") == 5
    assert factory.db.next_id("REEL") > later
    assert factory.config.llm_model == factory.writer.claude.model == "claude-haiku-5-5"
    assert factory.keys.saved()
