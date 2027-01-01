from types import SimpleNamespace

import pytest

from backend import llm


def test_anthropic_chat_uses_environment_model(monkeypatch):
    calls = {}
    class Messages:
        def create(self, **kwargs):
            calls.update(kwargs)
            return SimpleNamespace(content=[SimpleNamespace(type="text", text="answer")])
    class Client:
        def __init__(self, api_key):
            assert api_key == "anthropic-key"
            self.messages = Messages()
    monkeypatch.setattr(llm, "Anthropic", Client)
    monkeypatch.setattr(llm.settings, "LLM_MODEL", "claude-sonnet-test")
    monkeypatch.setattr(llm.settings, "ANTHROPIC_API_KEY", "anthropic-key")
    assert llm.generate_text("system", "question", 100) == "answer"
    assert calls["model"] == "claude-sonnet-test"



def test_empty_provider_response_fails(monkeypatch):
    class Messages:
        def create(self, **kwargs):
            return SimpleNamespace(content=[])
    class Client:
        def __init__(self, api_key):
            self.messages = Messages()
    monkeypatch.setattr(llm, "Anthropic", Client)
    with pytest.raises(RuntimeError, match="empty model response"):
        llm.generate_text("system", "question")
