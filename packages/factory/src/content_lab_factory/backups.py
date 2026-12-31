"""Local snapshots of the database and the media folder, and putting one back.

Only ``factory.db`` and ``files/`` are ever read, so saved API keys (``keys.json``, beside
them) are never in a snapshot.

A restore swaps two things that can't be swapped in one step: the media folder (a rename) and
the database (one SQLite transaction). The database carries a token that says which side of the
swap it is on, so :func:`finish_interrupted_restore` can complete or undo a restore that was cut
short, before anything else opens the data.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import threading
import time
import uuid
import zipfile
from collections.abc import Collection
from contextlib import closing, suppress
from datetime import datetime
from pathlib import Path

from content_lab_factory.db import Database
from content_lab_factory.providers import connection
from content_lab_factory.providers.gemini import RETRY_MESSAGE
from content_lab_factory.reels.qa import PACKAGE_FILES

KEEP_DAYS = 7
KEEP_NEWEST = 7
SPARE_BYTES = 2_000_000_000  # never fill the disk the app itself is writing to
TOKEN = "restore_token"
HALF_MADE = "This reel was only half made when the backup was taken. Make it again."

# One backup or restore at a time, whoever asks for it.
_turn = threading.RLock()


class BackupError(ValueError):
    """Why a backup or restore was refused, in words for the Settings page."""


def backup_folder(data_dir: Path) -> Path:
    """Beside the data, unless OneDrive syncs that folder: a week of copies would be uploaded
    and fill the account, so they go in the user's own folder instead."""

    if any(part.casefold().startswith("onedrive") for part in data_dir.parts):
        return Path.home() / "Content Lab backups"
    return data_dir / "backups"


class Backups:
    def __init__(self, db: Database, root: Path):
        self.db = db
        self.root = root
        self.folder = backup_folder(root)

    def names(self) -> list[str]:
        return sorted(
            (
                p.name
                for p in self.folder.glob("????-??-??_??-??-??-??????")
                if (p / "factory.db").is_file() and not p.is_symlink()
            ),
            reverse=True,
        )

    # ---- saving --------------------------------------------------------------------------
    def save(self, daily: bool = False, keep: Collection[str] = ()) -> list[str]:
        with _turn:
            now = datetime.now()
            existing = self.names()
            if daily and (
                any(n.startswith(now.date().isoformat()) for n in existing)
                # Tried again in 15 minutes: copying slows a render down, and on Windows a
                # file being copied can't be replaced.
                or self._making()
            ):
                return existing
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            for leftover in self.folder.glob("unfinished-*"):  # the app was closed mid-copy
                shutil.rmtree(leftover, ignore_errors=True)
            if shutil.disk_usage(self.folder).free < SPARE_BYTES:
                raise BackupError("There is less than 2 GB free on this computer. Free some space.")
            stage = self.folder / f"unfinished-{uuid.uuid4().hex}"
            stage.mkdir()
            try:
                # Database first, and only this part holds up the app. A file added while the
                # media is copied is then an unused extra, never a missing one.
                with (
                    closing(sqlite3.connect(stage / "factory.db")) as dest,
                    self.db.exclusive() as live,
                ):
                    live.backup(dest)
                    dest.execute("pragma journal_mode=delete")
                    self.check(dest)
                previous = self.folder / existing[0] / "files" if existing else None
                self._copy_media(self.root / "files", stage / "files", previous)
                _rename(stage, self.folder / now.strftime("%Y-%m-%d_%H-%M-%S-%f"))
            except BaseException:
                shutil.rmtree(stage, ignore_errors=True)
                raise
            self._prune(keep)
            return self.names()

    def _making(self) -> bool:
        return bool(
            self.db.scalar("SELECT 1 FROM reels WHERE status IN ('planning', 'rendering') LIMIT 1")
        )

    @staticmethod
    def _copy_media(media: Path, target: Path, previous: Path | None) -> None:
        target.mkdir()
        for directory, folders, files in os.walk(media):
            here = Path(directory)
            relative = here.relative_to(media)
            in_reel = len(relative.parts) == 2 and relative.parts[0] == "reels"
            folders[:] = [
                f
                for f in folders
                if not (here / f).is_symlink()
                and not (in_reel and f == "plates")
                and not (here == media and f == "reposts")  # other pages' videos, only passing by
            ]
            (target / relative).mkdir(exist_ok=True)
            for name in files:
                source = here / name
                if (
                    name in ("keys.json", ".env")
                    or source.is_symlink()
                    or (in_reel and name == f"{relative.name}.zip")  # rebuilt by a restore
                ):
                    continue
                # A temporary file the app has just removed is not an error.
                with suppress(FileNotFoundError):
                    before = previous / relative / name if previous else None
                    _copy(source, target / relative / name, before)

    def _prune(self, keep: Collection[str]) -> None:
        names = self.names()
        # Many copies made on one day must not push out the earlier days.
        last_of_day = {n[:10]: n for n in reversed(names)}
        days = sorted(last_of_day, reverse=True)[:KEEP_DAYS]
        wanted = {*names[:KEEP_NEWEST], *(last_of_day[d] for d in days), *keep}
        for old in set(names) - wanted:
            # Renamed first, so a half-deleted copy is never offered for a restore.
            gone = self.folder / f"unfinished-{uuid.uuid4().hex}"
            with suppress(OSError):
                (self.folder / old).rename(gone)
                shutil.rmtree(gone, ignore_errors=True)

    @staticmethod
    def check(conn: sqlite3.Connection) -> None:
        damaged = BackupError("This backup is damaged. Choose another one.")
        try:
            if conn.execute("pragma integrity_check").fetchone()[0] != "ok":
                raise damaged
            conn.execute("select key from settings limit 1")
        except sqlite3.DatabaseError as exc:
            raise damaged from exc

    # ---- restoring -----------------------------------------------------------------------
    def restore(self, name: str) -> None:
        with _turn:
            if name not in self.names():
                raise BackupError("Unknown backup")
            self._refuse_while_making()
            finish_interrupted_restore(self.root)
            work = _work(self.root)
            # The slow part, next to the data and with the app still running.
            work.mkdir()
            try:
                fresh = work / "files"
                self._copy_media(self.folder / name / "files", fresh, None)
                shutil.copyfile(self.folder / name / "factory.db", work / "factory.db")
                with closing(sqlite3.connect(work / "factory.db")) as saved:
                    self.check(saved)
                _rebuild_zips(fresh)
                # Opening it adds any table a newer version of the app expects.
                staged = Database(work / "factory.db")
                try:
                    with self.db.exclusive() as live:
                        self._refuse_while_making()  # nothing can start once this is held
                        self.save(keep=[name])
                        self._carry_over(live, staged)
                        self._swap(live, staged, work, fresh)
                finally:
                    staged.close()
            except BaseException:
                finish_interrupted_restore(self.root)
                raise
            shutil.rmtree(work, ignore_errors=True)

    def _refuse_while_making(self) -> None:
        if self.db.scalar(
            "SELECT 1 FROM instagram_posts WHERE state IN ('fetching','sending')"
        ) or self.db.get_setting("video_funnel"):
            raise BackupError("Wait for video sharing to finish.")
        if self.db.scalar(
            "SELECT 1 FROM reels WHERE status IN ('planning', 'rendering')"
            " OR (status = 'queued' AND COALESCE(error, '') NOT IN (?, ?)) LIMIT 1",
            (RETRY_MESSAGE, connection.MESSAGE),
        ):
            raise BackupError("A reel is being made. Restore when it has finished.")

    @staticmethod
    def _carry_over(live: sqlite3.Connection, staged: Database) -> None:
        """What a restore must not wind back: money really spent, and numbers already used."""

        with staged.tx() as conn:
            for table in (
                "spend",
                "spend_holds",
                "instagram_posts",
                "repost_sources",
                "repost_items",
                "repost_owners",
            ):  # what was paid, and calls running now
                rows = live.execute(f"SELECT * FROM {table}").fetchall()
                conn.execute(f"DELETE FROM {table}")
                if rows:
                    columns = rows[0].keys()
                    conn.executemany(
                        f"INSERT INTO {table}({', '.join(columns)})"
                        f" VALUES ({', '.join('?' * len(columns))})",
                        [tuple(row) for row in rows],
                    )
            # The reading token lives outside snapshots. Keep its account and expiry together.
            reading = ("instagram_account_id", "instagram_reading_expires")
            conn.execute("DELETE FROM settings WHERE key IN (?,?)", reading)
            conn.executemany(
                "INSERT INTO settings(key,value) VALUES (?,?)",
                live.execute("SELECT key,value FROM settings WHERE key IN (?,?)", reading),
            )
            # A restored package may differ from the one approved for posting.
            conn.execute("DELETE FROM auto_candidates")
            conn.execute(
                "DELETE FROM settings WHERE key LIKE 'posting:%' OR key LIKE 'reposts:%' OR key='video_funnel'"
            )
            conn.execute("INSERT OR REPLACE INTO settings VALUES ('stop_posting','true')")
            conn.execute(
                "UPDATE instagram_posts SET state='failed',error='Check the restored video and add it again.' WHERE state IN ('queued','retry','fetching')"
            )
            conn.execute(
                "UPDATE reels SET status='posted',post_url=(SELECT permalink FROM instagram_posts WHERE reel_id=reels.id),posted_at=(SELECT posted_at FROM instagram_posts WHERE reel_id=reels.id) WHERE id IN (SELECT reel_id FROM instagram_posts WHERE state='posted')"
            )
            conn.executemany(
                "INSERT INTO counters(prefix, next) VALUES (?, ?)"
                " ON CONFLICT(prefix) DO UPDATE SET next = MAX(next, excluded.next)",
                [tuple(row) for row in live.execute("SELECT prefix, next FROM counters")],
            )
            # Nothing is working on these any more, and restarting them would spend money.
            conn.execute(
                "UPDATE reels SET status = 'failed', error = ?"
                " WHERE status IN ('queued', 'planning', 'rendering')",
                (HALF_MADE,),
            )
            conn.execute("UPDATE planned_posts SET status = 'planned' WHERE status = 'starting'")

    def _swap(self, live: sqlite3.Connection, staged: Database, work: Path, fresh: Path) -> None:
        token = uuid.uuid4().hex
        staged.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (TOKEN, token))
        (work / "token").write_text(token, encoding="utf-8")
        media = self.root / "files"
        media.mkdir(exist_ok=True)
        _rename(media, work / "previous")
        _rename(fresh, media)
        with staged.exclusive() as saved:
            saved.backup(live)  # one transaction: all of it or none of it


def finish_interrupted_restore(root: Path) -> None:
    """Complete or undo a restore that stopped part-way. Must run before ``files`` is used."""

    for leftover in root.glob("restore-leftover-*"):
        shutil.rmtree(leftover, ignore_errors=True)
    work = _work(root)
    if not work.exists():
        return
    # Written before "previous" exists, so if it has gone the swap had already succeeded and
    # only the clearing up was cut short.
    token = work / "token"
    previous = work / "previous"
    if previous.is_dir() and token.is_file():
        with closing(sqlite3.connect(root / "factory.db")) as conn:
            row = conn.execute("SELECT value FROM meta WHERE key = ?", (TOKEN,)).fetchone()
        if not row or row[0] != token.read_text(encoding="utf-8"):
            # The database never changed, so its own media goes back.
            media = root / "files"
            if media.exists():
                _rename(media, work / f"unused-{uuid.uuid4().hex}")
            _rename(previous, media)
    shutil.rmtree(work, ignore_errors=True)
    if work.exists():  # a file still open on Windows: out of the way of the next restore
        with suppress(BackupError):
            _rename(work, root / f"restore-leftover-{uuid.uuid4().hex}")


def _work(root: Path) -> Path:
    return root / "restore-in-progress"


def _rename(source: Path, target: Path) -> None:
    """Windows refuses to move a folder while OneDrive or a virus scan reads a file in it."""

    for wait in (0.1, 0.2, 0.5, 1, 2, None):
        try:
            source.rename(target)
            return
        except PermissionError as exc:
            if wait is None:
                raise BackupError(
                    "Windows is still using one of the files. Close any reel that is playing"
                    " and try again. Nothing was changed."
                ) from exc
            time.sleep(wait)


def _copy(source: Path, target: Path, before: Path | None) -> None:
    """Copy a file, or share the last backup's copy when it hasn't changed (no extra space).

    Only backups share files with each other, and they are never edited. Live files are always
    real copies.
    """

    stat = source.stat()
    if before is not None:
        with suppress(OSError):
            old = before.stat()
            same_time = abs(old.st_mtime_ns - stat.st_mtime_ns) < 1_000_000
            if old.st_size == stat.st_size and same_time:
                os.link(before, target)
                return
    shutil.copyfile(source, target)
    os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))


def _rebuild_zips(files: Path) -> None:
    for video in (files / "reels").glob("*/reel.mp4"):
        folder = video.parent
        with zipfile.ZipFile(folder / f"{folder.name}.zip", "w") as archive:
            for filename in PACKAGE_FILES:
                if (folder / filename).is_file():
                    archive.write(folder / filename, f"{folder.name}/{filename}")
