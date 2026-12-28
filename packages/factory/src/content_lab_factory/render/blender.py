"""Finding Blender, the free 3D program that draws the Real 3D level, and fetching it once.

Nothing is installed: Blender's own ready-to-run copy is unpacked into a folder of ours.
"""

from __future__ import annotations

import contextlib
import ctypes
import hashlib
import os
import shutil
import ssl
import subprocess
import sys
import threading
import urllib.request
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import IO

import certifi

VERSION = "5.3.1"
SITE = f"https://download.blender.org/release/Blender{VERSION.rpartition('.')[0]}/"
NAME = f"blender-{VERSION}-windows-x64"

# About 400 MB to fetch and 1.2 GB unpacked.
ROOM_NEEDED = 3 * 1024**3
_fetching = threading.Lock()


class BlenderError(RuntimeError):
    pass


def find(tools: Path) -> str | None:
    """Blender on this computer: the one named in CONTENT_LAB_BLENDER, ours, or an installed one."""

    named = os.environ.get("CONTENT_LAB_BLENDER")
    if named and Path(named).is_file():
        return named
    ours = tools / NAME / "blender.exe"
    # Python from the Microsoft Store is quietly given a private copy of AppData. Windows only starts
    # Blender from the folder's true address there.
    return os.path.realpath(ours) if ours.is_file() else shutil.which("blender")


def home(data: Path) -> Path:
    """Where our copy lives. The app's data can sit in a synced folder (OneDrive), which would copy
    all of Blender to the cloud, so Windows' own place for a program's files is used there."""

    local = os.environ.get("LOCALAPPDATA")
    return (
        Path(local) / "ContentLab" / "tools"
        if sys.platform == "win32" and local
        else data / "tools"
    )


def _open(url: str) -> IO[bytes]:
    # Windows can hold an expired certificate that makes Python refuse Blender's website.
    trusted = ssl.create_default_context(cafile=certifi.where())
    return urllib.request.urlopen(url, timeout=60, context=trusted)


def _expected(site: str) -> str:
    """The fingerprint Blender publishes for this file."""

    with _open(f"{site}blender-{VERSION}.sha256") as answer:
        for line in answer.read().decode("utf-8").splitlines():
            found, _, name = line.partition(" ")
            if name.strip() == f"{NAME}.zip":
                return found.lower()
    raise BlenderError("Blender's website gave no fingerprint for this version")


def ready(tools: Path, *, site: str = SITE, platform: str = sys.platform) -> str:
    """Blender's path, fetching it the first time. Raises BlenderError when it can't be had."""

    with _fetching:
        if found := find(tools):
            return found
        if platform != "win32":
            raise BlenderError("Blender is not installed on this computer")
        tools.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(tools).free < ROOM_NEEDED:
            raise BlenderError("there is not enough free disk space for Blender (it needs 3 GB)")
        part = tools / f"{NAME}.zip.part"
        opened = tools / f"{NAME}.opening"
        try:
            wanted, seen = _expected(site), hashlib.sha256()
            with (
                _open(f"{site}{NAME}.zip") as answer,
                part.open("wb") as out,
            ):
                while block := answer.read(1024 * 1024):
                    seen.update(block)
                    out.write(block)
            if seen.hexdigest() != wanted:
                raise BlenderError("the Blender download arrived damaged")
            shutil.rmtree(opened, ignore_errors=True)
            with zipfile.ZipFile(part) as packed:
                packed.extractall(opened)
            (opened / NAME).replace(tools / NAME)
        except (OSError, zipfile.BadZipFile) as exc:
            raise BlenderError(f"Blender could not be fetched: {exc}") from None
        finally:
            part.unlink(missing_ok=True)
            shutil.rmtree(opened, ignore_errors=True)
        found = find(tools)
        if not found:
            raise BlenderError("Blender was fetched but its program is missing")
        return found


def quietly() -> dict[str, int]:
    """Start it so that whatever else the computer is used for goes first."""

    if sys.platform == "win32":
        return {
            "creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW
        }
    return {}


@contextlib.contextmanager
def awake() -> Iterator[None]:
    """Keep Windows from going to sleep by itself while it draws, often all night."""

    if sys.platform != "win32":
        yield
        return
    keep, now_on = 0x80000000, 0x00000001  # ES_CONTINUOUS, ES_SYSTEM_REQUIRED
    ctypes.windll.kernel32.SetThreadExecutionState(keep | now_on)
    try:
        yield
    finally:
        ctypes.windll.kernel32.SetThreadExecutionState(keep)
