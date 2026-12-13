from pathlib import Path

import pytest

from content_lab_quick_reel.local_storage import LocalDiskStorage


def test_round_trip_and_missing(tmp_path: Path) -> None:
    storage = LocalDiskStorage(tmp_path)
    storage.put_object(data=b"hi", storage_uri="s3://bucket/a/b.txt")
    assert storage.get_object(storage_uri="s3://bucket/a/b.txt").body == b"hi"
    assert storage.head_object(storage_uri="s3://bucket/a/b.txt")["ContentLength"] == 2
    with pytest.raises(KeyError):
        storage.get_object(storage_uri="s3://bucket/missing")


@pytest.mark.parametrize("uri", ["s3://bucket/../../etc/passwd", "/etc/passwd", "http://x/y"])
def test_refuses_paths_outside_the_root(tmp_path: Path, uri: str) -> None:
    with pytest.raises(KeyError):
        LocalDiskStorage(tmp_path).get_object(storage_uri=uri)
