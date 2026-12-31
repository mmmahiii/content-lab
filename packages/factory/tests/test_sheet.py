"""All of a narrated reel's new things, drawn on one sheet by the image model."""

from __future__ import annotations

import io
import re

import pytest
from PIL import Image, ImageDraw
from test_explain import filled, item, picture, specs

from content_lab_factory.providers.images import GeneratedImage, ImageProviderError
from content_lab_factory.reels import design, explain, propmaker, sheet


def drawing(cols: int, rows: int, n: int, paper=(0, 0, 0, 0), size: int = 900) -> bytes:
    """A round red thing with a small yellow spot in each cell."""

    img = Image.new("RGBA", (size, size), paper)
    pen = ImageDraw.Draw(img)
    w, h = size / cols, size / rows
    for i in range(n):
        x, y = (i % cols + 0.5) * w, (i // cols + 0.5) * h
        r = min(w, h) * (0.4 - 0.02 * i)
        pen.ellipse((x - r, y - r, x + r, y + r), fill=(20, 20, 30, 255))
        pen.ellipse((x - r * 0.9, y - r * 0.9, x + r * 0.9, y + r * 0.9), fill=(220, 40, 40, 255))
        pen.ellipse((x - r * 0.2, y - r * 0.2, x + r * 0.2, y + r * 0.2), fill=(250, 210, 40, 255))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


class Artist:
    name, model, paints_sheets = "artist", "sheets-1", True

    def __init__(self, png: bytes | None = None, usd: float = 0.0336) -> None:
        self.png, self.usd, self.asked = png, usd, []

    def estimate_usd(self, count: int = 1) -> float:
        return self.usd * count

    def generate(self, prompt: str, *, references=(), aspect_ratio="9:16", transparent=False):
        self.asked.append(prompt)
        if self.png == b"":
            raise ImageProviderError("no")
        n = int(re.search(r"sheet of (\d+)", prompt)[1])
        cols, rows, _ = sheet.layout(n)
        return GeneratedImage(self.png or drawing(cols, rows, n), self.name, self.model, self.usd)


@pytest.mark.parametrize("paper", [(0, 0, 0, 0), (255, 255, 255, 255), (0, 255, 0, 255)])
def test_every_drawing_is_cut_out_and_keeps_its_colours(paper) -> None:
    got = sheet.cells(drawing(3, 2, 5, paper), ["a", "b", "c", "d", "e"], 3, 2)
    assert list(got) == ["a", "b", "c", "d", "e"]
    for art in got.values():
        fills = [
            tuple(int(f[i : i + 2], 16) for i in (0, 2, 4))
            for f in re.findall(r"fill='#(\w{6})'", art["svg"])
        ]
        assert any(r > 180 and g < 90 for r, g, _ in fills), "the red body"
        assert any(r > 200 and g > 160 and b < 110 for r, g, b in fills), "the small yellow spot"
        assert not any(g > 200 and r < 60 for r, g, _ in fills), "nothing of the paper"
        assert propmaker.mended(art["svg"]) and len(art["svg"]) < sheet._CHARS
        assert abs(art["w"] - art["h"]) < 12


def test_a_sheet_as_a_model_really_hands_it_over_loses_nothing() -> None:
    """REEL_0078 paid for twelve drawings and could use one: every patch of slightly different red was
    traced by itself until the drawing was too heavy."""

    import random

    clean = Image.open(io.BytesIO(drawing(4, 3, 12, (255, 255, 255, 255), 1184))).convert("RGB")
    rng = random.Random(1)
    blotch = Image.new("L", (60, 60))
    blotch.putdata([rng.randrange(256) for _ in range(3600)])
    blotches = blotch.resize(clean.size, Image.BICUBIC).convert("RGB")
    grain = Image.effect_noise(clean.size, 14).convert("RGB")
    messy = Image.blend(Image.blend(clean, blotches, 0.08), grain, 0.05).point(
        lambda v: min(255, int(v * 1.12))
    )
    out = io.BytesIO()
    messy.save(out, "JPEG", quality=80)
    names = [f"thing-{i}" for i in range(12)]
    got = sheet.cells(out.getvalue(), names, 4, 3)
    assert list(got) == names
    for art in got.values():
        fills = [
            tuple(int(f[i : i + 2], 16) for i in (0, 2, 4))
            for f in re.findall(r"fill='#(\w{6})'", art["svg"])
        ]
        assert any(r > 200 and g > 160 and b < 130 for r, g, b in fills), "the small yellow spot"
        assert len(art["svg"]) < 2 * sheet._CHARS < design.MOST_SVG and design.sanitize_svg(
            art["svg"]
        )


def test_drawings_that_ran_into_each_other_are_not_used() -> None:
    img = Image.open(io.BytesIO(drawing(3, 2, 6)))
    ImageDraw.Draw(img).rectangle((50, 200, 850, 260), fill=(0, 0, 0, 255))
    out = io.BytesIO()
    img.save(out, "PNG")
    with pytest.raises(ValueError, match="ran into"):
        sheet.cells(out.getvalue(), list("abcdef"), 3, 2)


def test_two_drawings_centred_on_the_sheet_are_both_found() -> None:
    img = Image.new("RGBA", (900, 900), (0, 0, 0, 0))
    pen = ImageDraw.Draw(img)
    pen.ellipse((50, 300, 400, 650), fill=(220, 40, 40, 255))
    pen.ellipse((500, 260, 850, 610), fill=(40, 40, 220, 255))
    out = io.BytesIO()
    img.save(out, "PNG")
    assert list(sheet.cells(out.getvalue(), ["a", "b"], 2, 2)) == ["a", "b"]


def furnished(factory, artist, reel="REEL_0001", writer=None):
    shelf = propmaker.Shelf(factory.db, sheet.SheetPainter(artist, factory.spend, reel))
    form = filled(
        [
            picture("one", item("thing", "pancake", looks="torn ragged pancake in a black pan")),
            picture("one", item("thing", "kettle")),
            picture("one", item("thing", "zorbulator", looks="a brass zorbulator, handle bent")),
        ]
    )
    doc = explain.to_document(form, specs("the pancake and the kettle and the zorbulator"))
    drawn = explain.furnish(doc, looks=explain.special(form), shelf=shelf, writer=writer, reel_id=reel, look="")  # fmt: skip
    things = [it for p in doc["scenes"][0]["layers"][0]["pictures"] for it in p["items"]]
    return drawn, things, shelf


def test_a_reels_new_things_are_one_picture_and_free_the_next_time(factory) -> None:
    artist = Artist()
    drawn, things, _ = furnished(factory, artist)
    assert len(artist.asked) == 1 and len(drawn) == 2
    # The library's plain kettle joins in for nothing, and isn't counted as painted for this reel.
    assert "torn ragged pancake" in artist.asked[0] and "kettle: an ordinary kettle" in artist.asked[0]
    assert "kettle" not in drawn and all(sheet.MARK in t["markup"] for t in things)
    assert factory.spend.spent_on("REEL_0001") == pytest.approx(factory.spend.to_gbp(0.0336))
    _, again, _ = furnished(factory, artist, "REEL_0002")
    assert (
        len(artist.asked) == 1
        and sheet.MARK in again[0]["markup"]
        and sheet.MARK in again[1]["markup"]
    )


def test_no_sheet_without_the_money_or_when_it_fails(factory) -> None:
    dear = Artist(usd=0.2)
    furnished(factory, dear)
    assert not dear.asked and factory.spend.spent_on("REEL_0001") == 0
    broken = Artist(png=b"")
    drawn, things, _ = furnished(factory, broken)
    assert broken.asked and not drawn
    assert any(t["thing"] == "kettle" and not t.get("markup") for t in things)  # the library's own
    assert factory.spend.spent_on("REEL_0001") == 0 and factory.spend.reserved_gbp() == 0


def test_what_the_image_model_drew_is_never_swapped_for_typed_shapes(factory) -> None:
    artist = Artist()
    _, _, shelf = furnished(factory, artist)
    form = filled(
        [picture("one", item("thing", "pancake", looks="torn ragged pancake in a black pan"))]
    )
    doc = explain.to_document(form, specs("the pancake"))
    painted = explain.special(form)
    explain.furnish(doc, looks=painted, shelf=shelf, writer=None, reel_id="REEL_0001", look="")
    [name] = painted
    rest = {"shelf": shelf, "model": "strong", "reel_id": "REEL_0001", "look": "", "cheap": "cheap", "budget": 0.05}  # fmt: skip
    # Money for a second sheet: drawn again, told what it was taken for.
    assert explain.repaint(doc, painted, {name: "a biscuit"}, writer=None, **rest) == [name]
    assert "taken for: a biscuit" in artist.asked[-1]
    # None left: it stays as it is, and nobody is asked to type one out.
    shelf.painter.provider = Artist(usd=0.2)
    assert explain.repaint(doc, painted, {name: "a biscuit"}, writer=None, **rest) == []


def test_the_usual_image_model_draws_it_when_the_better_one_is_out_of_reach(factory) -> None:
    from content_lab_factory.providers.images import GeminiImageProvider

    painter = sheet.SheetPainter(
        GeminiImageProvider("unused", "gemini-3.1-flash-lite-image", client=object()),
        factory.spend,
        "REEL_0001",
    )
    first, usual = painter._makers()
    assert (first.thinking, usual.thinking) == ("minimal", "minimal")
    assert first.model == sheet.MODEL and [m.model for m in painter._within_reach()] == [
        first.model,
        usual.model,
    ]
    for left, models in ((0.034, [usual.model]), (0.027, [])):
        spent = factory.spend.reel_left_gbp("REEL_0001") - left
        factory.spend.record(
            provider="x",
            model="x",
            purpose="x",
            subject="REEL_0001",
            cost_usd=spent / factory.spend.to_gbp(1),
        )
        assert [m.model for m in painter._within_reach()] == models
    # What a plan has to leave for it is the cheaper one's price.
    assert painter.price_gbp() < 0.0275


def test_a_thing_with_no_words_asked_for_is_told_to_stay_blank():
    """REEL_0090 showed a receipt headed "RECEINT" and a calendar headed "Calenary"."""

    assert "no writing" in sheet._blank("a wall calendar with one day circled")
    assert sheet._blank("small pile of notes with a tag reading £8") == ""
    assert sheet._blank('a door sign, "closed"') == ""


def test_small_letters_survive_and_corners_stay_empty():
    """REEL_0096: a card machine offered "LOCA", receipts said "$18 50" and full cells had black corners."""

    from PIL import ImageFont

    img = Image.new("RGBA", (220, 240), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.polygon([(8, 0), (212, 0), (220, 60), (220, 240), (0, 240), (0, 60)], fill="#8794a0")
    for i in range(500):  # shading, enough to send it to a coarser pass
        x, y = 4 + (i * 37) % 208, 100 + (i * 61) % 130
        d.rectangle((x, y, x + 1 + i % 5, y + 1 + i % 4), fill=(110 + i % 90, 120 + i % 80, 130 + i % 70, 255))
    d.rectangle((20, 40, 200, 90), fill="#dfe8ee")
    d.text((30, 52), "L L L", font=ImageFont.load_default(size=16), fill="#101418")
    svg = sheet.traced(img)
    assert svg and len(svg) <= sheet._CHARS * 2
    dark = [p for p, f in re.findall(r"<path d='([^']*)' fill='#(\w{6})'", svg) if max(bytes.fromhex(f)) < 90]
    assert len(dark) >= 3
    assert not any(p.startswith("M0,0") for p in dark)
    assert "never a made-up one" in sheet.PROMPT
