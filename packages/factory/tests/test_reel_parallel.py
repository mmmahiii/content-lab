from dataclasses import replace
from threading import Barrier
from unittest.mock import Mock

import pytest
from PIL import Image

from content_lab_factory.reels import line
from content_lab_factory.reels.planner import Finding
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.render import designed, plates
from content_lab_factory.render.edit import Cut


def test_only_changed_plates_render_again(tmp_path, monkeypatch):
    calls = []

    def render(scenes, wanted, folder, **kw):
        for idx in wanted:
            calls.append(idx)
            (folder / f"plate-{idx}.mp4").write_bytes(f"render {idx}".encode())
        return [{"src": f"plate-{idx}.mp4"} for idx in range(len(scenes))]

    monkeypatch.setattr(plates, "render_plates", render)
    cache = plates.PlateCache()
    a = Cut(Image.new("RGB", (12, 24), "red"), 1.5)
    b = Cut(Image.new("RGB", (12, 24), "blue"), 1.5)
    _, reused = cache.render([[a], [b], [a]], {0, 1}, tmp_path, ffmpeg="ffmpeg")
    assert not reused and sorted(calls) == [0, 1]
    redo = tmp_path / "redo"
    redo.mkdir()
    _, reused = cache.render(
        [[replace(a, transition="flash")], [replace(b, camera="locked")]],
        {0, 1},
        redo,
        ffmpeg="ffmpeg",
    )
    assert reused == 1 and calls[2:] == [1]
    assert (redo / "plate-0.mp4").read_bytes() == b"render 0"
    b.image.paste("green", (0, 0, 2, 2))
    _, reused = cache.render([[b]], {0}, redo, ffmpeg="ffmpeg")
    assert not reused


def test_batch_workers_overlap_and_wait_idle_drains_both(factory, monkeypatch):
    both = Barrier(2, timeout=10)
    completed = []

    def make(reel_id):
        both.wait()
        completed.append(reel_id)

    monkeypatch.setattr(factory.line, "make", make)
    template = factory.templates.create(name="Parallel", spec=SOFT_LUXURY_POV)
    ids = factory.line.queue(template_id=template["id"], count=2)
    factory.line.wait_idle()
    assert sorted(completed) == ids


def test_two_simultaneous_purchases_under_both_caps(factory, monkeypatch):
    provider = factory.maker.provider
    generate = provider.generate
    both = Barrier(2, timeout=10)
    reservations = []

    def picture(*args, **kw):
        both.wait()
        reservations.append(factory.spend.reserved_gbp())
        both.wait()
        return replace(generate(*args, **kw), cost_usd=0.05)

    monkeypatch.setattr(provider, "name", "paid-test")
    monkeypatch.setattr(provider, "generate", picture)
    monkeypatch.setattr(provider, "estimate_usd", lambda count: 0.05 * count)
    factory.spend.set_cap(0.08)
    monkeypatch.setattr(line, "render_reel", lambda c, t, path, **kw: path.write_bytes(b"movie"))
    monkeypatch.setattr(line.qa, "check_media", Mock(return_value=([], {})))
    monkeypatch.setattr(line.frame_check, "inspect", Mock(return_value=([], {})))
    monkeypatch.setattr(factory.line, "_soundtrack", Mock(return_value=(None, {})))
    template = factory.templates.create(name="Parallel pictures", spec=SOFT_LUXURY_POV)
    [rid] = factory.line.queue(template_id=template["id"], run=False)
    reel = factory.line.make(rid)
    assert reel["status"] == "ready", reel["error"]
    assert len(reservations) == 2 and all(0.07 < r <= 0.08 for r in reservations)
    assert 0 < factory.spend.spent_on(rid) <= 0.08
    assert factory.spend.reserved_gbp() == 0


@pytest.mark.parametrize("change", ["none", "footage", "props"])
def test_only_skip_an_identical_browser_redo(factory, monkeypatch, change):
    renders = []
    passes = []

    def footage(scenes, wanted, folder, **kw):
        passes.append(True)
        changed = change == "footage" and len(passes) == 2
        (folder / "plate-0.mp4").write_bytes(b"new" if changed else b"old")
        return [{"src": "plate-0.mp4", "type": "video"}], 0

    def render(props, folder, out, **kw):
        renders.append(props)
        out.write_bytes(b"movie")
        return {"ms": 500}

    monkeypatch.setattr(designed, "available", lambda: True)
    monkeypatch.setattr(factory.line._plates, "render", footage)
    monkeypatch.setattr(factory.line, "_soundtrack", lambda *a, **kw: (None, {}))
    monkeypatch.setattr(line, "render_designed", render)
    monkeypatch.setattr(line, "first_frame_jpeg", lambda _, out, **kw: out.write_bytes(b"cover"))
    monkeypatch.setattr(
        line.art,
        "to_props",
        lambda *a, **kw: {
            "view": len(passes) if change == "props" else 1,
            "fps": 30,
            "durationInFrames": 90,
        },
    )
    # The preview has its own tests; here it finds nothing wrong.
    monkeypatch.setattr(line, "draw_frames", lambda props, folder, marks, out: [out])
    monkeypatch.setattr(line.frame_check, "preview", lambda *a, **kw: None)
    monkeypatch.setattr(line.qa, "check_media", lambda *a, **kw: ([], {}))
    bad = ([Finding("wrong", "blocker", "Frame 4 differs from script")], {"vision": True})
    check = Mock(side_effect=[bad, ([], {"vision": True})])
    monkeypatch.setattr(line.frame_check, "inspect", check)
    template = factory.templates.create(name="Redo", spec=SOFT_LUXURY_POV)
    [rid] = factory.line.queue(template_id=template["id"], run=False)
    row = factory.line.make(rid)
    assert len(passes) == 2
    if change == "none":
        assert len(renders) == check.call_count == 1
        assert row["recipe"]["design"]["skipped_identical_redo"]
        assert row["status"] == "needs_look" and not row["qa"]["postable"]
        assert "Frame 4" in row["error"]
    else:
        assert len(renders) == check.call_count == 2
        assert row["status"] == "ready"


def test_parallel_thumbnails_keep_the_original_clip_index(factory, monkeypatch):
    from io import BytesIO

    from content_lab_factory.reels import clips

    both = Barrier(2, timeout=5)

    def fetch(req, **kw):
        if req.full_url.endswith("missing"):
            raise OSError
        both.wait()
        return BytesIO(req.full_url.encode())

    monkeypatch.setattr(clips.urllib.request, "urlopen", fetch)
    source = factory.line._clips()
    source.writer = Mock(enabled=True)
    source.writer.structured.return_value = clips.Pick(best=2)
    found = [{"image": "https://example.com/" + name} for name in ("a", "missing", "c")]
    assert source._pick(found, "toast", "REEL_test") == 2
    assert [p.stem for p in source.writer.structured.call_args.kwargs["images"]] == ["0", "2"]
