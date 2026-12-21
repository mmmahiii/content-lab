"""Frames drawn on several cores must be the very frames one core would draw."""

import subprocess
from pathlib import Path
from typing import ClassVar

import numpy as np
import pytest
from PIL import Image

from content_lab_factory.render import edit
from content_lab_factory.render.captions import Caption, CaptionTrack
from content_lab_factory.render.edit import Cut, render_reel
from content_lab_factory.render.motion import StillMotion


class RawSink:
    """Stands in for ffmpeg: keeps every raw frame written to it."""

    runs: ClassVar[list] = []

    def __init__(self, cmd, stdin=None, stderr=None):
        self.data = bytearray()
        self.stdin = self
        self.stderr = None
        RawSink.runs.append(self)

    def write(self, b):
        self.data += b

    def close(self):
        pass

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


def _picture(seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    small = rng.integers(0, 256, size=(24, 16, 3), dtype=np.uint8)
    return Image.fromarray(small).resize((640, 960), Image.Resampling.BICUBIC)


def _render(monkeypatch, threads: int) -> tuple[bytes, bytes]:
    # Film grain is left out: its noise comes from a process-wide generator, drawn before
    # any frame (the full-reel check in the PR covered it across processes).
    monkeypatch.setenv("CONTENT_LAB_RENDER_THREADS", str(threads))
    monkeypatch.setattr(edit.subprocess, "Popen", RawSink)
    a, b = _picture(1), _picture(2)
    cuts = [
        Cut(a, 0.4, camera="push_in", motion=("parallax", "breathe", "sparkle")),
        Cut(b, 0.4, camera="pan_left", transition="fade", motion=("steam",)),
        Cut(a, 0.3, camera="handheld", transition="whip", transform={"mirror": True}),
        Cut(b, 0.3, camera="pull_out", transition="flash", motion=("sweep", "shimmer")),
        Cut(a, 0.1, camera="locked", transition="fade"),  # shorter than the fade itself
        Cut(b, 0.3, camera="drift_up", transition="dip", transform={"grade": "warm"}),
    ]
    track = CaptionTrack([Caption("Leftover rice", 0.0, 0.9), Caption("is dinner", 0.9, 1.8)])
    first = Path(f"/tmp/first-{threads}-{id(cuts)}.png")
    render_reel(
        cuts,
        track,
        Path("unused.mp4"),
        overlays=("vignette", "light_leak"),
        first_frame=first,
    )
    data = bytes(RawSink.runs[-1].data)
    pic = first.read_bytes()
    first.unlink()
    return data, pic


def test_frames_drawn_in_parallel_match_one_core(monkeypatch):
    one = _render(monkeypatch, 1)
    four = _render(monkeypatch, 4)
    assert len(one[0]) == 54 * edit.WIDTH * edit.HEIGHT * 3
    assert one == four


def test_primed_motion_matches_lazy_motion():
    frame = _picture(3).resize((edit.WIDTH, edit.HEIGHT))
    effects = ["parallax", "breathe", "sweep", "sparkle"]
    lazy, primed = StillMotion(effects, seed="7"), StillMotion(effects, seed="7")
    primed.prime()
    for t in (0.0, 0.5, 1.3):
        assert lazy.apply(frame.copy(), t).tobytes() == primed.apply(frame.copy(), t).tobytes()


def test_plates_keep_more_detail_than_a_finished_reel():
    assert edit.PLATE_ENCODE != edit.FINAL_ENCODE
    plate_crf = int(edit.PLATE_ENCODE[edit.PLATE_ENCODE.index("-crf") + 1])
    final_crf = int(edit.FINAL_ENCODE[edit.FINAL_ENCODE.index("-crf") + 1])
    assert plate_crf < final_crf  # lower CRF = more detail kept


@pytest.mark.parametrize("value,expected", [("3", 3), ("0", None), ("x", None)])
def test_render_threads_setting(monkeypatch, value, expected):
    monkeypatch.setenv("CONTENT_LAB_RENDER_THREADS", value)
    assert edit.render_threads() == (expected or max(1, min(4, __import__("os").cpu_count() or 1)))


def test_ffmpeg_is_real():
    # Sanity: the sink above replaced only Popen inside the editor.
    assert subprocess.Popen is not RawSink


def test_locked_picture_is_drawn_once_with_timed_captions(monkeypatch):
    from unittest.mock import Mock

    monkeypatch.setattr(edit.subprocess, "Popen", RawSink)
    draw = Mock(wraps=edit.render_cut_frame)
    monkeypatch.setattr(edit, "render_cut_frame", draw)
    cut = Cut(_picture(2), 0.3, camera="locked")

    def render():
        track = CaptionTrack([Caption("toast", 0.1, 0.3)])
        render_reel([cut], track, Path("unused.mp4"), subject="bread")
        return RawSink.runs.pop().data

    result = render()
    assert draw.call_count == 1
    # The default camera transform is identical but exercises the uncached path.
    cut.camera = "reference"
    assert result == render()
    assert draw.call_count == 10
