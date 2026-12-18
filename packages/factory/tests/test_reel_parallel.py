from dataclasses import replace
from threading import Barrier
from unittest.mock import Mock

from PIL import Image

from content_lab_factory.reels import line
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.render import plates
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
