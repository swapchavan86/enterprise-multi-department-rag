"""HTTP middleware and exception handling for the FastAPI application."""

import hashlib
import logging
import time

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request

from backend.notifications import notify_api_error
from backend.observability import normalize_request_id


def register_middleware(app: FastAPI) -> None:
    logger = logging.getLogger("api.ingestion")

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        request_id = getattr(request.state, "request_id", "unknown")
        logger.exception(
            "unhandled_api_exception",
            extra={"request_id": request_id, "path": request.url.path},
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "request_id": request_id},
            headers={"X-Request-ID": request_id},
        )

    @app.middleware("http")
    async def api_security_middleware(request: Request, call_next):
        request_id = normalize_request_id(request.headers.get("X-Request-ID"))
        request.state.request_id = request_id
        started = time.perf_counter()
        if request.url.path.startswith("/api/"):
            client_ip = request.client.host if request.client else "unknown"
            allowed, retry_after = await run_in_threadpool(
                request.app.state.rate_limiters["ip"].allow,
                client_ip,
            )
            if not allowed:
                response = JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Rate limit exceeded. Retry later.",
                        "request_id": request_id,
                    },
                    headers={
                        "Retry-After": str(max(1, int(retry_after + 0.999))),
                    },
                )
            else:
                response = await call_next(request)
        else:
            response = await call_next(request)

        if response.status_code in {429, 500}:
            await run_in_threadpool(
                notify_api_error,
                request.app.state.settings,
                status_code=response.status_code,
                path=request.url.path,
                request_id=request_id,
                detail=(
                    "Rate limit exceeded"
                    if response.status_code == 429
                    else "Unhandled API server error"
                ),
            )
        response.headers["X-Request-ID"] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Cache-Control", "no-store")
        try:
            client_ip = request.client.host if request.client else "unknown"
            if request.url.path.startswith("/api/"):
                await run_in_threadpool(
                    request.app.state.audit_ledger.record,
                    {
                        "request_id": request_id,
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": response.status_code,
                        "duration_ms": round(
                            (time.perf_counter() - started) * 1000, 2
                        ),
                        "client_ip_hash": hashlib.sha256(
                            client_ip.encode()
                        ).hexdigest(),
                    },
                )
        except Exception:
            logger.exception(
                "audit_usage_ledger_write_failed",
                extra={"request_id": request_id},
            )
        logger.info(
            "http_request_completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        return response
