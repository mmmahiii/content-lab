from __future__ import annotations

from content_lab_factory.reels import colour
from content_lab_factory.reels.design import _LOUD

PAL = colour.theme_palette("newsprint")


def _run(bg, *layers):
    design = {"direction": {"palette": PAL}, "scenes": [{"background": bg, "layers": list(layers)}]}
    notes: list[str] = []
    colour.harmonise(design, PAL, notes, _LOUD)
    return design["scenes"][0]["layers"], notes


def test_every_theme_reads_ink_on_its_backgrounds() -> None:
    for name, (bg, surface, ink, *_rest) in colour.THEMES.items():
        assert colour.ratio(ink, bg) >= 7, name
        assert colour.ratio(ink, surface) >= 4.5, name


def test_themes_differ_per_reel_and_avoid_recent_ones() -> None:
    picks = {colour.pick_theme(f"REEL_{i:04d}") for i in range(40)}
    assert len(picks) > 15
    first = colour.pick_theme("REEL_0001")
    assert colour.pick_theme("REEL_0001", [f"bold look · {first}"]) != first


def test_white_words_on_a_yellow_plate_turn_dark() -> None:
    text = {
        "kind": "text",
        "text": "stop buying tubs of dip",
        "x": 90,
        "y": 300,
        "w": 800,
        "size": 80,
        "color": "#ffffff",
        "plate": "box",
        "plate_color": "#ffd400",
        "emphasis": ["dip"],
        "emphasis_style": "colour",
        "emphasis_color": "#ffd400",
    }
    (out,), _ = _run({"kind": "solid", "colors": ["#f4f1ea"]}, text)
    assert colour.ratio(out["color"], out["plate_color"]) >= 4.5
    assert colour.ratio(out["emphasis_color"], out["plate_color"]) >= 3


def test_a_highlight_never_matches_its_plate() -> None:
    text = {
        "kind": "text",
        "text": "about 5 minutes",
        "x": 90,
        "y": 300,
        "w": 800,
        "size": 80,
        "color": "#ffd400",
        "plate": "highlight",
        "plate_color": "#1f4fd1",
        "emphasis": ["minutes"],
        "emphasis_style": "highlight",
        "emphasis_color": "#1f4fd1",
    }
    (out,), _ = _run({"kind": "solid", "colors": ["#f4f1ea"]}, text)
    assert colour.ratio(out["emphasis_color"], "#111111") >= 7
    assert out["emphasis_color"] != out["plate_color"]


def test_dark_words_on_a_blue_gradient_become_readable() -> None:
    text = {
        "kind": "text",
        "text": "no cooking, 5 mins, done",
        "x": 90,
        "y": 600,
        "w": 800,
        "size": 70,
        "color": "#1f4fd1",
        "plate": "none",
    }
    (out,), _ = _run({"kind": "gradient", "colors": ["#f4f1ea", "#1f4fd1", "#e63022"]}, text)
    backs = ["#f4f1ea", "#1f4fd1", "#e63022"]
    if out.get("plate") == "box":
        assert colour.ratio(out["color"], out["plate_color"]) >= 4.5
    else:
        assert min(colour.ratio(out["color"], b) for b in backs) >= 4.5


def test_a_star_never_covers_words_and_draws_underneath() -> None:
    text = {
        "kind": "text",
        "text": "that cloudy water is thick",
        "x": 90,
        "y": 300,
        "w": 800,
        "size": 90,
        "color": "#141414",
    }
    star = {"kind": "shape", "shape": "star", "x": 600, "y": 380, "w": 220, "h": 200}
    layers, _ = _run({"kind": "solid", "colors": ["#f4f1ea"]}, text, star)
    shapes = [la for la in layers if la["kind"] == "shape"]
    if shapes:
        assert layers[0]["kind"] == "shape"
        assert not colour._overlap(colour.box(shapes[0]), colour.box(text))


def test_colours_snap_to_the_theme_but_skin_stays() -> None:
    person = {
        "kind": "character",
        "x": 300,
        "y": 900,
        "w": 420,
        "h": 820,
        "skin": "#8d5524",
        "top_color": "#123456",
        "hair_color": "#2b1d14",
    }
    (out,), _ = _run({"kind": "world", "world": "city", "colors": ["#000000", "#ff0000"]}, person)
    assert out["skin"] == "#8d5524" and out["hair_color"] == "#2b1d14"
    assert out["top_color"] in PAL


def test_words_in_a_room_read_over_whatever_the_camera_puts_behind_them() -> None:
    palette = colour.theme_palette(next(iter(colour.THEMES)))
    design = {
        "scenes": [
            {
                "background": {"kind": "world", "world": "kitchen", "colors": palette[:3]},
                "layers": [
                    {"kind": "text", "text": "your eggs", "x": 80, "y": 240, "w": 900, "size": 90},
                    {"kind": "sticker", "sticker": "star", "x": 900, "y": 1600, "size": 160},
                ],
            }
        ]
    }
    colour.harmonise(design, palette, [], set())
    words = design["scenes"][0]["layers"][0]
    assert words["stroke_width"] >= 8
    assert colour.ratio(words["color"], words["stroke"]) >= 4.5


def test_plate_without_colour_and_border_plates() -> None:
    palette = colour.theme_palette(next(iter(colour.THEMES)))
    bg, ink = palette[0], palette[2]
    boxed = {"kind": "text", "text": "hi", "plate": "box", "color": ink}
    colour._fix_text(boxed, [bg], palette)
    assert boxed["plate_color"]
    framed = {"kind": "text", "text": "hi", "plate": "outline-box", "color": ink}
    colour._fix_text(framed, [bg], palette)
    assert colour.ratio(framed["color"], bg) >= 4.5


def test_unreadable_highlight_becomes_a_full_box() -> None:
    palette = ["#1f2a22", "#2e3a30", "#f2efe6", "#e0b020", "#3d6b4f", "#c0392b"]
    la = {"kind": "text", "text": "drain a tin", "plate": "highlight", "plate_color": "#e0b020"}
    colour._fix_text(la, ["#1f2a22"], palette)
    assert la["plate"] == "box"
    assert colour.ratio(la["color"], la["plate_color"]) >= 4.5


def test_words_never_sit_on_a_drawn_person() -> None:
    text = {
        "kind": "text",
        "text": "use it like egg white",
        "x": 80,
        "y": 900,
        "w": 900,
        "size": 80,
    }
    person = {"kind": "character", "x": 100, "y": 800, "w": 420, "h": 820}
    layers = [text, person]
    colour.declutter(layers, notes := [], 0)
    assert layers.index(person) < layers.index(text)
    lifted = text["y"] < 800 - 80
    assert lifted or text.get("plate") == "box"
    assert notes or text.get("plate") == "box"


def test_lifted_words_avoid_other_figures_and_media_stays_behind() -> None:
    words = {"kind": "text", "text": "egg white", "x": 80, "y": 900, "w": 900, "size": 80}
    low = {"kind": "character", "x": 100, "y": 800, "w": 420, "h": 820}
    high = {"kind": "character", "x": 560, "y": 300, "w": 420, "h": 400}
    picture = {"kind": "media", "media": 0, "x": 0, "y": 760, "w": 1080, "h": 640}
    layers = [words, picture, low, high]
    colour.declutter(layers, [], 0)
    assert words["plate"] == "box" and words["y"] == 900
    assert layers.index(picture) < layers.index(low) < layers.index(words)
