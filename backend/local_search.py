"""SQLite stand-in for the subset of Azure AI Search that this application uses.

Used only when SEARCH_BACKEND=local. Ranking is reciprocal rank fusion of word
overlap and cosine similarity; there is no BM25, HNSW or semantic reranker.
"""
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

from backend.local_ai import tokenize

_TOKEN = re.compile(r"\s*(\(|\)|'(?:[^']|'')*'|[A-Za-z0-9_]+)")


def parse_filter(expression: str):
    """Compile `field eq value` terms joined by and/or/parentheses into a predicate."""
    tokens, position = [], 0
    while position < len(expression.rstrip()):
        match = _TOKEN.match(expression, position)
        if not match:
            raise ValueError(f"Unsupported filter: {expression}")
        tokens.append(match.group(1))
        position = match.end()

    def take(expected=None):
        if not tokens or (expected and tokens[0] != expected):
            raise ValueError(f"Unsupported filter: {expression}")
        return tokens.pop(0)

    def either():
        terms = [both()]
        while tokens[:1] == ["or"]:
            take()
            terms.append(both())
        return lambda doc: any(term(doc) for term in terms)

    def both():
        terms = [single()]
        while tokens[:1] == ["and"]:
            take()
            terms.append(single())
        return lambda doc: all(term(doc) for term in terms)

    def single():
        if tokens[:1] == ["("]:
            take()
            inner = either()
            take(")")
            return inner
        field = take()
        take("eq")
        raw = take()
        if raw.startswith("'"):
            value = raw[1:-1].replace("''", "'")
        else:
            value = {"true": True, "false": False, "null": None}[raw]
        return lambda doc: doc.get(field) == value

    predicate = either()
    if tokens:
        raise ValueError(f"Unsupported filter: {expression}")
    return predicate


class LocalSearchClient:
    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS docs (id TEXT PRIMARY KEY, body TEXT NOT NULL)")

    def _connect(self):
        return closing(sqlite3.connect(self.path, timeout=30))

    def _all(self) -> list[dict]:
        with self._connect() as db:
            return [json.loads(row[0]) for row in db.execute("SELECT body FROM docs ORDER BY id")]

    def _write(self, documents: list[dict], merge: bool):
        results = []
        with self._connect() as db, db:
            for document in documents:
                row = db.execute("SELECT body FROM docs WHERE id=?", (document["id"],)).fetchone()
                if merge and row is None:
                    results.append(SimpleNamespace(key=document["id"], succeeded=False))
                    continue
                body = {**json.loads(row[0]), **document} if merge else document
                db.execute("INSERT OR REPLACE INTO docs VALUES (?, ?)", (document["id"], json.dumps(body)))
                results.append(SimpleNamespace(key=document["id"], succeeded=True))
        return results

    def upload_documents(self, documents):
        return self._write(documents, merge=False)

    def merge_documents(self, documents):
        return self._write(documents, merge=True)

    def delete_documents(self, documents):
        with self._connect() as db, db:
            db.executemany("DELETE FROM docs WHERE id=?", [(item["id"],) for item in documents])
        return [SimpleNamespace(key=item["id"], succeeded=True) for item in documents]

    def search(self, search_text="*", filter=None, select=None, top=None,
               vector_queries=None, **_ignored):
        documents = self._all()
        if filter:
            matches = parse_filter(filter)
            documents = [doc for doc in documents if matches(doc)]
        if search_text != "*":
            words = set(tokenize(search_text))
            scores = {doc["id"]: 0.0 for doc in documents}
            overlap = {doc["id"]: len(words & set(tokenize(doc.get("content", "")))) for doc in documents}
            rankings = [overlap]
            if vector_queries:
                vector = vector_queries[0].vector
                rankings.append({doc["id"]: sum(a * b for a, b in zip(
                    vector, doc.get("content_vector") or [], strict=False
                ))
                                 for doc in documents})
            for ranking in rankings:
                ordered = sorted((key for key in ranking if ranking[key] > 0), key=lambda k: (-ranking[k], k))
                for rank, key in enumerate(ordered, start=1):
                    scores[key] += 1.0 / (60 + rank)
            documents = sorted((d for d in documents if scores[d["id"]] > 0),
                               key=lambda d: (-scores[d["id"]], d["id"]))
        if top:
            documents = documents[:top]
        if select:
            documents = [{field: doc.get(field) for field in select} for doc in documents]
        return iter(documents)
