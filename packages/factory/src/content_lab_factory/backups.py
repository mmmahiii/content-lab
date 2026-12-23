"""Local snapshots. Only the database and media tree belong in a snapshot."""

import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

from content_lab_factory.db import Database
from content_lab_factory.reels.qa import PACKAGE_FILES


class Backups:
    def __init__(self, db: Database, root: Path):
        self.db = db
        self.root = root
        self.folder = root / "backups"

    def names(self) -> list[str]:
        return sorted(
            (
                p.name
                for p in self.folder.glob("????-??-??_??-??-??-??????")
                if p.is_dir() and not p.is_symlink()
            ),
            reverse=True,
        )

    def save(self, daily: bool = False) -> list[str]:
        with self.db.exclusive() as live:
            now = datetime.now()
            if daily and any(n.startswith(now.date().isoformat()) for n in self.names()):
                return self.names()
            self.folder.mkdir(mode=0o700, exist_ok=True)
            target = self.folder / now.strftime("%Y-%m-%d_%H-%M-%S-%f")
            with tempfile.TemporaryDirectory(dir=self.folder) as work:
                stage = Path(work) / "snapshot"
                stage.mkdir()
                with closing(sqlite3.connect(stage / "factory.db")) as dest:
                    live.backup(dest)
                    dest.execute("pragma journal_mode=delete")
                    self.check(dest)
                media = self.root / "files"

                def skip(directory, names):
                    relative = Path(directory).relative_to(media)
                    return [
                        name
                        for name in names
                        if name in ("keys.json", ".env")
                        or (Path(directory) / name).is_symlink()
                        or (
                            len(relative.parts) == 2
                            and relative.parts[0] == "reels"
                            and (name == "plates" or name == relative.name + ".zip")
                        )
                    ]

                if media.exists():
                    shutil.copytree(media, stage / "files", ignore=skip)
                else:
                    (stage / "files").mkdir()
                stage.rename(target)
            for old in self.names()[7:]:
                shutil.rmtree(self.folder / old)
            return self.names()

    @staticmethod
    def check(conn):
        if conn.execute("pragma integrity_check").fetchone()[0] != "ok":
            raise ValueError("Damaged database")
        conn.execute("select key from settings limit 1")

    def restore(self, name: str) -> None:
        with self.db.exclusive() as live, tempfile.TemporaryDirectory(dir=self.root) as work:
            if name not in self.names():
                raise ValueError("Unknown backup")
            stage = Path(work)
            # Stage first: making the safety copy may retire the selected snapshot.
            shutil.copytree(self.folder / name, stage / "restore")
            for video in (stage / "restore/files/reels").glob("*/reel.mp4"):
                folder = video.parent
                with zipfile.ZipFile(folder / (folder.name + ".zip"), "w") as archive:
                    for filename in PACKAGE_FILES:
                        if (folder / filename).is_file():
                            archive.write(folder / filename, f"{folder.name}/{filename}")
            source = stage / "restore" / "factory.db"
            with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as saved:
                self.check(saved)
                self.save()
                media = self.root / "files"
                media.mkdir(exist_ok=True)
                media.rename(stage / "previous")
                try:
                    (stage / "restore" / "files").rename(media)
                    saved.backup(live)
                except BaseException:
                    if media.exists():
                        media.rename(stage / "failed")
                    (stage / "previous").rename(media)
                    raise
