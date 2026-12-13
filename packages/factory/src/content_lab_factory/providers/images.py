"""Image makers: a real one (Google Gemini image models) and a free offline stand-in.

The stand-in draws soft gradient stills and silhouettes with Pillow. It lets the whole
factory run (and be tested) without keys or money; anything it makes is flagged
``placeholder`` so it is never mistaken for postable material.
"""

from __future__ import annotations

import hashlib
import io
import math
import random
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from content_lab_factory.spend import image_cost_usd


class ImageProviderError(RuntimeError):
    pass


@dataclass
class GeneratedImage:
    png: bytes
    provider: str
    model: str
    cost_usd: float
    placeholder: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


class ImageProvider(Protocol):
    name: str
    model: str

    def estimate_usd(self, count: int = 1) -> float: ...

    def generate(
        self,
        prompt: str,
        *,
        references: Sequence[Path] = (),
        aspect_ratio: str = "9:16",
        transparent: bool = False,
    ) -> GeneratedImage: ...


class GeminiImageProvider:
    """Google's Gemini image models through the official ``google-genai`` SDK."""

    name = "gemini"

    def __init__(self, api_key: str, model: str, client: Any | None = None) -> None:
        self.model = model
        self._api_key = api_key
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            from google import genai

            self._client = genai.Client(api_key=self._api_key)
        return self._client

    def estimate_usd(self, count: int = 1) -> float:
        return image_cost_usd(self.model, count)

    def check(self) -> str:
        """A free call that proves the key works and the image model exists."""

        info = self.client.models.get(model=self.model)
        return str(getattr(info, "display_name", None) or getattr(info, "name", self.model))

    def generate(
        self,
        prompt: str,
        *,
        references: Sequence[Path] = (),
        aspect_ratio: str = "9:16",
        transparent: bool = False,
    ) -> GeneratedImage:
        from google.genai import types

        contents: list[Any] = []
        for ref in references[:8]:
            with Image.open(ref) as img:
                contents.append(img.convert("RGBA" if img.mode in ("RGBA", "LA") else "RGB"))
        contents.append(prompt)
        image_config: dict[str, Any] = {"aspect_ratio": aspect_ratio}
        if transparent:
            image_config["background"] = types.Background.TRANSPARENT
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                    image_config=types.ImageConfig(**image_config),
                ),
            )
        except Exception as exc:  # the SDK raises several unrelated error types
            if transparent and "background" in str(exc).lower():
                # Model without transparency support: ask for a flat key colour instead.
                return self.generate(
                    prompt + _KEY_COLOUR_PROMPT,
                    references=references,
                    aspect_ratio=aspect_ratio,
                    transparent=False,
                )
            raise ImageProviderError(f"image model failed: {exc}") from exc
        data = _first_image_bytes(response)
        if data is None:
            raise ImageProviderError("image model returned no image (it may have declined)")
        png = _to_png(data)
        return GeneratedImage(
            png=png,
            provider=self.name,
            model=self.model,
            cost_usd=self.estimate_usd(1),
            meta={"aspect_ratio": aspect_ratio, "transparent_requested": transparent},
        )


_KEY_COLOUR_PROMPT = (
    " Put the subject on a perfectly flat, evenly lit pure green (#00FF00) background with no"
    " shadows on it and no green on the subject."
)


def _first_image_bytes(response: Any) -> bytes | None:
    for candidate in getattr(response, "candidates", None) or []:
        content = getattr(candidate, "content", None)
        for part in getattr(content, "parts", None) or []:
            inline = getattr(part, "inline_data", None)
            if inline is not None and getattr(inline, "data", None):
                return bytes(inline.data)
    return None


def _to_png(data: bytes) -> bytes:
    with Image.open(io.BytesIO(data)) as img:
        out = io.BytesIO()
        img.save(out, "PNG")
        return out.getvalue()


def key_out_green(png: bytes, *, tolerance: int = 90) -> bytes:
    """Turn a flat green backdrop transparent (for models without real transparency)."""

    with Image.open(io.BytesIO(png)) as img:
        rgba = img.convert("RGBA")
    pixels = rgba.load()
    width, height = rgba.size
    for y in range(height):
        for x in range(width):
            r, g, b, a = pixels[x, y]
            greenness = g - max(r, b)
            if greenness > tolerance:
                pixels[x, y] = (r, g, b, 0)
            elif greenness > tolerance // 3:
                # Soft edge + despill.
                alpha = int(a * (1 - (greenness - tolerance // 3) / (tolerance - tolerance // 3)))
                pixels[x, y] = (r, min(g, max(r, b)), b, max(alpha, 0))
    out = io.BytesIO()
    rgba.save(out, "PNG")
    return out.getvalue()


def has_real_alpha(png: bytes) -> bool:
    with Image.open(io.BytesIO(png)) as img:
        if img.mode not in ("RGBA", "LA"):
            return False
        lo, _hi = img.getchannel("A").getextrema()
        return lo < 250


# ---- offline stand-in ------------------------------------------------------------------

_PALETTES = [
    ((236, 220, 200), (120, 96, 84)),
    ((244, 232, 222), (164, 132, 118)),
    ((40, 36, 44), (150, 120, 96)),
    ((214, 206, 196), (70, 64, 70)),
    ((250, 240, 230), (196, 160, 140)),
]


class PlaceholderImageProvider:
    """Free, offline, deterministic stand-in images (flagged as placeholders)."""

    name = "placeholder"
    model = "placeholder-v1"

    def estimate_usd(self, count: int = 1) -> float:
        return 0.0

    def generate(
        self,
        prompt: str,
        *,
        references: Sequence[Path] = (),
        aspect_ratio: str = "9:16",
        transparent: bool = False,
    ) -> GeneratedImage:
        seed = int(hashlib.sha256(prompt.encode()).hexdigest(), 16)
        rng = random.Random(seed)
        w, h = _size_for(aspect_ratio)
        img = _silhouette(w, h, rng) if transparent else _soft_still(w, h, rng, prompt)
        out = io.BytesIO()
        img.save(out, "PNG")
        return GeneratedImage(
            png=out.getvalue(),
            provider=self.name,
            model=self.model,
            cost_usd=0.0,
            placeholder=True,
            meta={"aspect_ratio": aspect_ratio},
        )


def _size_for(aspect_ratio: str) -> tuple[int, int]:
    try:
        a, b = (int(x) for x in aspect_ratio.split(":"))
    except ValueError:
        a, b = 9, 16
    long_side = 1536
    return (
        (round(long_side * a / b), long_side) if b >= a else (long_side, round(long_side * b / a))
    )


def _soft_still(w: int, h: int, rng: random.Random, prompt: str) -> Image.Image:
    top, bottom = rng.choice(_PALETTES)
    img = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        draw.line(
            [(0, y), (w, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        )
    # Soft "furniture" shapes and a window glow so camera moves are visible.
    glow = Image.new("L", (w, h), 0)
    gd = ImageDraw.Draw(glow)
    gx, gy = rng.randint(w // 5, 4 * w // 5), rng.randint(h // 6, h // 2)
    gd.ellipse([gx - w // 3, gy - w // 3, gx + w // 3, gy + w // 3], fill=150)
    glow = glow.filter(ImageFilter.GaussianBlur(w // 8))
    img = Image.composite(Image.new("RGB", (w, h), (255, 246, 230)), img, glow)
    draw = ImageDraw.Draw(img)
    for _ in range(5):
        x0, y0 = rng.randint(0, w), rng.randint(h // 2, h)
        x1, y1 = x0 + rng.randint(w // 6, w // 2), y0 + rng.randint(h // 12, h // 5)
        shade = tuple(max(0, c - rng.randint(15, 45)) for c in bottom)
        draw.rounded_rectangle([x0, y0, x1, y1], radius=24, fill=shade)
    img = img.filter(ImageFilter.GaussianBlur(3))
    label = " ".join(prompt.split()[:6])
    try:
        font = ImageFont.load_default(size=28)
    except TypeError:  # very old Pillow
        font = ImageFont.load_default()
    ImageDraw.Draw(img).text(
        (32, h - 64), f"placeholder · {label}", fill=(255, 255, 255), font=font
    )
    return img


def _silhouette(w: int, h: int, rng: random.Random) -> Image.Image:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    tone = rng.choice([(58, 46, 44, 255), (230, 214, 200, 255), (30, 30, 36, 255)])
    cx = w // 2
    head_r = w // 9
    draw.ellipse([cx - head_r, h // 6, cx + head_r, h // 6 + 2 * head_r], fill=tone)
    body_top = h // 6 + 2 * head_r + 10
    draw.rounded_rectangle(
        [cx - w // 5, body_top, cx + w // 5, int(h * 0.62)], radius=60, fill=tone
    )
    leg_w = w // 12
    for side in (-1, 1):
        x = cx + side * (w // 10)
        draw.rounded_rectangle(
            [x - leg_w, int(h * 0.6), x + leg_w, int(h * 0.95)], radius=30, fill=tone
        )
    angle = rng.uniform(-0.2, 0.2)
    return img.rotate(math.degrees(angle), resample=Image.BICUBIC, expand=False)


def build_image_provider(config: Any) -> ImageProvider:
    key = config.gemini_key
    if key:
        return GeminiImageProvider(api_key=key, model=config.image_model)
    return PlaceholderImageProvider()
