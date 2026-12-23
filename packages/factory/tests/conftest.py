from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from PIL import Image

from content_lab_factory import media
from content_lab_factory.config import FactoryConfig
from content_lab_factory.factory import Factory
from content_lab_factory.providers.images import PlaceholderImageProvider
from content_lab_factory.sounds import PACK_DIR


@pytest.fixture(scope="session", autouse=True)
def _probe_bundled_effects_once() -> Iterator[None]:
    """Each worker probes the shipped files once. Every bank still imports its own copies."""
    shipped = {media.sha256_file(path) for path in PACK_DIR.glob("*.ogg")}
    original = media.probe_av
    results = {}

    def probe(path: Path, ffprobe_bin: str = "ffprobe"):
        if path.suffix != ".ogg" or (digest := media.sha256_file(path)) not in shipped:
            return original(path, ffprobe_bin)
        key = (ffprobe_bin, digest)
        if key not in results:
            info = original(path, ffprobe_bin)
            if not info:
                return info
            results[key] = info
        return results[key].copy()

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(media, "probe_av", probe)
        yield


@pytest.fixture()
def short_pov_preview(monkeypatch: pytest.MonkeyPatch) -> None:
    """For workflow tests using three 1.2s stills, draw six frames per beat.

    Keep real full-size encoding, audio, all six QA samples and packaging. Opt in
    explicitly so animation, narration and media tests run at production cadence.
    """
    from content_lab_factory.render import edit

    monkeypatch.setattr(edit, "FPS", 5)


@pytest.fixture(autouse=True)
def _classic_render_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    # The designed (browser) render needs Node and a headless Chrome; tests that want it
    # say so. Everything else exercises the classic render and the fallback.
    monkeypatch.setenv("CONTENT_LAB_DESIGNED", "0")


@pytest.fixture()
def config(tmp_path: Path) -> FactoryConfig:
    return FactoryConfig.from_env({"CONTENT_LAB_DATA_DIR": str(tmp_path / "data")})


@pytest.fixture()
def factory(config: FactoryConfig) -> Iterator[Factory]:
    f = Factory.build(config, image_provider=PlaceholderImageProvider())
    yield f
    f.db.close()


@pytest.fixture()
def image_file(tmp_path: Path):
    def make(name: str = "bg.png", size=(540, 960), alpha: bool = False) -> Path:
        path = tmp_path / name
        mode = "RGBA" if alpha else "RGB"
        colour = (200, 180, 160, 0) if alpha else (200, 180, 160)
        img = Image.new(mode, size, colour)
        if alpha:
            for x in range(size[0] // 4, 3 * size[0] // 4):
                for y in range(size[1] // 4, 3 * size[1] // 4):
                    img.putpixel((x, y), (40, 30, 30, 255))
        img.save(path)
        return path

    return make
