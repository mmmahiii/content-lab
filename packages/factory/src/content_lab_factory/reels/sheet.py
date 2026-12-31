"""Draws everything a narrated reel needs that nobody has drawn yet: one picture, one hand.

A text model asked for an SVG types out shapes blind, and its pancake was a blob, its heat dial a
clock (REEL_0076). Here an image model draws all of a reel's new things side by side on one sheet,
for the price of one picture. Each is cut out and traced into flat shapes, so it stays sharp at any
size, sits on the same shelf as every other drawing and is free the next time."""

from __future__ import annotations

import io
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter

from content_lab_factory.providers.images import GeminiImageProvider, ImageProviderError
from content_lab_factory.spend import SpendBlocked, image_cost_usd

log = logging.getLogger(__name__)

#: Better than the app's usual image model at the same price a picture.
MODEL = "gemini-nano-banana-3"
#: How many fit: columns, rows, shape of the sheet.
LAYOUTS = ((1, 1, "1:1"), (2, 2, "1:1"), (3, 2, "3:2"), (3, 3, "1:1"), (4, 3, "4:3"))
MOST = 12
_LONGEST = 300  # px beside a person of 820, for what has no known size
#: More than a picture model thinks for when it is asked to think as little as it can.
_THOUGHTS = {"gemini-3.1-flash-lite-image": 300}  # it never thought at all
_MOST_THOUGHTS = 1500
#: Says in the drawing itself that it came off a sheet.
MARK = "data-by='sheet'"
_CHARS = 60_000  # of one traced drawing

PROMPT = """A sheet of {n} separate cartoon illustrations for a short video, in an even grid of {cols} \
columns and {rows} rows, on a plain, pure white background (#ffffff).

- One subject to a cell, centred, as big as fits with a wide empty gap all round it. Nothing touches or \
crosses into the next cell. No grid lines, frames, floor, backdrop or cast shadows.
- All by the same hand: clean flat cartoon, one bold dark outline that goes all the way round \
without a gap, solid flat colours with one darker \
tone for the shaded side. No gradients, texture, glow or photographic detail.
- Each is the thing the way everybody pictures it, from the angle that shows most, in its real colours and \
proportions, with what its description says made big and obvious. Somebody seeing it alone on a phone for \
one second can say what it is.
- Only what its description names is in the cell: nothing extra on it, in it or beside it (a well has no bucket \
unless it says so).
- An object is there by itself, also one that somebody uses or holds: no hand, arm or person with it, unless \
its description has them.
- Where hands or people are described they are simple cartoon ones doing exactly that.
- Names that differ only by -2 or -3 are the same thing in another state: same shape, size and colours.
- No writing, letters, numbers, labels, logos or brands unless a description asks for that very word or number, and then exactly that. \
A price, rate, total or date that its description doesn't give in figures is plain grey lines, never a made-up one.

The cells, left to right and top to bottom:
{cells}{spare}"""


#: A description that asks for a word or a number on the thing.
_WRITTEN = re.compile(r"\d|[\"“”]|\b(?:read(?:s|ing)|say(?:s|ing)|spell(?:s|ing)|words?|letters?|numbers?|written|labell?ed|titled|marked)\b", re.IGNORECASE)


def _blank(told: str) -> str:
    """Said at the thing itself: the rule for the whole sheet didn't stop a receipt headed "RECEINT" and a
    calendar headed "Calenary" (REEL_0090)."""

    return "" if _WRITTEN.search(told) else " (no writing anywhere on it; where it would have text, plain grey lines)"


def layout(n: int) -> tuple[int, int, str]:
    return next(lay for lay in LAYOUTS if lay[0] * lay[1] >= n)


class SheetPainter:
    """Paints sheets for one reel out of what that reel may spend. Never fails a reel."""

    def __init__(self, provider: Any, spend: Any, reel_id: str, keep_gbp: float = 0.0025, folder: Path | None = None) -> None:  # fmt: skip
        self.provider, self.spend, self.reel_id, self.folder = provider, spend, reel_id, folder
        self.keep_gbp = keep_gbp  # for the checks that come after it
        self.enabled = isinstance(provider, GeminiImageProvider) or bool(
            getattr(provider, "paints_sheets", False)
        )

    def price_gbp(self) -> float:
        """What has to be left for a sheet: the most the cheaper painter can cost. The better one is used
        when there is more, but a good plan drawn by the cheaper one beats the other way round (REEL_0087)."""

        return float(self.spend.to_gbp(min(map(_most_usd, self._makers()))))

    def _makers(self) -> list[Any]:
        usual = self.provider
        if not isinstance(usual, GeminiImageProvider):
            return [usual]
        # Left to itself it thought for 1.6p over REEL_0078's sheet, and took that reel over its 10p.
        return [
            usual.with_model(m, thinking="minimal") for m in dict.fromkeys((MODEL, usual.model))
        ]

    def _within_reach(self) -> list[Any]:
        """The usual image model costs less at the most than the better one: it thinks for less."""

        left = self.spend.reel_left_gbp(self.reel_id) - self.keep_gbp
        return [m for m in self._makers() if self.spend.to_gbp(_most_usd(m)) <= left]

    def affordable(self) -> bool:
        return self.enabled and bool(self._within_reach())

    def __call__(self, wanted: dict[str, str]) -> dict[str, dict[str, Any]]:
        """``wanted``: name to what it looks like. Gives back the drawings that came out."""

        names = list(wanted)[:MOST]
        if not names or not self.affordable():
            return {}
        cols, rows, ratio = layout(len(names))
        spare = cols * rows - len(names)
        prompt = PROMPT.format(
            n=len(names), cols=cols, rows=rows,
            cells="\n".join(f"{i}. {n.replace('-', ' ')}: {wanted[n] or n}{_blank(wanted[n] or n)}" for i, n in enumerate(names, 1)),
            spare=f"\nLeave the last {spare} cell{'s' if spare > 1 else ''} empty." if spare else "",
        )  # fmt: skip
        try:
            png = self._picture(prompt, ratio, len(names))
            if not png:
                return {}
            if self.folder:  # paid for, so it can always be looked at and cut out again
                self.folder.mkdir(parents=True, exist_ok=True)
                (
                    self.folder / f"sheet-{len(list(self.folder.glob('sheet-*.png'))) + 1}.png"
                ).write_bytes(png)
            got = cells(png, names, cols, rows)
            if lost := [n for n in names if n not in got]:
                log.warning("Sheet for %s: %s could not be cut out", self.reel_id, ", ".join(lost))
            return got
        except Exception as exc:  # noqa: BLE001 - the text model can still draw them
            log.warning("Sheet not used for %s: %s", self.reel_id, exc)
            return {}

    def _picture(self, prompt: str, ratio: str, count: int) -> bytes | None:
        for provider in self._within_reach():
            try:
                hold = self.spend.authorize(
                    provider=provider.name, model=provider.model, purpose="draw_sheet",
                    estimate_gbp=self.spend.to_gbp(_most_usd(provider)), subject=self.reel_id,
                )  # fmt: skip
            except SpendBlocked as exc:
                log.warning("Sheet not drawn for %s: %s", self.reel_id, exc)
                return None
            bill = {"provider": provider.name, "model": provider.model, "purpose": "draw_sheet", "subject": self.reel_id, "reservation": hold}  # fmt: skip
            try:
                made = provider.generate(prompt, aspect_ratio=ratio, transparent=False)
            except ImageProviderError as exc:
                charged = bool(getattr(exc, "maybe_charged", False))
                self.spend.record(cost_usd=_most_usd(provider) if charged else 0.0, status="failed", **bill)  # fmt: skip
                log.warning("Sheet failed for %s on %s: %s", self.reel_id, provider.model, exc)
                if charged:
                    return None
                continue
            except BaseException:
                self.spend.release(hold)
                raise
            self.spend.record(cost_usd=made.cost_usd, units={"things": count, **made.meta}, **bill)
            return made.png
        return None


def _most_usd(provider: Any) -> float:
    if isinstance(provider, GeminiImageProvider):
        return image_cost_usd(provider.model, 1, thought_tokens=_THOUGHTS.get(provider.model, _MOST_THOUGHTS))
    return float(provider.estimate_usd(1))


def cut_out(png: bytes) -> Image.Image:
    """The sheet with nothing behind the drawings, whether or not the model left it clear."""

    img = Image.open(io.BytesIO(png)).convert("RGBA")
    if img.getchannel("A").getextrema()[0] < 250:
        return img
    w, h = img.size
    flat = img.convert("RGB")
    paper = (255, 0, 254)
    r, g, b = flat.getpixel((0, 0))
    keyed = g > 180 and g - max(r, b) > 90  # the plain green that was asked for instead
    edge = [(x, y) for x in range(0, w, 16) for y in (0, h - 1)]
    edge += [(x, y) for y in range(0, h, 16) for x in (0, w - 1)]
    for at in edge:
        if flat.getpixel(at) != paper:
            ImageDraw.floodfill(flat, at, paper, thresh=60)
    mask = Image.new("L", (w, h), 255)
    mask.putdata([0 if p == paper or (keyed and p[1] - max(p[0], p[2]) > 110) else 255 for p in flat.getdata()])  # fmt: skip
    # The outermost ring is half paper: left on, it is a pale rim on every coloured ground.
    img.putalpha(mask.filter(ImageFilter.MinFilter(3)))
    return img


def _pieces(alpha: Image.Image) -> list[tuple[list[tuple[int, int]], tuple[float, float]]]:
    """Everything that hangs together on a small copy of the sheet, with where its middle is."""

    w, h = alpha.size
    data = alpha.tobytes()
    seen = bytearray(w * h)
    out = []
    for start in range(w * h):
        if seen[start] or data[start] < 60:
            continue
        seen[start] = 1
        todo, spots = [start], []
        while todo:
            i = todo.pop()
            x, y = i % w, i // w
            spots.append((x, y))
            for nx in (x - 1, x, x + 1):
                for ny in (y - 1, y, y + 1):
                    j = ny * w + nx
                    if 0 <= nx < w and 0 <= ny < h and not seen[j] and data[j] >= 60:
                        seen[j] = 1
                        todo.append(j)
        xs, ys = [p[0] for p in spots], [p[1] for p in spots]
        out.append((spots, ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)))
    return out


def cells(png: bytes, names: list[str], cols: int, rows: int) -> dict[str, dict[str, Any]]:
    """Each drawing by the cell its middle is in, so one that leans over the line stays whole."""

    sheet = cut_out(png)
    k = max(1, max(sheet.size) // 256)
    small = sheet.getchannel("A").resize(
        (max(1, sheet.width // k), max(1, sheet.height // k)), Image.BOX
    )
    masks = [Image.new("L", small.size, 0) for _ in names]
    for spots, (mx, my) in _pieces(small):
        # The nearest drawing's own cell: with cells left empty, the model likes to centre the rest.
        cell = min(
            range(len(names)),
            key=lambda i: (
                abs(mx * cols / small.width - i % cols - 0.5) ** 2
                + abs(my * rows / small.height - i // cols - 0.5) ** 2
            ),
        )
        xs, ys = {p[0] for p in spots}, {p[1] for p in spots}
        if (
            len(xs) > 1.4 * small.width / cols
            and cols > 1
            or len(ys) > 1.4 * small.height / rows
            and rows > 1
        ):
            raise ValueError("the drawings ran into each other")
        for spot in spots:
            masks[cell].putpixel(spot, 255)
    lone_by: dict[str, Image.Image] = {}
    for name, mask in zip(names, masks, strict=True):
        box = mask.getbbox()
        if not box or (box[2] - box[0]) * (box[3] - box[1]) < 60:
            continue
        # A little wider than it is: the drawing's own edge is the one to cut along.
        whole = mask.filter(ImageFilter.MaxFilter(3)).resize(sheet.size, Image.NEAREST)
        lone = Image.new("RGBA", sheet.size, (0, 0, 0, 0))
        lone.paste(sheet, (0, 0), whole)
        lone_by[name] = lone.crop(lone.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox())
    out = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        drawn = list(pool.map(traced, lone_by.values()))
    for (name, lone), svg in zip(lone_by.items(), drawn, strict=True):
        if svg:
            by = _LONGEST / max(lone.size)
            out[name] = {"svg": svg, "w": round(lone.width * by), "h": round(lone.height * by), "by": "sheet", "sits": "stand"}  # fmt: skip
    return out


#: Colours looked for, how near two may be and stay two, and the smallest speck: finest first.
#: Fewer colours go before bigger specks: a letter on a button is a speck too, and REEL_0096's card machine
#: offered "LOCA" and its receipts "$18 50".
PASSES = ((48, 16, 1), (40, 24, 3), (24, 30, 3), (24, 30, 5), (14, 40, 4), (14, 40, 9))


def _flat(img: Image.Image, colours: int, apart: int) -> Image.Image:
    """The few flat colours it was meant to have. An image model's flat red is a hundred reds that
    differ by a hair, and every patch of them was traced: eleven of REEL_0078's twelve drawings came
    out too heavy to use."""

    few = img.quantize(colours, method=Image.MAXCOVERAGE, kmeans=2, dither=Image.Dither.NONE)
    raw = few.getpalette() or []
    used = {i: n for n, i in few.getcolors() or []}
    kept: list[tuple[int, int, int]] = []
    table = list(range(256))
    names: dict[int, tuple[int, int, int]] = {}
    for i in sorted(used, key=lambda i: -used[i]):
        mine = (raw[3 * i], raw[3 * i + 1], raw[3 * i + 2])
        like = min(kept, key=lambda k: _far(k, mine), default=None)
        if like is None or _far(like, mine) > apart:
            kept.append(mine)
            like = mine
        names[i] = like
    for i, colour in names.items():
        table[i] = kept.index(colour)
    flat = few.point(table)
    flat.putpalette([c for colour in kept for c in colour])
    # Lone specks and ragged borders take the colour round them.
    return flat.filter(ImageFilter.ModeFilter(5)).convert("RGB")


def _far(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return float(sum((x - y) ** 2 for x, y in zip(a, b, strict=True)) ** 0.5)


def traced(img: Image.Image) -> str | None:
    """A cut-out drawing as flat shapes: the finest version that is light enough."""

    import vtracer

    up = max(1, min(3, round(1000 / max(img.size))))
    size = (img.width * up, img.height * up)
    # What was see-through is black underneath, which would bleed in at the edges.
    solid = img.convert("RGB").resize(size, Image.LANCZOS)
    alpha = img.getchannel("A").resize(size, Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.2 * up)).point(lambda a: 255 if a > 127 else 0)
    svg = None
    for colours, apart, speckle in PASSES:
        done = _flat(solid, colours, apart).convert("RGBA")
        done.putalpha(alpha)
        # The tracer only leaves out what is see-through when it meets enough of it on a few sample rows.
        # A drawing that fills its cell had black corners (REEL_0096), so the first and last are empty.
        framed = Image.new("RGBA", (done.width, done.height + 2), (0, 0, 0, 0))
        framed.paste(done, (0, 1))
        done = framed
        how = vtracer.Config(
            hierarchical="stacked", mode="spline", filter_speckle=speckle * up, color_precision=8,
            layer_difference=0, corner_threshold=60, length_threshold=5.0, splice_threshold=45,
            path_precision=0, optimize=0, simplify=1.0,
        )  # fmt: skip
        raw = how.convert_pixels(done.tobytes(), done.width, done.height)
        paths = re.findall(r'<path d="([^"]*)" fill="(#\w+)"', raw)
        if not paths:
            continue
        drawn = "".join(f"<path d='{d}' fill='{fill}'/>" for d, fill in paths)
        svg = f"<svg {MARK} viewBox='0 0 {done.width} {done.height}'>{drawn}</svg>"
        if len(svg) <= _CHARS:
            break
    # Heavier than hoped is still far better than what a text model would type out instead.
    return svg if svg and len(svg) <= 2 * _CHARS else None
