import subprocess
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import numpy as np
import pytest
from PIL import Image

from content_lab_factory.render import motion, prewarm


def test_prepare_bundle_once_per_line(monkeypatch):
    prepare = Mock()
    monkeypatch.setattr(prewarm, "_prepare", prepare)
    warmup = prewarm.BundleWarmup()
    warmup.start()  # Disabled by default in tests.
    warmup.wait()
    prepare.assert_not_called()
    monkeypatch.setenv("CONTENT_LAB_DESIGNED", "1")
    monkeypatch.setattr(prewarm.designed, "available", lambda: True)
    with ThreadPoolExecutor(max_workers=2) as workers:
        list(workers.map(lambda _: warmup.start(), range(4)))
    warmup.wait()
    prepare.assert_called_once_with()


@pytest.mark.parametrize("error", [OSError(), subprocess.TimeoutExpired("node", 180)])
def test_prepare_failure_leaves_normal_render_available(monkeypatch, error):
    run = Mock(side_effect=error)
    monkeypatch.setattr(prewarm.designed, "node_binary", lambda: "node")
    monkeypatch.setattr(prewarm.subprocess, "run", run)
    prewarm._prepare()
    assert run.call_args.args[0] == ["node", str(prewarm.designed.RENDERER), "--prepare"]


def test_moving_still_matches_original_pixels_including_edges(monkeypatch):
    w, h = 120, 480
    monkeypatch.setattr(motion, "WIDTH", w)
    monkeypatch.setattr(motion, "HEIGHT", h)
    monkeypatch.setattr(motion.StillMotion, "_FIELDS", None)
    rgb = np.random.default_rng(33).integers(0, 256, size=(h, w, 3), dtype=np.uint8)
    frame = Image.fromarray(rgb)
    effect = motion.StillMotion(["parallax", "breathe", "shimmer"])
    effect._fields()
    for t in (0.0, 0.37, 2.96, 4.1):
        # The old full-frame gather serves as a reference for both effects.
        ax = 16.0 * np.sin(2 * np.pi * t / 5.5 + effect._phase)
        ay = 5.0 * np.sin(2 * np.pi * t / 7.0 + effect._phase)
        k = 0.014 * np.sin(2 * np.pi * t / 3.2 + effect._phase)
        x = np.clip(effect._xx + ax * effect._depth - k * effect._bx, 0, w - 1)
        y = np.clip(effect._yy + ay * effect._depth - k * effect._by, 0, h - 1)
        expected = rgb[y.astype(np.int32), x.astype(np.int32)]
        top, bottom = int(h * 0.42), int(h * 0.8)
        rows = np.arange(top, bottom)
        taper = np.sin(np.pi * (rows - top) / (bottom - top))
        dx = np.round(2.4 * taper * np.sin(2 * np.pi * (rows / 37.0 + t * 1.7)))
        cols = np.clip(np.arange(w)[None, :] + dx.astype(np.int32)[:, None], 0, w - 1)
        expected[top:bottom] = expected[rows[:, None], cols]
        np.testing.assert_array_equal(np.asarray(effect.apply(frame, t)), expected)
        np.testing.assert_array_equal(np.asarray(frame), rgb)
