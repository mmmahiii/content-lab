"""Colour grades and film grain: cheap transforms that make a reused picture look new."""

from __future__ import annotations

from PIL import Image, ImageEnhance

# 3x4 colour matrices (R, G, B rows + offset) for Image.convert("RGB", matrix).
_MATRICES: dict[str, tuple[float, ...]] = {
    "warm": (1.06, 0.02, 0, 6, 0, 1.0, 0, 2, 0, 0, 0.9, -6),
    "golden": (1.1, 0.05, 0, 10, 0.02, 1.02, 0, 4, 0, 0, 0.82, -8),
    "cool": (0.93, 0, 0, -4, 0, 1.0, 0.02, 0, 0, 0.03, 1.08, 8),
    "night": (0.85, 0, 0, -10, 0, 0.9, 0.04, -6, 0, 0.04, 1.05, 6),
}


def apply_grade(img: Image.Image, grade: str | None) -> Image.Image:
    if not grade:
        return img
    rgb = img.convert("RGB")
    if grade in _MATRICES:
        rgb = rgb.convert("RGB", _MATRICES[grade])
        if grade == "night":
            rgb = ImageEnhance.Brightness(rgb).enhance(0.88)
        return rgb
    if grade == "muted":
        rgb = ImageEnhance.Color(rgb).enhance(0.72)
        return ImageEnhance.Contrast(rgb).enhance(0.92)
    if grade == "film":
        rgb = ImageEnhance.Color(rgb).enhance(0.85)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.06)
        return rgb.convert("RGB", (1.03, 0.02, 0, 8, 0, 1.0, 0, 6, 0, 0.02, 0.92, 10))
    return rgb


def grain_frames(size: tuple[int, int], count: int = 6) -> list[Image.Image]:
    """A few grey noise frames to cycle through, so the grain moves like film."""

    small = (max(size[0] // 2, 1), max(size[1] // 2, 1))
    return [
        Image.effect_noise(small, 48 + 4 * i).resize(size, Image.Resampling.NEAREST).convert("RGB")
        for i in range(count)
    ]


def blend_grain(frame: Image.Image, grain: Image.Image, amount: float) -> Image.Image:
    return Image.blend(frame, grain, max(0.0, min(amount, 0.2)))
