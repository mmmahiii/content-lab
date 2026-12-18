"""On-screen text, drawn with Pillow into transparent 1080x1920 layers.

Text stays editable (it is never baked into generated images) and always sits inside the
safe area that Instagram's own buttons and caption don't cover.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw, ImageFilter, ImageFont

WIDTH, HEIGHT = 1080, 1920
# Instagram Reels UI: top bar, right-hand buttons, bottom caption + audio row.
SAFE_LEFT, SAFE_RIGHT, SAFE_TOP, SAFE_BOTTOM = 90, 150, 260, 520
FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"

Look = Literal["serif", "sans", "boxed"]
Position = Literal["upper", "center", "lower"]
Size = Literal["s", "m", "l"]
SIZES = {"s": 52, "m": 64, "l": 78}


@dataclass(frozen=True)
class TextStyle:
    look: Look = "serif"
    position: Position = "center"
    size: Size = "m"
    case: Literal["as_written", "lower", "upper"] = "as_written"
    color: str = "#FFFFFF"


@lru_cache(maxsize=4)
def _font_bytes(filename: str) -> bytes:
    return (FONTS_DIR / filename).read_bytes()


def load_font(filename: str, size: int) -> ImageFont.FreeTypeFont:
    # Share immutable font data across sizes, captions, covers and reel workers.
    return ImageFont.truetype(BytesIO(_font_bytes(filename)), size)


@lru_cache(maxsize=32)
def font_for(look: Look, size: int) -> ImageFont.FreeTypeFont:
    if look == "serif":
        font = load_font("PlayfairDisplay-Italic.ttf", size)
        font.set_variation_by_name("Medium Italic")
    else:
        font = load_font("Inter.ttf", size)
        font.set_variation_by_name("SemiBold")
    return font


def apply_case(text: str, case: str) -> str:
    if case == "lower":
        return text.lower()
    if case == "upper":
        return text.upper()
    return text


def wrap(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        words = paragraph.split()
        current = ""
        for word in words:
            trial = f"{current} {word}".strip()
            if font.getlength(trial) <= max_width or not current:
                current = trial
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
    return lines


def render_text_layer(text: str, style: TextStyle) -> tuple[Image.Image, tuple[int, int, int, int]]:
    """A transparent full-frame layer with the text; returns it and the text's box."""

    text = apply_case(" ".join(text.split()) if "\n" not in text else text.strip(), style.case)
    max_width = WIDTH - SAFE_LEFT - SAFE_RIGHT - (60 if style.look == "boxed" else 0)
    size = SIZES[style.size]
    while True:
        font = font_for(style.look, size)
        lines = wrap(text, font, max_width)
        if len(lines) <= 5 or size <= 36:
            break
        size -= 4
    ascent, descent = font.getmetrics()
    line_h = int((ascent + descent) * (1.18 if style.look == "serif" else 1.12))
    block_h = line_h * len(lines)
    usable_top, usable_bottom = SAFE_TOP, HEIGHT - SAFE_BOTTOM
    if style.position == "upper":
        top = usable_top + 40
    elif style.position == "lower":
        top = usable_bottom - block_h - 20
    else:
        top = (usable_top + usable_bottom - block_h) // 2
    centre_x = SAFE_LEFT + (WIDTH - SAFE_LEFT - SAFE_RIGHT) // 2

    layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    widths = [int(font.getlength(line)) for line in lines]
    box = (
        centre_x - max(widths) // 2,
        top,
        centre_x + max(widths) // 2,
        top + block_h,
    )
    if style.look == "boxed":
        draw = ImageDraw.Draw(layer)
        pad_x, pad_y = 26, 12
        for i, (line, w) in enumerate(zip(lines, widths, strict=True)):
            y = top + i * line_h
            draw.rounded_rectangle(
                [
                    centre_x - w // 2 - pad_x,
                    y - pad_y + 4,
                    centre_x + w // 2 + pad_x,
                    y + line_h - 2,
                ],
                radius=18,
                fill=(255, 255, 255, 242),
            )
            draw.text((centre_x - w // 2, y), line, font=font, fill=(17, 17, 17, 255))
        return layer, box

    # A wide soft glow plus a tight shadow under light text so it reads on pale pictures too.
    for spread, blur, alpha in ((8, 14, 150), (2, 2, 140)):
        shadow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(shadow)
        for i, (line, w) in enumerate(zip(lines, widths, strict=True)):
            sdraw.text(
                (centre_x - w // 2, top + i * line_h + 3),
                line,
                font=font,
                fill=(0, 0, 0, alpha),
                stroke_width=spread,
                stroke_fill=(0, 0, 0, alpha),
            )
        layer.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(blur)))
    draw = ImageDraw.Draw(layer)
    for i, (line, w) in enumerate(zip(lines, widths, strict=True)):
        draw.text((centre_x - w // 2, top + i * line_h), line, font=font, fill=style.color)
    return layer, box
