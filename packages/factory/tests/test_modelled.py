"""The Real 3D level: Blender found or fetched, run, and its pictures made into clips."""

import hashlib
import io
import json
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

from content_lab_factory.reels import modelled
from content_lab_factory.render import blender

STAND_IN = """\
import json, os, pathlib, shutil, sys
job = json.loads(pathlib.Path(sys.argv[-1]).read_text())
for n, plan in enumerate(json.loads(pathlib.Path(job["blocking"]).read_text())):
    if plan is None:
        continue
    folder = pathlib.Path(job["out"]) / f"scene-{n}"
    folder.mkdir(parents=True)  # fails where another design's pictures were left
    for frame in range(round(plan["seconds"] * plan["fps"])):
        shutil.copy(os.environ["PICTURE"], folder / f"{frame:05d}.jpg")
        print(f"3d scene {n} frame {frame} 0.1s", flush=True)
"""


@pytest.fixture
def program(tmp_path, monkeypatch):
    """A stand-in for Blender that hands back the same picture every time."""

    def make(ending: str = 'print("3d done")') -> Path:
        from PIL import Image

        picture = tmp_path / "picture.jpg"
        Image.new("RGB", (72, 128), "teal").save(picture)
        script = tmp_path / "blender"
        script.write_text(f"#!{sys.executable}\n{STAND_IN}{ending}\n")
        script.chmod(0o755)
        monkeypatch.setenv("PICTURE", str(picture))
        monkeypatch.setenv("CONTENT_LAB_BLENDER", str(script))
        return script

    return make


@pytest.fixture
def planned(monkeypatch):
    def plan(props, folder, fps=15):
        plans = [{"seconds": 0.4, "fps": 15}, None, {"seconds": 0.2, "fps": 15}]
        path = folder / "blocking.json"
        path.write_text(json.dumps(plans))
        return path, plans

    monkeypatch.setattr(modelled, "plan", plan)


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in is a script")
def test_every_built_scene_becomes_a_clip(tmp_path, program, planned) -> None:
    if not shutil.which("ffmpeg"):
        pytest.skip("needs ffmpeg")
    program()
    (tmp_path / "modelled/scene-0").mkdir(parents=True)
    heard: list[tuple[int, int]] = []
    made = modelled.build(
        {}, tmp_path, tools=tmp_path / "tools", say=lambda done, of: heard.append((done, of))
    )
    # The scene of words alone is left to the browser.
    assert made["filmed"] == ["modelled-0.mp4", None, "modelled-2.mp4"]
    assert all((tmp_path / name).stat().st_size for name in made["filmed"] if name)
    assert made["record"]["pictures"] == 9 and heard[-1] == (9, 9)


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in is a script")
@pytest.mark.parametrize("ending", ["", 'sys.exit("out of memory")'])
def test_a_drawing_that_stops_early_is_not_used(tmp_path, program, planned, ending) -> None:
    program(ending)
    with pytest.raises(modelled.ModelledError, match="Blender stopped"):
        modelled.build({}, tmp_path, tools=tmp_path / "tools")


@pytest.fixture
def website(tmp_path):
    """Blender's download folder, as files. Says what fingerprint it gives."""

    def make(fingerprint: str = "") -> str:
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as z:
            z.writestr(f"{blender.NAME}/blender.exe", "program")
        site = tmp_path / "site"
        site.mkdir()
        (site / f"{blender.NAME}.zip").write_bytes(packed.getvalue())
        found = fingerprint or hashlib.sha256(packed.getvalue()).hexdigest()
        (site / f"blender-{blender.VERSION}.sha256").write_text(f"{found}  {blender.NAME}.zip\n")
        return site.as_uri() + "/"

    return make


@pytest.fixture
def none_installed(monkeypatch):
    monkeypatch.delenv("CONTENT_LAB_BLENDER", raising=False)
    monkeypatch.setattr(blender.shutil, "which", lambda _: None)
    monkeypatch.setattr(blender, "ROOM_NEEDED", 0)


def test_blender_is_fetched_once(tmp_path, website, none_installed) -> None:
    tools = tmp_path / "tools"
    path = blender.ready(tools, site=website(), platform="win32")
    assert Path(path).read_text() == "program"
    assert blender.ready(tools, site="file:///nowhere/", platform="win32") == path
    assert [x.name for x in tools.iterdir()] == [blender.NAME]


def test_a_damaged_download_is_never_run(tmp_path, website, none_installed) -> None:
    with pytest.raises(blender.BlenderError, match="damaged"):
        blender.ready(tmp_path / "tools", site=website("0" * 64), platform="win32")
    assert not list((tmp_path / "tools").iterdir())


def test_nothing_is_fetched_without_room(tmp_path, website, none_installed, monkeypatch) -> None:
    monkeypatch.setattr(blender, "ROOM_NEEDED", 10**18)
    with pytest.raises(blender.BlenderError, match="disk space"):
        blender.ready(tmp_path / "tools", site=website(), platform="win32")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_the_lowest_level_has_big_square_pixels_and_few_colours(tmp_path) -> None:
    import subprocess

    from PIL import Image

    sky = Image.linear_gradient("L").resize((162, 288))
    Image.merge("RGB", (sky, sky.rotate(180), sky)).save(tmp_path / "00000.png")
    for level in (modelled.quality.ROUGH, modelled.quality.GOOD):
        out = tmp_path / f"{level}.png"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", "1", "-i", str(tmp_path / "00000.png"),
             "-vf", modelled._finish(modelled.LOOKS[level]), "-frames:v", "1", str(out)],
            check=True,
        )  # fmt: skip
    rough = Image.open(tmp_path / f"{modelled.quality.ROUGH}.png").convert("RGB")
    fine = Image.open(tmp_path / f"{modelled.quality.GOOD}.png").convert("RGB")
    assert rough.size == fine.size == (1080, 1920)
    assert len(rough.getcolors(1 << 21)) <= 24 < len(fine.getcolors(1 << 21))


def test_each_level_shows_more_than_the_one_below() -> None:
    looks = [
        modelled.LOOKS[k] for k in ("modelled-rough", "modelled-quick", "modelled-good", "modelled")
    ]
    assert [x.fps for x in looks] == sorted({x.fps for x in looks})
    assert all(30 % x.fps == 0 for x in looks)
    assert looks[0].boxes < looks[1].boxes and not looks[2].boxes and not looks[3].boxes


def test_real_light_gets_its_colour_back_and_the_other_levels_stay_as_drawn() -> None:
    graded = [k for k, look in modelled.LOOKS.items() if "saturation" in modelled._finish(look)]
    assert graded == [modelled.quality.MODELLED]
