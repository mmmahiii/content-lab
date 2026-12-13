"""Object storage on the local disk, so Quick Reel runs without MinIO/S3.

Implements :class:`content_lab_quick_reel.media.QuickReelStorage`: ``s3://<bucket>/<key>``
URIs map to ``<root>/<bucket>/<key>``. A missing object raises ``KeyError``, which the media
helpers already treat as "not found".
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class StoredObject:
    body: bytes
    content_type: str | None = None


class LocalDiskStorage:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()

    def path_for(self, storage_uri: str) -> Path:
        if not storage_uri.startswith("s3://"):
            raise KeyError(storage_uri)
        path = (self.root / storage_uri.removeprefix("s3://")).resolve()
        if self.root not in path.parents:
            raise KeyError(storage_uri)
        return path

    def get_object(self, *, storage_uri: str) -> StoredObject:
        path = self.path_for(storage_uri)
        if not path.is_file():
            raise KeyError(storage_uri)
        return StoredObject(body=path.read_bytes())

    def head_object(self, *, storage_uri: str) -> dict[str, int]:
        path = self.path_for(storage_uri)
        if not path.is_file():
            raise KeyError(storage_uri)
        return {"ContentLength": path.stat().st_size}

    def put_object(
        self, *, data: bytes, storage_uri: str, content_type: str | None = None
    ) -> dict[str, str]:
        path = self.path_for(storage_uri)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(path)
        return {"storage_uri": storage_uri}


__all__ = ["LocalDiskStorage", "StoredObject"]
