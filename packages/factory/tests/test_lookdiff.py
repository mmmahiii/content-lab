"""What the good copy measures, on pictures made here: no reel, no AI."""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

from content_lab_factory.studio import lookdiff


def _ring(wide=6, glow=0, colour="#f5d77a", ground="#070d22") -> Image.Image:
    img = Image.new("RGB", (540, 960), ground)
    if glow:
        ImageDraw.Draw(img).ellipse((120, 330, 420, 630), outline=colour, width=wide + glow)
        img = img.filter(ImageFilter.GaussianBlur(glow / 2))
    ImageDraw.Draw(img).ellipse((120, 330, 420, 630), outline=colour, width=wide)
    return img


def _off(a: Image.Image, b: Image.Image) -> str:
    return " | ".join(what for _, what in lookdiff.differences(lookdiff.facts(a), lookdiff.facts(b)))


def test_alike_is_alike() -> None:
    assert _off(_ring(), _ring()) == "" and lookdiff.gap(lookdiff.facts(_ring()), lookdiff.facts(_ring())) == 0


def test_a_missing_glow_a_thin_line_and_another_colour_are_named() -> None:
    assert "ours needs more glow" in _off(_ring(glow=24), _ring())
    assert "ours needs less glow" in _off(_ring(), _ring(glow=24))
    assert "px thick" in _off(_ring(wide=14), _ring(wide=5))
    assert "bright parts are #f5d77a there" in _off(_ring(), _ring(colour="#ffffff"))
    assert "the ground is" in _off(_ring(), _ring(ground="#301010"))


def test_it_works_on_a_light_ground_too() -> None:
    assert "px thick" in _off(_ring(wide=14, colour="#202020", ground="#ffffff"), _ring(wide=5, colour="#202020", ground="#ffffff"))


def test_fine_threads_are_seen() -> None:
    threads = _ring()
    pen = ImageDraw.Draw(threads)
    for n in range(80):
        pen.line((20 + n * 6, 680, 30 + n * 6, 900), fill="#5a4c35", width=1)
    assert "fine detail" in _off(threads, _ring())


def test_a_painted_scene_is_not_measured_like_things_on_a_ground() -> None:
    painted = Image.new("RGB", (540, 960), "#70a050")
    pen = ImageDraw.Draw(painted)
    for n in range(12):
        pen.rectangle((n * 45, 100 + n * 20, n * 45 + 30, 700 + n * 20), fill=("#d06040", "#f0e0b0", "#304060")[n % 3])
    assert "glow" not in lookdiff.told(lookdiff.facts(painted)) and "fills the whole screen there" in _off(painted, _ring())


def _sentences(apart: float) -> list[Image.Image]:
    """Three sentences of six words, two seconds each, at six pictures a second."""

    out = []
    for n in range(54):
        t, img = n / 6 % 3, Image.new("RGB", (540, 960), "#070d22")
        line = n // 18
        for w in range(6):
            if 0.3 + w * apart <= t:
                ImageDraw.Draw(img).text((20 + w * 85, 150 + line * 8), "MWHE"[line:] + "M", fill="#ffffff", font_size=34)
        out.append(img)
    return out


def test_it_tells_a_whole_sentence_from_word_by_word() -> None:
    band = (0.13, 0.26)
    assert lookdiff.words_come(_sentences(0), 6, band)["how"] == "whole"
    parts = lookdiff.words_come(_sentences(0.25), 6, band)
    assert parts["how"] == "parts" and 0.6 < parts["over"] < 1.6
    assert lookdiff.words_come([Image.new("RGB", (540, 960))] * 30, 6, band) is None
