from content_lab_quick_reel import render_prefix, soundtrack_uri
from content_lab_shared.settings import Settings


def test_storage_paths_are_namespaced_by_scope() -> None:
    settings = Settings(minio_bucket="bucket")
    assert render_prefix(settings, scope="demo", render_id="r1") == (
        "s3://bucket/quick-reel/demo/renders/r1"
    )
    assert soundtrack_uri(settings, scope="demo", soundtrack_id="s1") == (
        "s3://bucket/quick-reel/demo/soundtracks/s1.wav"
    )
