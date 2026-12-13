"""Code compositing: placing cut-out layers on a background with believable shadows.

Because the factory places every layer itself, it knows which pixels belong to which asset
(the plan's "object-level scenes"); the layer boxes are returned for the reel's record.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, ImageOps


@dataclass(frozen=True)
class Layer:
    asset_id: str
    path: Path
    # Where the layer's bottom-centre sits, as fractions of the background.
    x: float = 0.5
    bottom: float = 0.95
    # Layer height as a fraction of the background height.
    height: float = 0.62
    mirror: bool = False
    shadow: str = "soft"


@dataclass
class Composite:
    image: Image.Image
    boxes: dict[str, tuple[int, int, int, int]] = field(default_factory=dict)

    def record(self) -> dict[str, Any]:
        return {asset_id: list(box) for asset_id, box in self.boxes.items()}


def open_rgb(path: Path) -> Image.Image:
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img) or img
        return img.convert("RGB")


def compose(background: Path, layers: list[Layer]) -> Composite:
    base = open_rgb(background).convert("RGBA")
    bw, bh = base.size
    boxes: dict[str, tuple[int, int, int, int]] = {}
    for layer in layers:
        with Image.open(layer.path) as raw:
            cut = raw.convert("RGBA")
        bbox = cut.getchannel("A").getbbox()
        if bbox:
            cut = cut.crop(bbox)
        if layer.mirror:
            cut = ImageOps.mirror(cut)
        target_h = max(int(bh * layer.height), 8)
        target_w = max(int(cut.width * target_h / max(cut.height, 1)), 8)
        cut = cut.resize((target_w, target_h), Image.Resampling.LANCZOS)
        left = int(bw * layer.x - target_w / 2)
        top = int(bh * layer.bottom - target_h)
        # Contact shadow: a flattened, blurred ellipse at the feet.
        shadow = Image.new("RGBA", base.size, (0, 0, 0, 0))
        alpha = cut.getchannel("A")
        foot = Image.new("L", (target_w, max(target_h // 9, 4)), 0)
        foot.paste(alpha.resize(foot.size), (0, 0))
        blur = 10 if layer.shadow == "soft" else 4
        dark = 150 if layer.shadow == "soft" else 190
        foot_layer = Image.new("RGBA", foot.size, (0, 0, 0, dark))
        foot_layer.putalpha(foot.point(lambda v, dark=dark: dark if v > 20 else 0))
        shadow.alpha_composite(
            foot_layer, (max(left, 0), max(top + target_h - foot.size[1] // 2, 0))
        )
        # Cast shadow: the silhouette, darkened and offset a little.
        silhouette = Image.new("RGBA", cut.size, (0, 0, 0, 0))
        silhouette.putalpha(alpha.resize(cut.size).point(lambda v: int(v * 0.35)))
        shadow.alpha_composite(silhouette, (max(left + 14, 0), max(top + 10, 0)))
        base.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(blur)))
        base.paste(cut, (left, top), cut)
        boxes[layer.asset_id] = (left, top, left + target_w, top + target_h)
    return Composite(image=base.convert("RGB"), boxes=boxes)
