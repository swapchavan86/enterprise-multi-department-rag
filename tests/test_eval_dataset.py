"""The evaluation set must stay in step with the checked-in sample documents.

The question bank intentionally covers policies that are not all distributed in
this repository. Skip evidence checks for source documents that are absent from
the checkout, and verify that every referenced document that *is* present is
checked against its evidence. The missing-source list is explicit so omissions
remain visible instead of becoming opaque FileNotFoundError tracebacks.
"""
import json
import re
from pathlib import Path

from backend.ingestion.adapter import to_legacy_pages
from backend.ingestion.providers.native import NativeDocumentParser

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DOCS = ROOT / "sample_docs"


def _normalize(text):
    return re.sub(r"\\s+", " ", text).casefold()


def test_every_expected_phrase_exists_in_its_source_document():
    cases = json.loads((ROOT / "evals/questions.json").read_text(encoding="utf-8"))["cases"]
    pages = {}
    missing_sources = set()

    for case in cases:
        name = case["source_file"]
        if not name:
            assert case["evidence"] == []
            continue

        source_path = SAMPLE_DOCS / name
        if not source_path.is_file():
            missing_sources.add(name)
            continue

        if name not in pages:
            parsed = NativeDocumentParser().parse(source_path.read_bytes(), name)
            pages[name] = [_normalize(page["text"]) for page in to_legacy_pages(parsed)]

        for phrase in case["evidence"]:
            assert any(_normalize(phrase) in page for page in pages[name]), case["id"]

    assert len(cases) >= 30
    assert missing_sources == {
        "HR_Employee_Lifecycle_and_Workplace_Conduct_Policy_v1.0.pdf",
        "Health_Information_Protection_and_Occupational_Health_Policy_v1.0.pdf",
        "IT_Enterprise_Technology_Governance_and_Security_Policy_v1.0.pdf",
    }
