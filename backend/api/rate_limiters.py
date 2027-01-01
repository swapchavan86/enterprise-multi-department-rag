"""Construction and selection of application rate limiters."""

from backend.shared_rate_limit import BlobRateLimiter


def build_rate_limiters(service, settings):
    """Build the shared Blob-backed limiters used by the API."""
    return {
        "ip": BlobRateLimiter(
            service.blob_service,
            settings.AZURE_BLOB_CONTAINER_NAME,
            "rate-limits/ip",
            settings.RATE_LIMIT_IP_REQUESTS,
            settings.RATE_LIMIT_WINDOW_SECONDS,
        ),
        "general": BlobRateLimiter(
            service.blob_service,
            settings.AZURE_BLOB_CONTAINER_NAME,
            "rate-limits/general",
            settings.RATE_LIMIT_REQUESTS,
            settings.RATE_LIMIT_WINDOW_SECONDS,
        ),
        "ingest": BlobRateLimiter(
            service.blob_service,
            settings.AZURE_BLOB_CONTAINER_NAME,
            "rate-limits/ingest",
            settings.RATE_LIMIT_INGEST_REQUESTS,
            settings.RATE_LIMIT_WINDOW_SECONDS,
        ),
        "chat": BlobRateLimiter(
            service.blob_service,
            settings.AZURE_BLOB_CONTAINER_NAME,
            "rate-limits/chat",
            settings.RATE_LIMIT_CHAT_REQUESTS,
            settings.RATE_LIMIT_WINDOW_SECONDS,
        ),
    }


def limiter_for_path(state, path: str):
    if path in {"/api/ingest", "/api/ingest/bulk"}:
        return state.rate_limiters["ingest"]
    if path == "/api/chat":
        return state.rate_limiters["chat"]
    return state.rate_limiters["general"]
