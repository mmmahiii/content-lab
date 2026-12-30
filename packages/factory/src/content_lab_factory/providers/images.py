"""Image makers: a real one (Google Gemini image models) and a free offline stand-in.

The stand-in draws soft gradient stills and silhouettes with Pillow. It lets the whole
factory run (and be tested) without keys or money; anything it makes is flagged
``placeholder`` so it is never mistaken for postable material.
"""

from __future__ import annotations

import base64
import hashlib
import io
import math
import random
from collections.abc import Sequence
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from content_lab_factory.providers import connection, gemini
from content_lab_factory.providers.errors import provider_message
from content_lab_factory.spend import image_cost_usd


class ImageProviderError(RuntimeError):
    maybe_charged = False


class ImageBusy(ImageProviderError):
    """Gemini declined every attempt because it was busy."""


class ImageTimedOut(ImageProviderError):
    """Gave up waiting; the request may still complete (and be billed) upstream."""

    maybe_charged = True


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
    """Google's Gemini image models (Nano Banana) through the official ``google-genai``
    SDK's Interactions API (``client.interactions.create``)."""

    name = "gemini"
    MAX_REFERENCES = 4  # keeps a picture's input cost small and predictable
    # The SDK retries quota errors for up to an hour; a reel shouldn't wait that long.
    DEADLINE_S = 240
    # Google is often briefly overloaded: wait this long between tries on a busy error.
    BUSY_WAITS_S = gemini.BUSY_WAITS_S

    def __init__(self, api_key: str, model: str, client: Any | None = None) -> None:
        self.model = model
        self.thinking: str | None = None
        self._api_key = api_key
        self._client = client

    def with_model(self, model: str, *, thinking: str | None = None) -> GeminiImageProvider:
        """The same key and connection, another model. ``thinking``: how hard it thinks before it draws,
        which is billed; left out, the model decides."""

        other = GeminiImageProvider(self._api_key, model, self._client)
        other.thinking = thinking
        return other

    @property
    def client(self) -> Any:
        if self._client is None:
            from google import genai

            # Fail within a few minutes instead of retrying quota errors for ever.
            self._client = genai.Client(
                api_key=self._api_key,
                http_options={"timeout": 180_000, "retry_options": {"attempts": 1}},
            )
        return self._client

    def estimate_usd(self, count: int = 1) -> float:
        """The most one picture can cost: the picture itself, plus the prompt and up to
        :attr:`MAX_REFERENCES` reference pictures read in, plus the model's thinking."""

        return image_cost_usd(self.model, count, references=self.MAX_REFERENCES)

    def check(self) -> str:
        """Check the selected model without making an unmetered generation call."""

        info = self.client.models.get(model=self.model)
        if not getattr(info, "name", None):
            raise ImageProviderError("No model returned")
        return f"Gemini recognises {self.model}. Picture quota has not been checked."

    def generate(
        self,
        prompt: str,
        *,
        references: Sequence[Path] = (),
        aspect_ratio: str = "9:16",
        transparent: bool = False,
    ) -> GeneratedImage:
        refs = list(references)[: self.MAX_REFERENCES]
        content: list[dict[str, Any]] = [_image_part(ref) for ref in refs]
        content.append({"type": "text", "text": prompt})
        response_format: dict[str, Any] = {
            "type": "image",
            "aspect_ratio": aspect_ratio,
            "image_size": "1K",
        }
        if transparent:
            response_format["background"] = "transparent"
        try:
            interaction = self._create(content, response_format)
        except (ImageTimedOut, ImageBusy):
            raise
        except Exception as exc:  # the SDK raises several unrelated error types
            if gemini.is_busy(exc) or connection.never_left(exc):
                raise ImageBusy(provider_message("Gemini", exc)) from None
            if transparent and "background" in str(exc).lower():
                # Model without transparency support: ask for a flat key colour instead.
                return self.generate(
                    prompt + _KEY_COLOUR_PROMPT,
                    references=references,
                    aspect_ratio=aspect_ratio,
                    transparent=False,
                )
            raise ImageProviderError(provider_message("Gemini", exc)) from None
        data = _interaction_image_bytes(interaction)
        if data is None:
            raise ImageProviderError("image model returned no image (it may have declined)")
        png = _to_png(data)
        usage = _usage(interaction)
        return GeneratedImage(
            png=png,
            provider=self.name,
            model=self.model,
            cost_usd=image_cost_usd(
                self.model,
                1,
                input_tokens=usage["input_tokens"],
                thought_tokens=usage["thought_tokens"],
            ),
            meta={
                "aspect_ratio": aspect_ratio,
                "transparent_requested": transparent,
                "references": len(refs),
                **usage,
            },
        )

    def _create(self, content: list[dict[str, Any]], response_format: dict[str, Any]) -> Any:
        """The picture call, waiting out a busy service."""

        extra = {"generation_config": {"thinking_level": self.thinking}} if self.thinking else {}
        try:
            return connection.reach(lambda: gemini.request(
                lambda: self.client.interactions.create(
                    model=self.model,
                    input=content,
                    response_format=response_format,
                    store=False,
                    timeout=120,
                    **extra,
                ),
                waits=self.BUSY_WAITS_S,
                deadline=self.DEADLINE_S,
            ))
        except gemini.SlotsBusy as exc:
            raise ImageBusy(str(exc)) from None
        except FutureTimeout as exc:
            raise ImageTimedOut(
                f"no picture after {int(self.DEADLINE_S)}s: usually the key has no picture quota"
                " (turn on billing in AI Studio)"
            ) from exc


def _image_part(path: Path) -> dict[str, Any]:
    with Image.open(path) as img:
        img = img.convert("RGBA" if img.mode in ("RGBA", "LA") else "RGB")
        img.thumbnail((1024, 1024))
        buf = io.BytesIO()
        img.save(buf, "PNG")
    return {
        "type": "image",
        "mime_type": "image/png",
        "data": base64.b64encode(buf.getvalue()).decode(),
    }


def _interaction_image_bytes(interaction: Any) -> bytes | None:
    image = getattr(interaction, "output_image", None)
    if image is None:
        # Match the SDK's output_image semantics. A declined request can still
        # include reference pictures or generated pictures from an earlier turn.
        for step in reversed(getattr(interaction, "steps", None) or []):
            if getattr(step, "type", None) == "user_input":
                break
            if getattr(step, "type", None) != "model_output":
                continue
            for item in reversed(getattr(step, "content", None) or []):
                if getattr(item, "type", None) == "image" and getattr(item, "data", None):
                    image = item
                    break
            if image is not None:
                break
    data = getattr(image, "data", None) if image is not None else None
    if not data:
        return None
    if isinstance(data, bytes):
        return data
    return base64.b64decode(data)


def _usage(interaction: Any) -> dict[str, int]:
    usage = getattr(interaction, "usage", None)
    out = {
        "input_tokens": int(getattr(usage, "total_input_tokens", 0) or 0),
        "thought_tokens": int(getattr(usage, "total_thought_tokens", 0) or 0),
    }
    # The full breakdown goes on the spend row so the bill can be checked against the
    # invoice (real-key QA saw output tokens beyond the ones labelled as image tokens).
    for name in ("total_output_tokens", "total_tokens", "total_cached_tokens"):
        value = getattr(usage, name, None)
        if isinstance(value, int | float):
            out[name.removeprefix("total_")] = int(value)
    by_modality = getattr(usage, "output_tokens_by_modality", None)
    if isinstance(by_modality, list):
        for item in by_modality:
            raw = getattr(item, "modality", "") or ""
            modality = str(getattr(raw, "value", raw)).lower()
            count = getattr(item, "tokens", None)
            if modality and isinstance(count, int | float):
                out[f"output_{modality}_tokens"] = int(count)
    return out


_KEY_COLOUR_PROMPT = (
    " Put the subject on a perfectly flat, evenly lit pure green (#00FF00) background with no"
    " shadows on it and no green on the subject."
)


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
