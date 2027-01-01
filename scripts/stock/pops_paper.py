"""Draws the crumpled paper behind a big word (assets/pops/paper-*.webp). Run: python scripts/stock/pops_paper.py"""

from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).parents[2] / "packages/factory/src/content_lab_factory/assets/pops"
W, H = 1080, 1920


def paper(seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:H, 0:W].astype(np.float32) / W
    height = np.zeros((H, W), np.float32)
    # Each crease lifts one side of a wavering line; together they make flat facets with sharp edges.
    for _ in range(46):
        a = rng.uniform(0, np.pi)
        cx, cy = rng.uniform(0, 1), rng.uniform(0, H / W)
        along = (x - cx) * np.cos(a) + (y - cy) * np.sin(a)
        off = (x - cx) * -np.sin(a) + (y - cy) * np.cos(a)
        bend = 0.05 * np.abs(((along * rng.uniform(2, 5) + rng.uniform(0, 1)) % 1) - 0.5)
        near = np.exp(-((along / rng.uniform(0.15, 0.6)) ** 2)) * np.exp(-((off / rng.uniform(0.12, 0.4)) ** 2))
        height += np.abs(off + bend) * rng.uniform(-1, 1) * near
    gy, gx = np.gradient(height * W)
    shade = np.clip(0.86 - 0.15 * gx - 0.18 * gy, 0.45, 1.14)
    grain = rng.normal(0, 0.016, (H, W))
    tone = np.array([196, 168, 130], np.float32)
    return Image.fromarray(np.clip((shade + grain)[..., None] * tone, 0, 255).astype(np.uint8))


if __name__ == "__main__":
    for n in range(3):
        paper(n + 11).save(OUT / f"paper-{n}.webp", quality=72)
