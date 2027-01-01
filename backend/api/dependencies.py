"""Shared FastAPI dependencies and request-scoped authorization."""

from fastapi import Depends, HTTPException
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request

from backend.api.rate_limiters import limiter_for_path
from backend.identity import IdentityContext, get_identity


async def rate_limited_identity(
    request: Request,
    identity: IdentityContext = Depends(get_identity),
) -> IdentityContext:
    """Apply quotas per authenticated user, not per source IP."""
    limiter = limiter_for_path(request.app.state, request.url.path)
    allowed, retry_after = await run_in_threadpool(limiter.allow, identity.subject)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Retry later.",
            headers={"Retry-After": str(max(1, int(retry_after + 0.999)))},
        )
    return identity


def record_business_event(request: Request, event: dict) -> None:
    try:
        request.app.state.audit_ledger.record(event)
    except Exception:
        request.app.state.logger.exception(
            "business_audit_ledger_write_failed",
            extra={"event_type": event.get("event_type")},
        )
