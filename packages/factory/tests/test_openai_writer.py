from __future__ import annotations

from types import SimpleNamespace

from pydantic import BaseModel

from content_lab_factory.providers.openai_llm import OpenAIWriter, RoutedWriter


class Out(BaseModel):
    text: str


class FakeResponses:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def parse(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(
            output_parsed=Out(text="hi"),
            usage=SimpleNamespace(
                input_tokens=1000, output_tokens=200, input_tokens_details=SimpleNamespace(cached_tokens=0)
            ),
        )


def test_claude_is_default_chatgpt_ready_once_chosen(factory):
    w = factory.writer
    assert isinstance(w, RoutedWriter)
    assert w.preferred == "anthropic"
    w.set_preferred("openai")
    assert w.active_name == "anthropic"  # ChatGPT chosen but no OpenAI key: Claude (or nothing)
    fake = SimpleNamespace(responses=FakeResponses())
    w.openai = OpenAIWriter(spend=factory.spend, client=fake)
    assert w.active_name == "openai"
    out = w.structured(purpose="test", system="s", prompt="p", output=Out, model="claude-haiku-5-5")
    assert out.text == "hi"
    call = fake.responses.calls[0]
    assert call["model"] == "gpt-6-luna" and call["text_format"] is Out
    row = factory.db.one("SELECT * FROM spend WHERE provider = 'openai'")
    assert row and row["cost_gbp"] > 0
    w.set_preferred("anthropic")
    assert w.preferred == "anthropic"


def test_settings_writer_route(factory, monkeypatch):
    from fastapi.testclient import TestClient

    from content_lab_factory import server

    monkeypatch.setattr(server, "factory", lambda: factory)
    client = TestClient(server.app)
    view = client.get("/settings/keys").json()
    assert view["writer"]["preferred"] == "anthropic"
    assert "openai" in view["keys"]
    view = client.put("/settings/writer", json={"provider": "openai"}).json()
    assert view["writer"]["preferred"] == "openai"


def test_openai_key_alone_does_not_opt_in(factory):
    writer = factory.writer
    writer.use_openai_key("test")
    assert writer.active is writer.claude and not writer.enabled
    writer.claude.enabled = True
    assert writer.active is writer.claude and writer.enabled
    writer.set_preferred("openai")
    assert writer.active is writer.openai
