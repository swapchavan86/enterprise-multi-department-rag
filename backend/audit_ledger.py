"""Append-only audit and coarse API usage ledger in Azure Blob Storage."""
import json
from datetime import datetime, timezone
from azure.core.exceptions import ResourceExistsError


class BlobAuditLedger:
    def __init__(self, blob_service, container: str):
        self.blob_service = blob_service
        self.container = container

    def record(self, event: dict) -> None:
        now = datetime.now(timezone.utc)
        day = now.strftime("%Y/%m/%d")
        timestamp = now.isoformat()
        safe_event = {**event, "recorded_at": timestamp}
        line = (json.dumps(safe_event, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        for kind in ("audit", "usage"):
            blob = self.blob_service.get_blob_client(
                container=self.container, blob=f"telemetry/{kind}/{day}.jsonl"
            )
            try:
                blob.create_append_blob()
            except ResourceExistsError:
                pass
            blob.append_block(line)
