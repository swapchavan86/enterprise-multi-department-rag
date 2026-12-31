from backend.audit_ledger import BlobAuditLedger


class FakeAppendBlob:
    def __init__(self):
        self.lines = []

    def create_append_blob(self):
        return None

    def append_block(self, data):
        self.lines.append(data)


class FakeBlobService:
    def __init__(self):
        self.blobs = {}

    def get_blob_client(self, container, blob):
        return self.blobs.setdefault(blob, FakeAppendBlob())


def test_audit_ledger_appends_immutable_audit_and_usage_records():
    storage = FakeBlobService()
    ledger = BlobAuditLedger(storage, "documents")
    ledger.record({"request_id": "req-1", "status_code": 200, "path": "/api/chat"})

    assert len(storage.blobs) == 2
    for blob in storage.blobs.values():
        event = __import__("json").loads(blob.lines[0])
        assert event["request_id"] == "req-1"
        assert event["status_code"] == 200
        assert event["recorded_at"]
