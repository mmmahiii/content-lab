from __future__ import annotations

import os
import stat
from unittest.mock import patch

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

    with patch("os.open", wraps=os.open) as opened:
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
    if os.name == "nt":
        # Windows stat only exposes the read-only flag. Check the requested mode
        # on the actual temporary file that gets renamed into place.
        modes = [
            call.args[2]
            for call in opened.call_args_list
            if str(call.args[0]).startswith(str(fresh.keys.path.parent / "keys."))
            and str(call.args[0]).endswith(".tmp")
        ]
        assert modes == [0o600]
    else:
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

    fresh.writer.claude.check = refuse
    out = client.post("/settings/keys/check").json()
    assert out["anthropic"]["ok"] is False and "refused" in out["anthropic"]["message"]
    fresh.writer.claude.check = lambda: "Claude Opus 5.5"
    assert client.post("/settings/keys/check").json()["anthropic"]["ok"] is True


def test_concurrent_saves_keep_both_keys(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    store = KeyStore(tmp_path)
    for _ in range(20):
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(store.save, [{"anthropic": KEY_A}, {"gemini": KEY_G}]))
        assert store.saved() == {"anthropic": KEY_A, "gemini": KEY_G}
        store.save({"anthropic": "", "gemini": ""})


def test_saved_claude_key_reaches_quick_reel_after_restart(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    data = tmp_path / "data"
    KeyStore(data).save({"anthropic": KEY_A})
    f = Factory.build(FactoryConfig.from_env({"CONTENT_LAB_DATA_DIR": str(data)}))
    try:
        assert os.environ.get("ANTHROPIC_API_KEY") == KEY_A
    finally:
        f.db.close()
        os.environ.pop("ANTHROPIC_API_KEY", None)


def test_cheapest_models_by_default_and_switchable(fresh):
    client = TestClient(server.app)
    view = client.get("/settings/keys").json()["models"]
    assert view["anthropic"]["current"] == "claude-haiku-5-5"
    assert view["gemini"]["current"] == "gemini-3.1-flash-lite-image"
    assert all(o["pence"] > 0 for o in view["anthropic"]["options"])
    r = client.put("/settings/models", json={"anthropic": "claude-opus-5-5"})
    assert r.status_code == 200
    assert fresh.writer.model == "claude-opus-5-5"
    assert r.json()["models"]["anthropic"]["current"] == "claude-opus-5-5"
    assert client.put("/settings/models", json={"gemini": "nope"}).status_code == 422


def test_rejected_model_change_saves_nothing(fresh):
    client = TestClient(server.app)
    r = client.put("/settings/models", json={"anthropic": "claude-opus-5-5", "gemini": "nope"})
    assert r.status_code == 422
    assert fresh.db.get_setting("llm_model", None) is None
