"""Ingestion service, worker and HTTP API exercised together against local stand-ins."""
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.ingestion.queueing import IngestionQueue
from backend.ingestion.router import FallbackRouter
from backend.ingestion.service import DocumentIngestionService
from backend.ingestion.worker import process_message
from backend.search_client import get_search_client

V1 = b"Expense claims must be submitted within thirty days. Receipts are required for every claim."
V2 = b"Expense claims must be submitted within sixty days. Receipts are required for every claim."


@pytest.fixture
def service(local_backends, blob_service):
    instance = DocumentIngestionService(local_backends, parser=FallbackRouter({}, local_backends))
    instance.blob_service = blob_service
    return instance


def _active(settings):
    return list(get_search_client(settings).search(filter="is_active eq true"))


def test_new_version_replaces_old_and_archives_it(service, blob_service):
    first = service.ingest(V1, "expenses.txt", "Finance")
    assert first["status"] == "success"
    assert service.ingest(V1, "expenses.txt", "Finance")["status"] == "unchanged"
    second = service.ingest(V2, "expenses.txt", "Finance")
    assert second["previous_version_archived"] is True
    assert blob_service.store[second["archive_blob"]]["data"] == V1
    contents = " ".join(doc["content"] for doc in _active(service.settings))
    assert "sixty days" in contents and "thirty days" not in contents
    assert not [name for name in blob_service.store if name.startswith("ingestion-promotions/")]


def test_interrupted_promotion_is_replayed(service, blob_service, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("search unavailable")

    monkeypatch.setattr("backend.local_search.LocalSearchClient.merge_documents", fail)
    with pytest.raises(RuntimeError):
        service.ingest(V1, "expenses.txt", "Finance")
    assert _active(service.settings) == []
    monkeypatch.setattr("backend.local_search.LocalSearchClient.merge_documents",
                        lambda self, documents: self._write(documents, merge=True))
    assert service.reconcile_pending_promotions() == 1
    assert _active(service.settings)


class FakeQueue:
    def __init__(self):
        self.messages, self.deleted = [], []

    def send_message(self, content):
        self.messages.append(SimpleNamespace(
            id=str(len(self.messages)), pop_receipt="r", content=content, dequeue_count=1))

    def delete_message(self, message):
        self.deleted.append(message.id)

    def update_message(self, *args, **kwargs):
        return self.messages[0]


def _dispatcher(service):
    return IngestionQueue(service.settings, service.blob_service, FakeQueue(), FakeQueue())


def test_worker_completes_a_queued_job(service):
    dispatcher = _dispatcher(service)
    job = dispatcher.enqueue(V1, "expenses.txt", "Finance")
    process_message(dispatcher, service, dispatcher.queue.messages[0])
    assert dispatcher.get_status(job["job_id"])["status"] == "completed"
    assert dispatcher.queue.deleted == ["0"]


def test_worker_dead_letters_after_final_attempt(service, monkeypatch):
    dispatcher = _dispatcher(service)
    job = dispatcher.enqueue(V1, "expenses.txt", "Finance")

    def boom(*args, **kwargs):
        raise RuntimeError("provider down")

    monkeypatch.setattr(service, "ingest", boom)
    message = dispatcher.queue.messages[0]
    process_message(dispatcher, service, message)
    assert dispatcher.get_status(job["job_id"])["status"] == "retrying"
    message.dequeue_count = service.settings.INGESTION_QUEUE_MAX_DEQUEUE_COUNT
    process_message(dispatcher, service, message)
    assert dispatcher.get_status(job["job_id"])["status"] == "failed"
    assert dispatcher.deadletter_queue.messages


@pytest.fixture
def api(service, blob_service, monkeypatch):
    original_ingestion_service = main.app.state._state.get("ingestion_service")
    original_queue_service = main.app.state._state.get("queue_service")
    main.app.state.ingestion_service = service
    main.app.state.queue_service = None
    for name in ("_ip_rate_limiter", "_rate_limiter", "_chat_rate_limiter", "_ingest_rate_limiter"):
        monkeypatch.setattr(getattr(main, name), "blob_service", blob_service)
    monkeypatch.setattr(main._audit_ledger, "blob_service", blob_service)
    token = service.settings.LOCAL_DEMO_TOKEN
    client = TestClient(main.app)
    client.headers["Authorization"] = f"Bearer {token}"
    try:
        yield client
    finally:
        main.app.state.ingestion_service = original_ingestion_service
        main.app.state.queue_service = original_queue_service


def _upload(api, content=V1, department="Finance"):
    return api.post("/api/ingest", files={"file": ("expenses.txt", content, "text/plain")},
                    data={"department": department})


def test_api_ingest_then_chat_returns_cited_answer(api, blob_service):
    assert _upload(api).status_code == 200
    response = api.post("/api/chat", json={"query": "When must expense claims be submitted?"})
    assert response.status_code == 200
    body = response.json()
    assert "thirty days" in body["answer"] and "[Source: expenses.txt" in body["answer"]
    assert body["usage"]["model_calls"] == 0
    ledger = b"".join(v["data"] for k, v in blob_service.store.items() if k.startswith("telemetry/audit/"))
    events = [json.loads(line) for line in ledger.splitlines()]
    assert any(event.get("event_type") == "rag.chat.completed" for event in events)


def test_api_rejects_bad_token_and_unknown_department(api):
    assert api.get("/api/me", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert api.get("/api/me").json()["departments"] == ["Finance", "HR", "Health", "IT"]
    assert _upload(api, department="Sales").status_code == 400


def test_api_quota_is_per_user(api, monkeypatch):
    monkeypatch.setattr(main._rate_limiter, "max_requests", 1)
    assert api.get("/api/me").status_code == 200
    limited = api.get("/api/me")
    assert limited.status_code == 429 and "Retry-After" in limited.headers


def test_api_employee_cannot_read_ingestion_jobs(api, service, monkeypatch):
    dispatcher = _dispatcher(service)
    job = dispatcher.enqueue(V1, "expenses.txt", "Finance")
    monkeypatch.setattr(main.app.state, "queue_service", dispatcher)
    assert api.get(f"/api/ingest/status/{job['job_id']}").status_code == 200
    monkeypatch.setattr(service.settings, "LOCAL_DEMO_ROLES", "rag.employee")
    monkeypatch.setattr(service.settings, "LOCAL_DEMO_DEPARTMENTS", "HR")
    assert api.get(f"/api/ingest/status/{job['job_id']}").status_code == 403
    assert api.get("/api/documents").status_code == 403


def test_api_classifier_failure_is_a_controlled_error(api, monkeypatch):
    monkeypatch.setattr(main.settings, "AI_PROVIDER", "cloud")
    monkeypatch.setattr("backend.rag_engine.generate_text", lambda **kwargs: "```json {}```")
    assert api.post("/api/chat", json={"query": "anything"}).status_code == 502
