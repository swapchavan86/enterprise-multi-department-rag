"""HTTP behavior coverage for the pre-refactor FastAPI application."""

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend import main
from backend.api.routers import chat as chat_router
from backend.api.routers import documents as documents_router
from backend.api.routers import ingestion as ingestion_router
from backend.ingestion.queueing import IngestionQueue
from backend.ingestion.router import FallbackRouter
from backend.ingestion.service import DocumentIngestionService

V1 = b"Expense claims must be submitted within thirty days. Receipts are required."


@pytest.fixture
def service(local_backends, blob_service):
    instance = DocumentIngestionService(local_backends, parser=FallbackRouter({}, local_backends))
    instance.blob_service = blob_service
    return instance


@pytest.fixture
def api(service, blob_service, monkeypatch):
    original_ingestion_service = main.app.state._state.get("ingestion_service")
    original_queue_service = main.app.state._state.get("queue_service")
    main.app.state.ingestion_service = service
    main.app.state.queue_service = None
    for name in ("_ip_rate_limiter", "_rate_limiter", "_chat_rate_limiter", "_ingest_rate_limiter"):
        monkeypatch.setattr(getattr(main, name), "blob_service", blob_service)
    monkeypatch.setattr(main._audit_ledger, "blob_service", blob_service)
    client = TestClient(main.app, raise_server_exceptions=False)
    client.headers["Authorization"] = f"Bearer {service.settings.LOCAL_DEMO_TOKEN}"
    try:
        yield client
    finally:
        main.app.state.ingestion_service = original_ingestion_service
        main.app.state.queue_service = original_queue_service


def _upload(client, content=V1, department="Finance", filename="expenses.txt"):
    return client.post(
        "/api/ingest",
        files={"file": (filename, content, "text/plain")},
        data={"department": department},
    )


class FakeQueue:
    def __init__(self):
        self.messages = []
        self.deleted = []

    def send_message(self, content):
        self.messages.append(SimpleNamespace(
            id=str(len(self.messages)), pop_receipt="receipt", content=content, dequeue_count=1,
        ))

    def delete_message(self, message):
        self.deleted.append(message.id)


def _queue(service):
    return IngestionQueue(service.settings, service.blob_service, FakeQueue(), FakeQueue())


def test_health_endpoints_report_expected_states(api, monkeypatch):
    assert api.get("/health/live").json() == {"status": "alive"}
    original_ready = main.app.state.ready
    main.app.state.ready = False
    assert api.get("/health/ready").status_code == 503
    main.app.state.ready = True
    assert api.get("/health/ready").json() == {"status": "ready"}
    main.app.state.ready = original_ready


def test_identity_requires_bearer_authentication(api):
    assert api.get("/api/me", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert api.get("/api/me", headers={"Authorization": ""}).status_code == 401
    response = api.get("/api/me", headers={"Authorization": "Bearer " + api.headers["Authorization"].split()[-1]})
    assert response.status_code == 200
    assert response.json()["is_admin"] is True


def test_documents_catalogue_applies_department_scope(api, monkeypatch):
    monkeypatch.setattr(documents_router, "list_indexed_documents", lambda *args: [
        {"source_file": "it.txt", "department": "IT"},
        {"source_file": "hr.txt", "department": "HR"},
    ])
    assert api.get("/api/documents").json()["count"] == 2
    assert api.get("/api/documents", params={"department": "IT"}).json()["count"] == 2
    monkeypatch.setattr(main.settings, "LOCAL_DEMO_ROLES", "rag.department.it")
    monkeypatch.setattr(main.settings, "LOCAL_DEMO_DEPARTMENTS", "IT")
    assert api.get("/api/documents").json()["count"] == 1
    assert api.get("/api/documents", params={"department": "HR"}).status_code == 403


def test_employee_cannot_access_document_catalogue(api, monkeypatch):
    monkeypatch.setattr(main.settings, "LOCAL_DEMO_ROLES", "rag.employee")
    monkeypatch.setattr(main.settings, "LOCAL_DEMO_DEPARTMENTS", "IT,HR")
    assert api.get("/api/documents").status_code == 403


@pytest.mark.parametrize("filename", ["policy.exe", "policy.html"])
def test_ingest_rejects_unsupported_file_types(api, filename):
    response = _upload(api, filename=filename)
    assert response.status_code == 422
    assert "unsupported" in response.json()["detail"].lower()


def test_ingest_missing_file_and_unauthorized_department(api, monkeypatch):
    assert api.post("/api/ingest", data={"department": "Finance"}).status_code == 422
    monkeypatch.setattr(main.settings, "LOCAL_DEMO_ROLES", "rag.department.it")
    monkeypatch.setattr(main.settings, "LOCAL_DEMO_DEPARTMENTS", "IT")
    assert _upload(api, department="Finance").status_code == 403


def test_ingest_enforces_size_and_chunk_strategy_limits(api, monkeypatch):
    monkeypatch.setattr(ingestion_router, "MAX_FILE_BYTES", 1)
    assert _upload(api).status_code == 413
    monkeypatch.setattr(ingestion_router, "MAX_FILE_BYTES", 10 * 1024 * 1024)
    response = api.post(
        "/api/ingest",
        files={"file": ("expenses.txt", V1, "text/plain")},
        data={"department": "Finance", "chunk_strategy": "unknown"},
    )
    assert response.status_code == 400


def test_ingest_duplicate_upload_is_idempotent(api):
    assert _upload(api).status_code == 200
    duplicate = _upload(api)
    assert duplicate.status_code == 200
    assert duplicate.json()["status"] == "unchanged"


def test_ingest_failure_returns_generic_error(api, monkeypatch):
    def fail(*args):
        raise RuntimeError("boom")

    monkeypatch.setattr(main.app.state.ingestion_service, "ingest", fail)
    response = _upload(api)
    assert response.status_code == 500
    assert response.json()["detail"] == "Document ingestion failed. Check backend logs for the trace."


def test_bulk_upload_reports_partial_validation_results(api):
    response = api.post(
        "/api/ingest/bulk",
        files=[
            ("files", ("good.txt", V1, "text/plain")),
            ("files", ("bad.exe", b"bad", "application/octet-stream")),
        ],
        data={"department": "Finance"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert [item["status"] for item in response.json()["jobs"]] == ["completed", "skipped"]


def test_bulk_upload_rejects_too_many_files(api, monkeypatch):
    monkeypatch.setattr(main.settings, "MAX_BULK_FILES", 1)
    response = api.post(
        "/api/ingest/bulk",
        files=[("files", ("one.txt", V1, "text/plain")), ("files", ("two.txt", V1, "text/plain"))],
        data={"department": "Finance"},
    )
    assert response.status_code == 413


def test_single_ingest_queues_job_when_queue_mode_is_enabled(api, service, monkeypatch):
    queue = _queue(service)
    monkeypatch.setattr(main.app.state, "queue_service", queue)
    response = _upload(api)
    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert response.json()["job_id"]


def test_bulk_ingest_queues_valid_files_when_queue_mode_is_enabled(api, service, monkeypatch):
    monkeypatch.setattr(main.app.state, "queue_service", _queue(service), raising=False)
    response = api.post(
        "/api/ingest/bulk",
        files=[("files", ("one.txt", V1, "text/plain"))],
        data={"department": "Finance"},
    )
    assert response.status_code == 202
    assert response.json()["status"] == "accepted"
    assert response.json()["jobs"][0]["status"] == "queued"


def test_bulk_ingest_skips_duplicate_filenames(api):
    response = api.post(
        "/api/ingest/bulk",
        files=[
            ("files", ("same.txt", V1, "text/plain")),
            ("files", ("same.txt", V1, "text/plain")),
        ],
        data={"department": "Finance"},
    )
    assert response.status_code == 200
    assert response.json()["jobs"][1]["status"] == "skipped"


def test_ingestion_status_routes_return_expected_results(api, service, monkeypatch):
    queue = _queue(service)
    job = queue.enqueue(V1, "expenses.txt", "Finance")
    import json as _json

    assert api.get(f"/api/ingest/status/{job['job_id']}").status_code == 404
    monkeypatch.setattr(main.app.state, "queue_service", queue, raising=False)
    assert api.get(f"/api/ingest/status/{job['job_id']}").status_code == 200
    bulk = api.get("/api/ingest/status/bulk", params={"job_ids": job["job_id"]})
    assert bulk.status_code == 200
    assert bulk.json()["jobs"][0]["job_id"] == job["job_id"]
    assert api.get("/api/ingest/status/not-a-uuid").status_code == 404
    assert _json.loads(queue.queue.messages[0].content)["job_id"] == job["job_id"]


def test_ingestion_status_forbidden_for_other_department(api, service, monkeypatch):
    queue = _queue(service)
    job = queue.enqueue(V1, "expenses.txt", "Finance")
    monkeypatch.setattr(main.settings, "LOCAL_DEMO_ROLES", "rag.department.it")
    monkeypatch.setattr(main.settings, "LOCAL_DEMO_DEPARTMENTS", "IT")
    monkeypatch.setattr(main.app.state, "queue_service", queue, raising=False)
    assert api.get(f"/api/ingest/status/{job['job_id']}").status_code == 403


def test_bulk_status_rejects_empty_job_ids(api, service, monkeypatch):
    monkeypatch.setattr(main.app.state, "queue_service", _queue(service), raising=False)
    assert api.get("/api/ingest/status/bulk", params={"job_ids": " , "}).status_code == 400


def test_chat_validates_input_and_handles_empty_search(api):
    assert api.post("/api/chat", json={"query": "   "}).status_code == 422
    response = api.post("/api/chat", json={"query": "anything"})
    assert response.status_code == 200
    assert "answer" in response.json()
    assert response.json()["sources"] == []


def test_chat_provider_failure_is_translated_to_server_error(api, monkeypatch):
    monkeypatch.setattr(chat_router, "execute_hybrid_search", lambda *args: [])
    def fail(*args):
        raise RuntimeError("model down")

    monkeypatch.setattr(chat_router, "generate_grounded_response", fail)
    assert api.post("/api/chat", json={"query": "anything"}).status_code == 500


def test_business_audit_events_are_recorded(api, blob_service):
    assert _upload(api).status_code == 200
    entries = b"".join(
        value["data"] for key, value in blob_service.store.items() if key.startswith("telemetry/audit/")
    )
    events = [json.loads(line) for line in entries.splitlines()]
    assert any(event["event_type"] == "document.ingestion.completed" for event in events)
