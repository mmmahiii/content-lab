from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from content_lab_factory import server
from content_lab_factory.factory import Factory
from content_lab_factory.providers.images import (
    GeneratedImage,
    PlaceholderImageProvider,
    has_real_alpha,
    key_out_green,
)
from content_lab_factory.sounds import pack_sounds
from content_lab_factory.spend import SpendBlocked


def test_placeholder_maker_saves_tagged_draft(factory):
    asset = factory.maker.make(
        kind="background",
        description="soft luxury apartment at dusk",
        tags={"setting": ["apartment"]},
    )
    assert asset["status"] == "draft"
    assert "placeholder" in asset["flags"]
    assert asset["provenance"]["provider"] == "placeholder"
    assert "apartment" in asset["provenance"]["prompt"]
    assert asset["tags"] == {"setting": ["apartment"]}
    cut = factory.maker.make(kind="character", description="tall man in a camel coat")
    assert cut["attrs"]["has_alpha"]


class _PricedFake(PlaceholderImageProvider):
    name = "fake-paid"
    model = "gemini-3-pro-image"

    def estimate_usd(self, count=1):
        return 0.134 * count

    def generate(self, prompt, **kw):
        img = super().generate(prompt, **kw)
        return GeneratedImage(png=img.png, provider=self.name, model=self.model, cost_usd=0.134)


def test_maker_respects_cap(config):
    f = Factory.build(config, image_provider=_PricedFake())
    f.spend.set_cap(0.2)
    f.maker.make(kind="background", description="first")
    assert f.spend.status().spent_gbp == pytest.approx(0.134 * 0.79)
    with pytest.raises(SpendBlocked):
        f.maker.make(kind="background", description="second")
    assert len(f.bank.list(kind="background")) == 1


def test_pause_blocks_paid_images(config, monkeypatch):
    f = Factory.build(config, image_provider=_PricedFake())
    monkeypatch.setattr(server, "factory", lambda: f)
    client = TestClient(server.app)
    client.put("/settings", json={"paused": True})
    blocked = client.post(
        "/assets/generate", json={"kind": "background", "description": "a quiet street"}
    )
    assert blocked.status_code == 402 and blocked.json()["detail"]["reason"] == "paused"
    assert client.get("/spend").json()["status"]["blocked_calls"] == 1


def test_green_key():
    img = Image.new("RGB", (20, 20), (0, 255, 0))
    for x in range(5, 15):
        for y in range(5, 15):
            img.putpixel((x, y), (120, 80, 70))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    assert not has_real_alpha(buf.getvalue())
    keyed = key_out_green(buf.getvalue())
    assert has_real_alpha(keyed)
    out = Image.open(io.BytesIO(keyed))
    assert out.getpixel((0, 0))[3] == 0 and out.getpixel((10, 10))[3] == 255


@pytest.fixture()
def client(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    return TestClient(server.app)


def test_server_flow(client, image_file):
    assert client.get("/health").json() == {"status": "ok"}
    kinds = client.get("/asset-kinds").json()
    assert any(k["name"] == "scene" and k["makeable"] for k in kinds["kinds"])

    with open(image_file(), "rb") as fh:
        res = client.post(
            "/assets",
            data={"kind": "background", "title": "Penthouse", "tags": '{"setting": ["penthouse"]}'},
            files={"file": ("pent.png", fh, "image/png")},
        )
    assert res.status_code == 201, res.text
    asset = res.json()
    assert asset["id"] == "BG_0001" and asset["status"] == "approved"
    assert client.get("/assets/BG_0001/thumb").status_code == 200
    assert client.get("/assets/BG_0001/file").status_code == 200

    res = client.post(
        "/assets",
        data={"kind": "hook", "text": "He never told me this…", "tags": "niche:couples, secret"},
    )
    assert res.status_code == 201 and res.json()["tags"] == {
        "niche": ["couples"],
        "other": ["secret"],
    }
    assert client.post("/assets", data={"kind": "background"}).status_code == 422

    gen = client.post(
        "/assets/generate", json={"kind": "scene", "description": "couple on a balcony"}
    )
    assert gen.status_code == 201 and gen.json()["status"] == "draft"
    assert (
        client.patch(f"/assets/{gen.json()['id']}", json={"status": "approved"}).json()["status"]
        == "approved"
    )

    pick = client.post(
        "/assets/resolve", json={"kind": "background", "tags": {"setting": ["penthouse"]}}
    ).json()
    assert pick["decision"] == "reuse" and pick["asset_id"] == "BG_0001"

    detail = client.get("/assets/BG_0001").json()
    assert detail["history"]["versions"][0]["version"] == 1

    overview = client.get("/overview").json()
    # 3 made here, plus the starter sound effects added to every bank.
    assert overview["assets"]["total"] == 3 + len(pack_sounds())
    assert overview["capabilities"]["image_maker"]["real"] is False

    assert client.put("/settings", json={"paused": True}).json()["paused"] is True
    # Stand-in images are free, so pause does not stop them; nothing is recorded as spend.
    free = client.post(
        "/assets/generate", json={"kind": "background", "description": "a quiet street"}
    )
    assert free.status_code == 201
    assert client.get("/spend").json()["status"]["calls"] == 0
    assert client.get("/assets/NOPE_1").status_code == 404


def test_reuse_check_knows_when_nothing_can_be_made(config, monkeypatch):
    f = Factory.build(config, image_provider=_PricedFake())
    monkeypatch.setattr(server, "factory", lambda: f)
    client = TestClient(server.app)
    # Music can't be generated, so an empty bank means "nothing", not "make one".
    assert client.post("/assets/resolve", json={"kind": "music"}).json()["decision"] == "none"
    assert (
        client.post("/assets/resolve", json={"kind": "background"}).json()["decision"] == "create"
    )
    client.put("/settings", json={"paused": True})
    assert client.post("/assets/resolve", json={"kind": "background"}).json()["decision"] == "none"
    assert f.spend.status().calls == 0
