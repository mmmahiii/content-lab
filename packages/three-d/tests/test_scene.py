"""A planned scene becomes a picture with everybody in it. Needs Blender's own Python modules."""

import json
import sys
from pathlib import Path

import pytest

bpy = pytest.importorskip("bpy")

from content_lab_three_d import reel

CRATE = '<rect x="-80" y="-160" width="160" height="160" fill="#c0392b"/>'
SCENE = {
    "planes": [
        {
            "depth": 1,
            "corner": 0,
            "art": '<rect x="-400" y="-300" width="1880" height="1800" fill="#f1d9b5"/>'
            '<rect x="-400" y="1440" width="1880" height="800" fill="#a9744f"/>',
        }
    ],
    "indoor": True,
    "seconds": 0.1,
    "fps": 10,
    "feet": 1580,
    "background": {"kind": "world", "world": "a place nobody has drawn", "time": "day"},
    "palette": ["#f6e7cf"],
    "lamps": None,
    "weather": [],
    "people": [
        {
            "id": "mia",
            "look": {"skin": "#b9794a", "hair": "bob", "top_color": "#2255ff", "outfit": "tee"},
            "unit": 0.97,
            "delay": 0,
            "acts": [{"at": 0, "action": "point", "expression": "happy", "target": "crate"}],
            "steps": [[330, 0, 1, 0, "stand"]] * 2,
            "hands": [[640, 1300, 1]] * 2,
            "eyes": [None] * 2,
            "seat": 0,
        }
    ],
    "things": [
        {
            "id": "crate",
            "thing": "a crate nobody has modelled",
            "w": 160,
            "h": 160,
            "sits": "stand",
            "place": "floor",
            "markup": False,
            "being": None,
            "art": [CRATE, CRATE],
            "unit": 1,
            "grip": [0, -80],
            "steps": [[760, 1580, 1, 0, 0, 1, -1, 0, 0]] * 2,
        }
    ],
    "pets": [],
    "camera": [[540, 960, 540, 960, 1, 0, 0]] * 2,
}


def test_a_scene_nobody_modelled_is_drawn(tmp_path, monkeypatch, capsys) -> None:
    blocking, job = tmp_path / "blocking.json", tmp_path / "job.json"
    blocking.write_text(json.dumps([None, SCENE]))
    job.write_text(
        json.dumps(
            {"blocking": str(blocking), "out": str(tmp_path / "out"), "scenes": None}
            | {"engine": "cycles", "samples": 2, "scale": 0.1}
        )
    )
    monkeypatch.setattr(sys, "argv", ["blender", "--", str(job)])
    reel.main()
    said = capsys.readouterr().out
    assert "3d scene 1 frame 0" in said and said.rstrip().endswith("3d done")
    # A scene of words alone is left out.
    assert [x.name for x in (tmp_path / "out").iterdir()] == ["scene-1"]
    picture = bpy.data.images.load(str(tmp_path / "out/scene-1/00000.jpg"))
    assert tuple(picture.size) == (108, 192)
    dots = [picture.pixels[i : i + 3] for i in range(0, len(picture.pixels), 4)]
    assert sum(r > 0.4 and r > 2 * g and r > 2 * b for r, g, b in dots) > 60  # the crate
    assert sum(b > 0.4 and b > 1.6 * r for r, g, b in dots) > 60  # her top


def test_a_crude_shape_keeps_its_size_and_loses_its_corners() -> None:
    from content_lab_three_d.shapes import ball
    from content_lab_three_d.stage import Crude

    whole = ball(0.5)
    few = Crude(whole, 3)
    v = few.corners(whole[0])
    assert 6 < len(v) < 30 < len(whole[0])
    assert max(max(f) for f in few.faces) < len(v) and all(len(set(f)) == len(f) > 2 for f in few.faces)
    # Moved on by a later picture, the same corners stay together.
    assert abs(few.corners(whole[0] + 1.0) - v - 1.0).max() < 1e-9
    assert 0.7 < v[:, 2].max() - v[:, 2].min() <= 1.0


def test_every_action_the_app_can_plan_moves_somebody() -> None:
    from content_lab_three_d import acting

    catalog = Path(__file__).parents[2] / "reel-templates/assets/toon/catalog.json"
    words = json.loads(catalog.read_text(encoding="utf-8"))["actions"]
    # Lying and riding are where somebody is (scene.py puts them there), not a movement.
    still = {w for w in words if acting.called(w) == "idle"} - {"idle", "lie", "ride"}
    assert not still
    for word in words:
        for t in (0.0, 0.3, 0.6, 2.0):
            acting.act_named(word)(t, 3.0)


def test_whoever_falls_ends_up_on_the_floor() -> None:
    from content_lab_three_d import acting

    ends = {w: acting.act_named(w)(2.0, 3.0).down for w in ("fall", "slip", "trip", "collapse", "faint")}
    assert all(abs(d) > 75 for d in ends.values())
    assert ends["fall"] < 0 < ends["trip"]  # on their back, and on their front
