"""Keep provider request details out of the UI, job history and logs."""

from types import SimpleNamespace
from unittest.mock import Mock

import anthropic
import pytest
from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.providers.errors import provider_message
from content_lab_factory.providers.images import GeminiImageProvider


@pytest.mark.parametrize(
    ("status", "guidance"),
    [(400, "input"), (401, "key"), (404, "model"), (429, "quota"), (503, "busy")],
)
def test_provider_guidance_does_not_repeat_request_data(status, guidance, caplog):
    error = RuntimeError("private-request-data")
    error.status_code = status
    message = provider_message("Gemini", error)
    assert "Gemini" in message and guidance in message
    assert str(status) in caplog.text
    assert "private-request-data" not in message + caplog.text


def test_gemini_busy_is_actionable_in_generation_and_settings(factory, monkeypatch, caplog):
    client = Mock()
    client.interactions.create.side_effect = RuntimeError(
        "503 service_unavailable at https://example.invalid/?key=private-request-data"
    )
    client.models.get.side_effect = client.interactions.create.side_effect
    provider = GeminiImageProvider("unused", factory.config.image_model, client=client)
    monkeypatch.setattr(provider, "BUSY_WAITS_S", ())
    monkeypatch.setattr(factory.maker, "provider", provider)
    monkeypatch.setattr(server, "factory", lambda: factory)
    with TestClient(server.app) as api:
        image = api.post("/assets/generate", json={"kind": "background", "description": "tomato"})
        check = api.post("/settings/keys/check")
    assert image.status_code == 502
    assert "temporarily busy" in image.json()["detail"]
    assert check.json()["gemini"]["ok"] is False
    assert "try again" in check.json()["gemini"]["message"]
    assert "private-request-data" not in image.text + check.text + caplog.text
    assert factory.spend.reserved_gbp() == 0


def test_eyes_does_not_save_the_sdk_error(factory, image_file, monkeypatch, caplog):
    parse = Mock(side_effect=anthropic.AnthropicError("schema is too complex private-request-data"))
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse)))
    monkeypatch.setattr(factory.writer.claude, "_client", client)
    monkeypatch.setattr(factory.writer.claude, "enabled", True)
    sighting = factory.eyes.add_screenshot(image_file(), run=False)
    assert sighting["status"] == "failed"
    assert "response format" in sighting["error"]
    assert "private-request-data" not in str(sighting) + caplog.text
    assert factory.spend.reserved_gbp() == 0


@pytest.mark.parametrize("service", ["Claude", "ChatGPT"])
def test_writer_error_does_not_echo_private_api_details(service):
    error = RuntimeError("private-request-data")
    error.status_code = 400
    error.body = {"message": "Schema is too complex. private-request-data"}
    message = provider_message(service, error)
    assert service in message and "private-request-data" not in message


def test_openai_message_only_includes_the_api_diagnostic():
    error = RuntimeError("private-request-data")
    error.status_code = 400
    error.body = {"message": "Unsupported parameter: 'reasoning.effort'."}
    assert provider_message("ChatGPT", error) == (
        "ChatGPT (HTTP 400) — Unsupported parameter: 'reasoning.effort'."
    )
