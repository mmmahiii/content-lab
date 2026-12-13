from __future__ import annotations

import os
import stat

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.config import FactoryConfig
from content_lab_factory.factory import Factory
from content_lab_factory.keys import KeyStore

KEY_A = "sk-ant-test-" + "a" * 30
KEY_G = "AIza" + "g" * 35


@pytest.fixture()
def fresh(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    config = FactoryConfig.from_env({"CONTENT_LAB_DATA_DIR": str(tmp_path / "data")})
    f = Factory.build(config)
    monkeypatch.setattr(server, "factory", lambda: f)
    yield f
    f.db.close()
    os.environ.pop("ANTHROPIC_API_KEY", None)


def test_keys_saved_privately_and_applied_without_restart(fresh):
    client = TestClient(server.app)
    view = client.get("/settings/keys").json()
    assert view["keys"]["anthropic"]["set"] is False
    assert view["capabilities"]["image_maker"]["real"] is False

    r = client.put("/settings/keys", json={"anthropic": f"  '{KEY_A}' ", "gemini": KEY_G})
    assert r.status_code == 200
    body = r.json()
    assert KEY_A not in r.text and KEY_G not in r.text  # never echoed back
    assert body["keys"]["anthropic"] == {
        "label": "Claude",
        "set": True,
        "source": "saved",
        "hint": "…aaaa",
    }
    assert body["capabilities"]["writer"]["real"] is True
    assert body["capabilities"]["image_maker"]["real"] is True
    assert fresh.maker.provider.name == "gemini"
    assert stat.S_IMODE(fresh.keys.path.stat().st_mode) == 0o600
    assert KeyStore(fresh.config.data_dir).saved()["anthropic"] == KEY_A

    # A restart picks the saved keys up too.
    again = Factory.build(
        FactoryConfig.from_env({"CONTENT_LAB_DATA_DIR": str(fresh.config.data_dir)})
    )
    assert again.writer.enabled and again.maker.provider.name == "gemini"
    again.db.close()

    # Removing a key goes back to the stand-in.
    body = client.put("/settings/keys", json={"gemini": ""}).json()
    assert body["keys"]["gemini"]["set"] is False and fresh.maker.provider.name == "placeholder"


def test_bad_key_is_refused(fresh):
    client = TestClient(server.app)
    assert client.put("/settings/keys", json={"anthropic": "hello there"}).status_code == 422


def test_check_reports_in_plain_words(fresh):
    client = TestClient(server.app)
    out = client.post("/settings/keys/check").json()
    assert out["anthropic"]["ok"] is False and out["gemini"]["ok"] is False
    client.put("/settings/keys", json={"anthropic": KEY_A})

    def refuse():
        raise RuntimeError("Error code: 401 - invalid x-api-key")

    fresh.writer.check = refuse
    out = client.post("/settings/keys/check").json()
    assert out["anthropic"]["ok"] is False and "refused" in out["anthropic"]["message"]
    fresh.writer.check = lambda: "Claude Opus 5.5"
    assert client.post("/settings/keys/check").json()["anthropic"]["ok"] is True
