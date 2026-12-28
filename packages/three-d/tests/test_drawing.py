"""Any drawing the app has can be read and made solid. Needs Blender's own Python modules."""

import pytest

pytest.importorskip("bpy")

from content_lab_three_d import drawing

LOAF = (
    '<g transform="translate(0 -50)"><rect x="-100" y="-50" width="200" height="100" fill="#d98a3d"/>'
    '<path d="M-60 -20 L-20 20" stroke="#ffffff" stroke-width="10" fill="none"/></g>'
)


def test_it_stands_where_it_was_drawn_with_each_layer_in_front_of_the_last() -> None:
    body, line = drawing.read(LOAF)
    assert body.fill == "#d98a3d" and line.stroke == "#ffffff" and not line.fill
    made = drawing.solid(LOAF, unit=0.001)
    assert made.low[0] == pytest.approx(-0.1, abs=0.01)
    assert made.high[1] - made.low[1] == pytest.approx(0.1, abs=0.01)
    assert len(made.parts) == 2


def test_painted_light_is_left_out() -> None:
    glow = '<circle cx="0" cy="-40" r="30" fill="#ffffff" opacity="0.12"/>'
    assert len(drawing.solid(LOAF + glow, unit=0.001).parts) == 2
    assert drawing.solid(glow, unit=0.001) is None


def test_a_drawing_inside_the_drawing_fits_its_box() -> None:
    inner = '<svg x="-100" y="-200" width="200" height="200" viewBox="0 0 10 10">'
    [mark] = drawing.read(inner + '<rect x="5" y="0" width="5" height="10" fill="#c0392b"/></svg>')
    points = mark.rings[0].points
    assert points.min(axis=0) == pytest.approx((0, -200))
    assert points.max(axis=0) == pytest.approx((100, 0))
