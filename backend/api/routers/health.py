"""Health probe routes."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from starlette.requests import Request

router = APIRouter()


@router.get("/health/live")
async def liveness():
    return {"status": "alive"}


@router.get("/health/ready")
async def readiness(request: Request):
    if not request.app.state.ready:
        return JSONResponse(status_code=503, content={"status": "not_ready"})
    return {"status": "ready"}
