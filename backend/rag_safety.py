"""Prompt-injection-resistant evidence serialization and citation validation."""

import json
import re

NO_ANSWER = "I cannot find this information in the uploaded knowledge base."
_CITATION_PATTERN = re.compile(
    r"\[Source:\s*(.*?)\s*\|\s*Page:\s*(\d+)\s*\|\s*ChunkID:\s*([^\]\s]+)\s*\]"
)


def build_grounding_payload(query: str, retrieved_docs: list[dict]) -> str:
    """Serialize evidence as JSON so document text cannot escape its data field."""
    evidence = []
    for document in retrieved_docs:
        evidence.append({
            "chunk_id": str(document.get("id", "")),
            "department": str(document.get("department", "")),
            "filename": str(document.get("source_file", "")),
            "page": document.get("page_number"),
            "version": str(document.get("document_version", "legacy")),
            "content": str(document.get("content", "")),
        })
    return json.dumps(
        {"retrieved_evidence": evidence, "user_query": query},
        ensure_ascii=False,
    )


def validate_citations(answer: str, retrieved_docs: list[dict]) -> str:
    """Reject missing, malformed, fabricated, or metadata-mismatched citations."""
    if not answer or answer.strip() == NO_ANSWER:
        return NO_ANSWER

    registry = {
        str(document.get("id", "")): (
            str(document.get("source_file", "")),
            str(document.get("page_number", "")),
        )
        for document in retrieved_docs
    }
    citations = list(_CITATION_PATTERN.finditer(answer))
    citation_markers = answer.count("[Source:")
    if not citations or len(citations) != citation_markers:
        return NO_ANSWER

    for citation in citations:
        filename, page, chunk_id = citation.groups()
        expected = registry.get(chunk_id)
        if expected is None or expected != (filename.strip(), page):
            return NO_ANSWER
    for line in answer.splitlines():
        if _needs_citation(line) and not _CITATION_PATTERN.search(line):
            return NO_ANSWER
    return answer.strip()


def _needs_citation(line: str) -> bool:
    """Headings, table rules and short lead-ins ending in ':' carry no claim of their own."""
    text = line.strip()
    if not text or text.startswith("#") or text.endswith(":") or text.endswith(":**"):
        return False
    if re.fullmatch(r"\*\*[^*]+\*\*", text) or re.fullmatch(r"[|\-\s:]+", text):
        return False
    return bool(re.search(r"[A-Za-z]", text))
