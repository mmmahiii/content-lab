"""Animated on-screen text: words that rise in one by one, typewriter notes, chat bubbles.

Everything is drawn once into small sprites (word, line, bubble) and then only moved and
faded per frame, so animation costs almost nothing at render time. Text always stays inside
the safe area that Instagram's own buttons and caption don't cover.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Literal

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from content_lab_factory.render.text import (
    FONTS_DIR,
    HEIGHT,
    SAFE_BOTTOM,
    SAFE_LEFT,
    SAFE_RIGHT,
    SAFE_TOP,
    WIDTH,
    apply_case,
    wrap,
)

Look = Literal["serif", "sans", "boxed", "note", "chat", "tiktok"]
Motion = Literal["words", "pop", "type", "fade", "none"]
SIZES = {"s": 54, "m": 66, "l": 82}


@lru_cache(maxsize=64)
def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    if kind == "serif":
        f = ImageFont.truetype(str(FONTS_DIR / "PlayfairDisplay-Italic.ttf"), size)
        f.set_variation_by_name("Medium Italic")
        return f
    f = ImageFont.truetype(str(FONTS_DIR / "Inter.ttf"), size)
    f.set_variation_by_name(
        {"bold": "Bold", "medium": "Medium", "regular": "Regular"}.get(kind, "SemiBold")
    )
    return f


def _ease_out(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def _back_out(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


@dataclass
class Sprite:
    image: Image.Image  # RGBA
    x: int
    y: int
    appear: float  # seconds after the caption starts
    rise: int = 14
    pop: bool = False


@dataclass
class Caption:
    text: str
    start: float
    end: float
    look: Look = "serif"
    motion: Motion = "words"
    position: Literal["upper", "center", "lower"] = "center"
    size: Literal["s", "m", "l"] = "m"
    case: str = "as_written"
    kicker: str = ""
    # Chat look: earlier messages in the conversation, shown already in place.
    history: list[tuple[str, str]] = field(default_factory=list)
    who: str = ""
    fade_out: bool = True


def _outlined(text: str, f: ImageFont.FreeTypeFont) -> Image.Image:
    """The classic app caption: bold white with a crisp black outline."""

    w = int(f.getlength(text)) + 2
    ascent, descent = f.getmetrics()
    pad = 22
    img = Image.new("RGBA", (w + 2 * pad, ascent + descent + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text(
        (pad, pad + 4),
        text,
        font=f,
        fill=(0, 0, 0, 110),
        stroke_width=7,
        stroke_fill=(0, 0, 0, 110),
    )
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(4)))
    ImageDraw.Draw(img).text(
        (pad, pad),
        text,
        font=f,
        fill=(255, 255, 255, 255),
        stroke_width=6,
        stroke_fill=(0, 0, 0, 255),
    )
    return img


def _shadowed(text: str, f: ImageFont.FreeTypeFont, fill: tuple[int, ...]) -> Image.Image:
    """A word with a soft wide glow and a tight shadow, so it reads on any picture."""

    w = int(f.getlength(text)) + 2
    ascent, descent = f.getmetrics()
    pad = 22
    img = Image.new("RGBA", (w + 2 * pad, ascent + descent + 2 * pad), (0, 0, 0, 0))
    for spread, blur, alpha in ((8, 12, 120), (2, 2, 130)):
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).text(
            (pad, pad + 3),
            text,
            font=f,
            fill=(0, 0, 0, alpha),
            stroke_width=spread,
            stroke_fill=(0, 0, 0, alpha),
        )
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(img).text((pad, pad), text, font=f, fill=fill)
    return img


def _block_top(position: str, block_h: int) -> int:
    top, bottom = SAFE_TOP, HEIGHT - SAFE_BOTTOM
    if position == "upper":
        return top + 70
    if position == "lower":
        return bottom - block_h - 30
    return (top + bottom - block_h) // 2


def _word_sprites(cap: Caption, duration: float) -> list[Sprite]:
    text = apply_case(" ".join(cap.text.split()), cap.case)
    kind = "serif" if cap.look == "serif" else "bold"
    max_w = WIDTH - SAFE_LEFT - SAFE_RIGHT - 40
    size = SIZES[cap.size] + (6 if cap.look in ("sans", "tiktok") else 0)
    while True:
        f = font(kind, size)
        lines = wrap(text, f, max_w)
        if len(lines) <= 4 or size <= 40:
            break
        size -= 4
    ascent, descent = f.getmetrics()
    line_h = int((ascent + descent) * (1.16 if kind == "serif" else 1.1))
    top = _block_top(cap.position, line_h * len(lines))
    centre = SAFE_LEFT + (WIDTH - SAFE_LEFT - SAFE_RIGHT) // 2
    words_total = sum(len(line.split()) for line in lines)
    stagger = min(0.09, max(0.04, 0.3 * duration / max(words_total, 1)))
    sprites: list[Sprite] = []
    space = f.getlength(" ")
    i = 0
    for li, line in enumerate(lines):
        words = line.split()
        line_w = f.getlength(line)
        x = centre - line_w / 2
        y = top + li * line_h
        for word in words:
            img = (
                _outlined(word, f)
                if cap.look == "tiktok"
                else _shadowed(word, f, (255, 255, 255, 255))
            )
            appear = 0.0 if cap.motion in ("fade", "none") else i * stagger
            sprites.append(
                Sprite(
                    img,
                    int(x) - 22,
                    y - 22,
                    appear,
                    rise=18 if cap.motion == "pop" else 12,
                    pop=cap.motion == "pop",
                )
            )
            x += f.getlength(word) + space
            i += 1
    return sprites


def _boxed_sprites(cap: Caption, duration: float) -> list[Sprite]:
    """White rounded boxes behind each line, line by line (the classic reels caption)."""

    text = apply_case(" ".join(cap.text.split()), cap.case)
    size = SIZES[cap.size] - 4
    f = font("bold", size)
    lines = wrap(text, f, WIDTH - SAFE_LEFT - SAFE_RIGHT - 80)
    ascent, descent = f.getmetrics()
    line_h = int((ascent + descent) * 1.22)
    top = _block_top(cap.position, line_h * len(lines))
    centre = SAFE_LEFT + (WIDTH - SAFE_LEFT - SAFE_RIGHT) // 2
    stagger = min(0.22, 0.4 * duration / max(len(lines), 1))
    sprites = []
    for i, line in enumerate(lines):
        w = int(f.getlength(line))
        pad_x, pad_y = 28, 14
        img = Image.new("RGBA", (w + 2 * pad_x, line_h + 2), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle(
            [0, 0, img.width - 1, img.height - 1], radius=16, fill=(255, 255, 255, 245)
        )
        d.text((pad_x, pad_y - 6), line, font=f, fill=(18, 18, 18, 255))
        appear = 0.0 if cap.motion in ("fade", "none") else i * stagger
        sprites.append(Sprite(img, centre - img.width // 2, top + i * line_h, appear, rise=10))
    return sprites


def _note_card(
    cap: Caption,
) -> tuple[Image.Image, int, int, list[str], ImageFont.FreeTypeFont, int, int]:
    """A Notes-app style card; text is typed onto it."""

    f = font("medium", SIZES[cap.size] - 10)
    inner = WIDTH - SAFE_LEFT - SAFE_RIGHT - 110
    earlier = "\n".join(apply_case(m.strip(), cap.case) for _who, m in cap.history[-5:])
    text = apply_case(cap.text.strip(), cap.case)
    lines = (wrap(earlier, f, inner) if earlier else []) + wrap(text, f, inner)
    ascent, descent = f.getmetrics()
    line_h = int((ascent + descent) * 1.25)
    card_w = WIDTH - SAFE_LEFT - SAFE_RIGHT
    card_h = line_h * max(len(lines), 1) + 120
    card = Image.new("RGBA", (card_w + 40, card_h + 40), (0, 0, 0, 0))
    sh = Image.new("RGBA", card.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle(
        [20, 26, card_w + 20, card_h + 26], radius=34, fill=(0, 0, 0, 90)
    )
    card.alpha_composite(sh.filter(ImageFilter.GaussianBlur(12)))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([20, 20, card_w + 20, card_h + 20], radius=34, fill=(253, 251, 245, 250))
    label = font("bold", 30)
    d.text(
        (20 + 50, 20 + 28), (cap.kicker or "Notes").upper(), font=label, fill=(214, 160, 40, 255)
    )
    x = SAFE_LEFT - 20
    y = _block_top(cap.position, card_h)
    typed_before = sum(len(line) for line in (wrap(earlier, f, inner) if earlier else []))
    return card, x, y, lines, f, line_h, typed_before


def _bubble(text: str, mine: bool) -> Image.Image:
    f = font("regular", 54)
    lines = wrap(text, f, 640)
    ascent, descent = f.getmetrics()
    line_h = int((ascent + descent) * 1.12)
    w = max(int(f.getlength(line)) for line in lines) + 64
    h = line_h * len(lines) + 40
    img = Image.new("RGBA", (w + 24, h + 24), (0, 0, 0, 0))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([12, 16, w + 12, h + 16], radius=40, fill=(0, 0, 0, 70))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    d = ImageDraw.Draw(img)
    fill = (10, 132, 255, 255) if mine else (236, 236, 240, 255)
    ink = (255, 255, 255, 255) if mine else (20, 20, 22, 255)
    d.rounded_rectangle([12, 12, w + 12, h + 12], radius=40, fill=fill)
    for i, line in enumerate(lines):
        d.text((12 + 32, 12 + 18 + i * line_h), line, font=f, fill=ink)
    return img


def _typing_bubble() -> Image.Image:
    img = Image.new("RGBA", (210, 124), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([12, 12, 198, 112], radius=46, fill=(236, 236, 240, 255))
    for i in range(3):
        d.ellipse([60 + i * 38 - 12, 50, 60 + i * 38 + 12, 74], fill=(150, 150, 158, 255))
    return img


MINE = {"me", "i", "her", "she", "girl", "girlfriend", "wife", "you", "self"}


def _is_mine(who: str) -> bool:
    return who.strip().lower() in MINE


def _kicker_sprite(text: str) -> Image.Image:
    f = font("bold", 34)
    w = int(f.getlength(text)) + 44
    img = Image.new("RGBA", (w, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, 63], radius=32, fill=(0, 0, 0, 120))
    d.text((22, 11), text, font=f, fill=(255, 255, 255, 240))
    return img


class CaptionTrack:
    """All of a reel's text, pre-drawn; :meth:`draw` puts the right state on a frame."""

    def __init__(self, captions: list[Caption]) -> None:
        self.items: list[tuple[Caption, list[Sprite], dict]] = []
        for cap in captions:
            duration = cap.end - cap.start
            extra: dict = {}
            sprites: list[Sprite] = []
            if cap.look == "note":
                extra["note"] = _note_card(cap)
                extra["cache"] = {}
            elif cap.look == "chat":
                # Keep only as much history as fits above the new message, inside the
                # safe area (oldest messages scroll off the top, like a real chat).
                b = _bubble(cap.text, _is_mine(cap.who))
                room = HEIGHT - SAFE_BOTTOM - (SAFE_TOP + 60) - b.height
                earlier: list[tuple[str, str, Image.Image]] = []
                for who, msg in reversed(cap.history[-6:]):
                    old = _bubble(msg, _is_mine(who))
                    if old.height + 8 > room:
                        break
                    room -= old.height + 8
                    earlier.insert(0, (who, msg, old))
                y = SAFE_TOP + 60
                for who, _msg, old in earlier:
                    x = WIDTH - SAFE_RIGHT - old.width + 30 if _is_mine(who) else SAFE_LEFT - 20
                    sprites.append(Sprite(old, x, y, -1.0, rise=0))
                    y += old.height + 8
                mine = _is_mine(cap.who)
                x = WIDTH - SAFE_RIGHT - b.width + 30 if mine else SAFE_LEFT - 20
                delay = 0.0 if mine else min(0.45, duration * 0.3)
                if not mine and delay:
                    extra["typing"] = (_typing_bubble(), SAFE_LEFT - 20, y, delay)
                sprites.append(Sprite(b, x, y, delay, rise=24, pop=True))
            elif cap.look == "boxed":
                sprites = _boxed_sprites(cap, duration)
            elif cap.text.strip():
                sprites = _word_sprites(cap, duration)
            if cap.kicker and cap.look != "note":
                k = _kicker_sprite(cap.kicker)
                extra["kicker"] = Sprite(k, SAFE_LEFT, SAFE_TOP - 10, 0.0, rise=0)
            self.items.append((cap, sprites, extra))

    def draw(self, frame: Image.Image, t: float) -> Image.Image:
        """``frame`` is RGBA and is drawn on in place; returns it."""

        for cap, sprites, extra in self.items:
            if not (cap.start <= t < cap.end):
                continue
            local = t - cap.start
            out_alpha = 1.0
            if cap.fade_out:
                out_alpha = min(1.0, max(0.0, (cap.end - t) / 0.14))
            if "kicker" in extra:
                k: Sprite = extra["kicker"]
                _paste(frame, k.image, k.x, k.y, min(1.0, local / 0.2) * out_alpha)
            if "note" in extra:
                self._draw_note(frame, cap, extra, local, out_alpha)
                continue
            if "typing" in extra:
                img, x, y, until = extra["typing"]
                if local < until:
                    _paste(frame, img, x, y, min(1.0, local / 0.12) * out_alpha)
            for s in sprites:
                if s.appear < 0:
                    _paste(frame, s.image, s.x, s.y, out_alpha)
                    continue
                p = (local - s.appear) / (0.2 if s.pop else 0.24)
                if p <= 0:
                    continue
                if cap.motion == "none":
                    a, dy = 1.0, 0
                else:
                    a = min(1.0, p * 1.6)
                    dy = int(s.rise * (1 - (_back_out(p) if s.pop else _ease_out(p))))
                _paste(frame, s.image, s.x, s.y + dy, a * out_alpha)
        return frame

    @staticmethod
    def _draw_note(
        frame: Image.Image, cap: Caption, extra: dict, local: float, alpha: float
    ) -> None:
        card, x, y, lines, f, line_h, before = extra["note"]
        duration = cap.end - cap.start
        total = sum(len(line) for line in lines)
        cps = max(24.0, (total - before) / max(duration * 0.6, 0.3))
        delay = 0.2 if not before else 0.05
        shown = total if cap.motion != "type" else before + int(max(0.0, local - delay) * cps)
        shown = min(shown, total)
        cache = extra["cache"]
        key = shown
        if key not in cache:
            img = card.copy()
            d = ImageDraw.Draw(img)
            left = shown
            ty = 20 + 90
            last = (70, ty)
            for line in lines:
                part = line[: max(left, 0)]
                left -= len(line)
                if part:
                    d.text((20 + 50, ty), part, font=f, fill=(28, 28, 30, 255))
                    last = (20 + 50 + int(f.getlength(part)), ty)
                if left <= 0:
                    break
                ty += line_h
            cache[key] = (img, last)
        img, last = cache[key]
        card_alpha = (min(1.0, local / 0.18) if not before else 1.0) * alpha
        _paste(frame, img, x, y, card_alpha)
        if shown < total or int(local * 2.4) % 2 == 0:
            ascent, descent = f.getmetrics()
            cx, cy = last
            bar = Image.new("RGBA", (5, ascent + descent), (214, 160, 40, 255))
            _paste(frame, bar, x + cx + 4, y + cy + 4, card_alpha)


def _paste(frame: Image.Image, sprite: Image.Image, x: int, y: int, alpha: float) -> None:
    if alpha <= 0.01:
        return
    if alpha < 0.99:
        sprite = sprite.copy()
        sprite.putalpha(sprite.getchannel("A").point(lambda v, a=alpha: int(v * a)))
    # alpha_composite needs the sprite inside the frame; crop what falls outside.
    sx0, sy0 = max(0, -x), max(0, -y)
    sx1 = min(sprite.width, frame.width - x)
    sy1 = min(sprite.height, frame.height - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    if (sx0, sy0, sx1, sy1) != (0, 0, sprite.width, sprite.height):
        sprite = sprite.crop((sx0, sy0, sx1, sy1))
    frame.alpha_composite(sprite, (x + sx0, y + sy0))
