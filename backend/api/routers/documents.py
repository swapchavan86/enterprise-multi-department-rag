"""Document catalogue routes."""

from fastapi import APIRouter, Depends, HTTPException
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request

from backend.api.dependencies import rate_limited_identity
from backend.departments import normalize_department
from backend.documents import list_indexed_documents
from backend.identity import (
    IdentityContext,
    authorize_department_read,
)

router = APIRouter()


@router.get("/api/documents")
async def get_indexed_documents(
    request: Request,
    department: str = "All",
    identity: IdentityContext = Depends(rate_limited_identity),
):
    if identity.is_employee:
        raise HTTPException(
            status_code=403,
            detail="Document catalogue access is not available to general employees.",
        )
    try:
        requested_department = normalize_department(department, allow_all=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if requested_department != "All":
        try:
            authorize_department_read(identity, requested_department)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    state = request.app.state
    documents = await run_in_threadpool(
        list_indexed_documents,
        state.settings,
        state.ingestion_service.blob_service,
        requested_department,
    )
    if requested_department == "All" and not identity.is_admin:
        documents = [
            item for item in documents if item["department"] in identity.departments
        ]
    return {"count": len(documents), "documents": documents}
