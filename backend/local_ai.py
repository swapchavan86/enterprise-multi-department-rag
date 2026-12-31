"""Deterministic stand-ins for the hosted models, used only when AI_PROVIDER=local.

They let the application run without API keys. They are not language models and
say nothing about answer quality.
"""
import hashlib
import json
import math
import re

from backend.departments import DEPARTMENTS
from backend.rag_safety import NO_ANSWER

_STOPWORDS = frozenset(
    "a an and are as at be by can do does for from how i if in is it of on or our should "
    "the this to was what when where which who why with you your".split()
)
_DEPARTMENT_TERMS = {
    "IT": {"password", "virus", "security", "software", "laptop", "network", "incident", "access", "data"},
    "Health": {"health", "outbreak", "medical", "viral", "illness", "occupational", "isolation", "patient"},
    "HR": {"leave", "employee", "remote", "conduct", "hiring", "onboarding", "attendance", "workplace"},
    "Finance": {"expense", "procurement", "payment", "invoice", "budget", "purchase", "financial", "vendor"},
}


def tokenize(text: str) -> list[str]:
    return [word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in _STOPWORDS]


def embed(texts: list[str], dimensions: int) -> list[list[float]]:
    """Hashed bag-of-words vectors: lexical similarity only, stable across processes."""
    vectors = []
    for text in texts:
        vector = [0.0] * dimensions
        for token in tokenize(text):
            index = int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], "big") % dimensions
            vector[index] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        vectors.append([value / norm for value in vector])
    return vectors


def classify(query: str) -> dict:
    words = set(tokenize(query))
    matches = [name for name in DEPARTMENTS if words & _DEPARTMENT_TERMS[name]]
    return {
        "target_departments": matches or list(DEPARTMENTS),
        "is_ambiguous": len(matches) != 1,
        "reason": "Local keyword routing.",
    }


def answer(payload_json: str) -> str:
    """Quote the evidence sentence that shares the most words with the question."""
    payload = json.loads(payload_json)
    words = set(tokenize(payload["user_query"]))
    best = None
    for item in payload["retrieved_evidence"]:
        body = item["content"].split("\n", 1)[-1]
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", body):
            score = len(words & set(tokenize(sentence)))
            if score >= 2 and (best is None or score > best[0]):
                best = (score, sentence.strip(), item)
    if best is None:
        return NO_ANSWER
    _, sentence, item = best
    return (f"{sentence} [Source: {item['filename']} | Page: {item['page']} | "
            f"ChunkID: {item['chunk_id']}]")
