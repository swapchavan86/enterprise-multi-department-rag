"""Failure-path and recovery coverage for the ingestion worker."""

import json
import uuid
from types import SimpleNamespace

import pytest

from backend.ingestion import worker
from backend.ingestion.document_lock import DocumentLockBusy
from backend.ingestion.preprocessing import DocumentValidationError
from backend.ingestion.queueing import IngestionQueue
from backend.ingestion.router import FallbackRouter
from backend.ingestion.service import DocumentIngestionService
from backend.ingestion.worker import process_message

V1 = b"Expense claims must be submitted within thirty days."


class FakeQueue:
    def __init__(self):
        self.messages = []
        self.deleted = []
        self.updated = []

    def send_message(self, content):
        self.messages.append(SimpleNamespace(
            id=str(len(self.messages)), pop_receipt="receipt", content=content, dequeue_count=1,
        ))

    def delete_message(self, message):
        self.deleted.append(message.id)

    def update_message(self, message_id, pop_receipt, visibility_timeout):
        self.updated.append((message_id, pop_receipt, visibility_timeout))
        return SimpleNamespace(id=message_id, pop_receipt="renewed", dequeue_count=1)


@pytest.fixture
def service(local_backends, blob_service):
    instance = DocumentIngestionService(local_backends, parser=FallbackRouter({}, local_backends))
    instance.blob_service = blob_service
    return instance


def _dispatcher(service):
    return IngestionQueue(service.settings, service.blob_service, FakeQueue(), FakeQueue())


def test_poison_message_is_dead_lettered_at_maximum_attempt(service):
    dispatcher = _dispatcher(service)
    message = SimpleNamespace(
        id="poison",
        pop_receipt="receipt",
        content="{bad",
        dequeue_count=service.settings.INGESTION_QUEUE_MAX_DEQUEUE_COUNT,
    )
    process_message(dispatcher, service, message)
    assert dispatcher.deadletter_queue.messages
    assert dispatcher.queue.deleted == ["poison"]


def test_poison_message_below_limit_is_left_for_retry(service):
    dispatcher = _dispatcher(service)
    message = SimpleNamespace(id="poison", pop_receipt="receipt", content="[]", dequeue_count=1)
    process_message(dispatcher, service, message)
    assert dispatcher.deadletter_queue.messages == []
    assert dispatcher.queue.deleted == []


def test_completed_job_is_not_processed_twice(service):
    dispatcher = _dispatcher(service)
    job = dispatcher.enqueue(V1, "expenses.txt", "Finance")
    dispatcher.update_status(job["job_id"], {"status": "completed"})
    process_message(dispatcher, service, dispatcher.queue.messages[0])
    assert dispatcher.queue.deleted == ["0"]
    assert not any(name.startswith("ingestion-pending/") for name in service.blob_service.store)


def test_lock_contention_defers_message(monkeypatch, service):
    dispatcher = _dispatcher(service)
    job = dispatcher.enqueue(V1, "expenses.txt", "Finance")

    class BusyLock:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            raise DocumentLockBusy("busy")

        def __exit__(self, *args):
            return False

    monkeypatch.setattr("backend.ingestion.worker.DocumentBlobLease", BusyLock)
    process_message(dispatcher, service, dispatcher.queue.messages[0])
    assert dispatcher.queue.updated[0][2] == service.settings.INGESTION_QUEUE_CONTENTION_VISIBILITY_SECONDS
    assert dispatcher.get_status(job["job_id"])["status"] == "queued"


def test_validation_failure_is_terminal_and_dead_lettered(monkeypatch, service):
    dispatcher = _dispatcher(service)
    job = dispatcher.enqueue(V1, "expenses.txt", "Finance")
    monkeypatch.setattr(
        service,
        "ingest",
        lambda *args: (_ for _ in ()).throw(DocumentValidationError("invalid document")),
    )
    process_message(dispatcher, service, dispatcher.queue.messages[0])
    assert dispatcher.get_status(job["job_id"])["status"] == "skipped"
    assert dispatcher.deadletter_queue.messages
    assert dispatcher.queue.deleted == ["0"]


def test_blob_download_failure_retries_then_fails(monkeypatch, service):
    dispatcher = _dispatcher(service)
    job = dispatcher.enqueue(V1, "expenses.txt", "Finance")
    original_get_blob_client = service.blob_service.get_blob_client
    pending_name = f"ingestion-pending/{job['job_id']}/expenses.txt"

    def failing_blob_client(container, blob):
        pending = original_get_blob_client(container, blob)
        if blob == pending_name:
            monkeypatch.setattr(
                pending,
                "download_blob",
                lambda: (_ for _ in ()).throw(RuntimeError("blob down")),
            )
        return pending

    monkeypatch.setattr(service.blob_service, "get_blob_client", failing_blob_client)
    message = dispatcher.queue.messages[0]
    process_message(dispatcher, service, message)
    assert dispatcher.get_status(job["job_id"])["status"] == "retrying"
    message.dequeue_count = service.settings.INGESTION_QUEUE_MAX_DEQUEUE_COUNT
    process_message(dispatcher, service, message)
    assert dispatcher.get_status(job["job_id"])["status"] == "failed"


def test_lease_loss_abandons_processing(monkeypatch, service):
    dispatcher = _dispatcher(service)
    job = dispatcher.enqueue(V1, "expenses.txt", "Finance")

    class LostLease:
        lease_lost = True

        def __init__(self, queue, message, **kwargs):
            self.message = message

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr("backend.ingestion.worker.QueueMessageLease", LostLease)
    process_message(dispatcher, service, dispatcher.queue.messages[0])
    assert dispatcher.get_status(job["job_id"])["status"] == "processing"
    assert dispatcher.queue.deleted == []


def test_dead_letter_failure_does_not_escape_worker(monkeypatch, service):
    dispatcher = _dispatcher(service)
    job = dispatcher.enqueue(V1, "expenses.txt", "Finance")
    monkeypatch.setattr(service, "ingest", lambda *args: (_ for _ in ()).throw(RuntimeError("provider down")))
    monkeypatch.setattr(dispatcher, "dead_letter", lambda *args: (_ for _ in ()).throw(RuntimeError("queue down")))
    message = dispatcher.queue.messages[0]
    message.dequeue_count = service.settings.INGESTION_QUEUE_MAX_DEQUEUE_COUNT
    process_message(dispatcher, service, message)
    assert dispatcher.get_status(job["job_id"])["status"] == "failed"


def test_valid_worker_payload_round_trips_with_uuid(service):
    job_id = str(uuid.uuid4())
    payload = {
        "job_id": job_id,
        "blob_name": f"ingestion-pending/{job_id}/policy.pdf",
        "filename": "policy.pdf",
        "department": "IT",
        "chunk_strategy": "heading",
    }
    message = SimpleNamespace(content=json.dumps(payload))
    from backend.ingestion.worker import parse_message_content

    parsed = parse_message_content(message.content)
    assert parsed == payload


def test_run_worker_initializes_and_waits_when_queue_is_empty(monkeypatch, service):
    class StopEvent:
        def __init__(self):
            self.stopped = False

        def is_set(self):
            return self.stopped

        def wait(self, interval):
            self.stopped = True

    class FakeService:
        def __init__(self, *args, **kwargs):
            self.blob_service = service.blob_service

        def ensure_container(self):
            return None

    class FakeQueue:
        def __init__(self, *args, **kwargs):
            self.queue = self

        def ensure_queue(self):
            return None

        def cleanup_expired_status(self, retention_days):
            return 0

        def recover_pending_dispatches(self, max_items):
            return 0

        def receive_messages(self, **kwargs):
            return []

    stop_event = StopEvent()
    monkeypatch.setattr(worker, "DocumentIngestionService", FakeService)
    monkeypatch.setattr(worker, "IngestionQueue", FakeQueue)
    monkeypatch.setattr(worker, "FallbackRouter", lambda *args: object())
    worker.run_worker(stop_event=stop_event, poll_interval=0.01)
    assert stop_event.stopped
