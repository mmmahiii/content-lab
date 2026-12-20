"""Bounded reuse of silent footage, independent of captions, layouts and sound."""

from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any

from content_lab_factory.render.designed import render_plates
from content_lab_factory.render.edit import Cut


def _key(cuts: list[Cut], ffmpeg: str) -> bytes:
    digest = hashlib.sha256(ffmpeg.encode())
    for i, cut in enumerate(cuts):
        # The plate renderer always resets the first transition to "cut".
        fields = vars(cut).copy()
        image = fields.pop("image")
        video = fields.pop("video")
        if not i:
            fields["transition"] = "cut"
        if video:
            fields["video"] = str(video.resolve())
            fields["modified"] = video.stat().st_mtime_ns
            fields["size"] = video.stat().st_size
        else:
            fields["size"] = image.size
            fields["mode"] = image.mode
            digest.update(image.tobytes())
        digest.update(json.dumps(fields, sort_keys=True).encode())
    return digest.digest()


class PlateCache:
    """Keep completed, compressed plates only. Never share a writable job directory."""

    # Plates are kept at a higher quality since 2026-12-20 (about 2.4x the bytes).
    def __init__(self, limit: int = 256 * 1024 * 1024):
        self._limit = limit
        self._cache: OrderedDict[bytes, bytes] = OrderedDict()
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="plates")

    def _one(self, scenes: list[list[Cut]], index: int, folder: Path, ffmpeg: str) -> bool:
        key = _key(scenes[index], ffmpeg)
        path = folder / f"plate-{index}.mp4"
        with self._lock:
            data = self._cache.get(key)
            if data is not None:
                self._cache.move_to_end(key)
        if data is not None:
            path.write_bytes(data)
            return True

        render_plates(scenes, {index}, folder, ffmpeg=ffmpeg)
        if path.stat().st_size <= self._limit:
            data = path.read_bytes()
            with self._lock:
                self._cache[key] = data
                while sum(map(len, self._cache.values())) > self._limit:
                    self._cache.popitem(last=False)
        return False

    def render(
        self, scenes: list[list[Cut]], wanted: set[int], folder: Path, *, ffmpeg: str
    ) -> tuple[list[dict[str, Any]], int]:
        media = render_plates(scenes, set(), folder, ffmpeg=ffmpeg)
        jobs = [
            self._pool.submit(self._one, scenes, i, folder, ffmpeg)
            for i, cuts in enumerate(scenes)
            if i in wanted and cuts
        ]
        # Wait for all writers before the caller can clean up, even on failure.
        if jobs:
            wait(jobs)
        return media, sum(job.result() for job in jobs)
