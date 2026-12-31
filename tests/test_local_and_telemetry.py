from types import SimpleNamespace

import pytest

from backend import llm, telemetry
from backend.config import Settings
from backend.local_search import parse_filter
from backend.rag_safety import NO_ANSWER, validate_citations

DOCS = [{"id": "a", "source_file": "p.txt", "page_number": 1}]
CITE = "[Source: p.txt | Page: 1 | ChunkID: a]"


def test_filter_honours_grouping_and_quoting():
    match = parse_filter("(is_active eq true or is_active eq null) and (department eq 'IT')")
    assert match({"department": "IT"}) and not match({"department": "HR", "is_active": True})
    assert parse_filter("source_file eq 'O''Brien and co.txt'")({"source_file": "O'Brien and co.txt"})
    with pytest.raises(ValueError):
        parse_filter("page_number gt 1")


def test_every_claim_line_needs_a_citation():
    cited = f"## IT\nSteps:\n- Call IT. {CITE}"
    assert validate_citations(cited, DOCS) == cited
    assert validate_citations(f"- Call IT. {CITE}\n- Pay the ransom.", DOCS) == NO_ANSWER


def test_local_backends_are_refused_outside_local_mode():
    with pytest.raises(ValueError, match="APP_MODE=local"):
        Settings(APP_MODE="cloud", AI_PROVIDER="local")


def test_model_usage_and_cost_are_recorded(monkeypatch):
    response = SimpleNamespace(content=[SimpleNamespace(type="text", text="ok")],
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=500))

    class Client:
        def __init__(self, api_key):
            self.messages = SimpleNamespace(create=lambda **kwargs: response)

    monkeypatch.setattr(llm, "Anthropic", Client)
    monkeypatch.setattr(telemetry.settings, "LLM_INPUT_COST_PER_MTOK", 2.0)
    monkeypatch.setattr(telemetry.settings, "LLM_OUTPUT_COST_PER_MTOK", 10.0)
    with telemetry.track_usage() as calls:
        llm.generate_text("s", "q")
    summary = telemetry.summarize(calls)
    assert summary["input_tokens"] == 1000 and summary["estimated_cost_usd"] == 0.007
