"""Cross-process sliding-window limiter backed by Blob ETag compare-and-swap."""
import json
import time

from azure.core import MatchConditions
from azure.core.exceptions import ResourceExistsError, ResourceModifiedError, ResourceNotFoundError


class BlobRateLimiter:
    """Shared limiter for API replicas using one atomic Blob update per request."""

    def __init__(self, blob_service, container: str, prefix: str, max_requests: int,
                 window_seconds: int, retries: int = 8):
        if min(max_requests, window_seconds, retries) < 1:
            raise ValueError("Rate-limit values must be positive.")
        self.blob_service = blob_service
        self.container = container
        self.prefix = prefix.strip("/")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.retries = retries

    def _blob(self, key: str):
        import hashlib
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self.blob_service.get_blob_client(
            container=self.container, blob=f"{self.prefix}/{digest}.json"
        )

    def allow(self, key: str, now: float | None = None) -> tuple[bool, float]:
        current = time.time() if now is None else now
        cutoff = current - self.window_seconds
        blob = self._blob(key)
        for _ in range(self.retries):
            try:
                properties = blob.get_blob_properties()
                etag = properties.etag
                events = json.loads(blob.download_blob().readall())
                if not isinstance(events, list):
                    events = []
                events = [float(value) for value in events if float(value) > cutoff]
                if len(events) >= self.max_requests:
                    return False, max(0.0, self.window_seconds - (current - events[0]))
                events.append(current)
                try:
                    blob.upload_blob(
                        json.dumps(events), overwrite=True, etag=etag,
                        match_condition=MatchConditions.IfNotModified,
                    )
                    return True, 0.0
                except ResourceModifiedError:
                    continue
            except ResourceNotFoundError:
                try:
                    blob.upload_blob(json.dumps([current]), overwrite=False)
                    return True, 0.0
                except ResourceExistsError:
                    continue
        # Fail closed under contention or storage errors: abuse protection must not silently disappear.
        return False, float(self.window_seconds)
