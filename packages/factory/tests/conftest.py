from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from PIL import Image

from content_lab_factory.config import FactoryConfig
from content_lab_factory.factory import Factory
from content_lab_factory.providers.images import PlaceholderImageProvider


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
