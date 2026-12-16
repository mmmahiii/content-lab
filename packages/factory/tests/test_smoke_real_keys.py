"""The laptop key check must never generate anything or echo provider errors."""

from __future__ import annotations

import runpy
from pathlib import Path
from unittest.mock import MagicMock, call

import pytest

from content_lab_factory.db import Database
from content_lab_factory.keys import KeyStore

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "smoke_real_keys.py"


@pytest.fixture
def smoke(config, monkeypatch):
    monkeypatch.setenv("CONTENT_LAB_DATA_DIR", str(config.data_dir))
    for name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    claude, gemini = MagicMock(), MagicMock()
    monkeypatch.setattr("anthropic.Anthropic", claude)
    monkeypatch.setattr("google.genai.Client", gemini)
    return runpy.run_path(str(SCRIPT))["main"], claude, gemini


def test_smoke_uses_saved_overrides_and_only_free_lookups(config, smoke, monkeypatch, capsys):
    main, claude, gemini = smoke
    monkeypatch.setenv("ANTHROPIC_API_KEY", "unused")
    monkeypatch.setenv("GOOGLE_API_KEY", "environment-example")
    store = KeyStore(config.data_dir)
    store.save({"anthropic": "local-example-for-testing"})
    db = Database(config.db_path)
    db.set_setting("llm_model", "selected-claude")
    db.set_setting("image_model", "selected-gemini")
    db.close()
    before = config.db_path.read_bytes()
    claude_models = claude.return_value.__enter__.return_value.models
    gemini_models = gemini.return_value.__enter__.return_value.models
    claude_models.retrieve.return_value.id = "selected-claude"
    gemini_models.get.return_value.name = "models/selected-gemini"

    assert main() == 0
    claude.assert_called_once_with(api_key="local-example-for-testing", timeout=20, max_retries=0)
    gemini.assert_called_once_with(
        api_key="environment-example",
        http_options={"timeout": 20_000, "retry_options": {"attempts": 1}},
    )
    assert claude_models.method_calls == [call.retrieve("selected-claude")]
    assert gemini_models.method_calls == [call.get(model="selected-gemini")]
    for client in (claude, gemini):
        client.return_value.__exit__.assert_called_once()
    assert config.db_path.read_bytes() == before
    out, err = capsys.readouterr()
    assert "Claude passed" in out and "Gemini passed" in out
    assert "example" not in out + err


def test_smoke_missing_keys_is_offline_and_creates_no_data(config, smoke, capsys):
    main, claude, gemini = smoke
    assert main() == 1
    assert not config.data_dir.exists()
    claude.assert_not_called()
    gemini.assert_not_called()
    out = capsys.readouterr().out
    assert "Claude key missing" in out and "Gemini key missing" in out


def test_smoke_keeps_checking_after_failure_and_hides_details(smoke, monkeypatch, capsys):
    main, claude, gemini = smoke
    monkeypatch.setenv("ANTHROPIC_API_KEY", "mock-private-value")
    monkeypatch.setenv("GEMINI_API_KEY", "mock-second-value")
    denied = RuntimeError("private request with mock-private-value")
    denied.status_code = 401
    claude.return_value.__enter__.return_value.models.retrieve.side_effect = denied
    limit = RuntimeError("private request with mock-second-value")
    limit.code = 429
    gemini.return_value.__enter__.return_value.models.get.side_effect = limit

    assert main() == 1
    out, err = capsys.readouterr()
    assert "Check your key" in out and "quota" in out
    assert "private" not in out + err and "value" not in out + err
