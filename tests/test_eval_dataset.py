"""The eval set must stay in step with the sample documents."""
import json
import re
from pathlib import Path

from backend.ingestion.adapter import to_legacy_pages
from backend.ingestion.providers.native import NativeDocumentParser

ROOT = Path(__file__).resolve().parents[1]


def _normalize(text):
    return re.sub(r"\s+", " ", text).casefold()


def test_every_expected_phrase_exists_in_its_source_document():
    cases = json.loads((ROOT / "evals/questions.json").read_text(encoding="utf-8"))["cases"]
    pages = {}
    for case in cases:
        name = case["source_file"]
        if not name:
            assert case["evidence"] == []
            continue
        if name not in pages:
            parsed = NativeDocumentParser().parse((ROOT / "sample_docs" / name).read_bytes(), name)
            pages[name] = [_normalize(page["text"]) for page in to_legacy_pages(parsed)]
        for phrase in case["evidence"]:
            assert any(_normalize(phrase) in page for page in pages[name]), case["id"]
    assert len(cases) >= 30
