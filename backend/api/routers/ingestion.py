"""Document ingestion and job status routes."""

import os

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request

from backend.api.dependencies import rate_limited_identity, record_business_event
from backend.departments import normalize_department
from backend.identity import IdentityContext, authorize_department_read, authorize_ingestion
from backend.ingestion.malware import MalwareDetected, MalwareScanUnavailable, scan_content
from backend.ingestion.preprocessing import (
    MAX_FILE_BYTES,
    DocumentValidationError,
    validate_upload,
)
from backend.notifications import notify_ingestion

router = APIRouter()
_ALLOWED_CHUNK_STRATEGIES = {"recursive", "fixed", "heading"}


@router.post("/api/ingest")
async def ingest_document(
    request: Request,
    file: UploadFile = File(...),
    department: str = Form(...),
    chunk_strategy: str = Form("recursive"),
    identity: IdentityContext = Depends(rate_limited_identity),
):
    state = request.app.state
    filename = os.path.basename(file.filename or "upload")
    notification_department = department or "unknown"
    try:
        content = await file.read(MAX_FILE_BYTES + 1)
        if len(content) > MAX_FILE_BYTES:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"File exceeds the {MAX_FILE_BYTES // (1024 * 1024)} MB "
                    "ingestion limit."
                ),
            )
        validate_upload(content, filename)
        if state.queue_service:
            scan_content(
                content,
                enabled=state.settings.MALWARE_SCAN_ENABLED,
                host=state.settings.MALWARE_SCAN_HOST,
                port=state.settings.MALWARE_SCAN_PORT,
                timeout=state.settings.MALWARE_SCAN_TIMEOUT_SECONDS,
            )
        if chunk_strategy not in _ALLOWED_CHUNK_STRATEGIES:
            raise HTTPException(status_code=400, detail="Unsupported chunk strategy.")
        department = normalize_department(department)
        notification_department = department
        try:
            authorize_ingestion(identity, department)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if state.queue_service:
            if not department.strip():
                raise HTTPException(status_code=400, detail="Department is required.")
            queued = await run_in_threadpool(
                state.queue_service.enqueue, content, filename, department, chunk_strategy
            )
            record_business_event(
                request,
                {
                    "event_type": "document.ingestion.queued",
                    "actor_subject": identity.subject,
                    "department": department,
                    "filename": filename,
                    "job_id": queued.get("job_id"),
                    "status": queued.get("status"),
                },
            )
            return JSONResponse(status_code=202, content=queued)

        result = await run_in_threadpool(
            state.ingestion_service.ingest, content, filename, department, chunk_strategy
        )
        notify_ingestion(
            state.settings,
            filename=filename,
            department=department,
            status="completed",
            detail=str(result),
        )
        record_business_event(
            request,
            {
                "event_type": "document.ingestion.completed",
                "actor_subject": identity.subject,
                "department": department,
                "filename": filename,
                "content_hash": result.get("content_hash"),
                "chunks_indexed": result.get("chunks_indexed"),
            },
        )
        return result
    except HTTPException:
        raise
    except MalwareDetected as exc:
        notify_ingestion(
            state.settings,
            filename=filename,
            department=notification_department,
            status="rejected",
            detail=str(exc),
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except MalwareScanUnavailable as exc:
        notify_ingestion(
            state.settings,
            filename=filename,
            department=notification_department,
            status="failed",
            detail=f"Malware scanner unavailable: {exc}",
        )
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except DocumentValidationError as exc:
        notify_ingestion(
            state.settings,
            filename=filename,
            department=notification_department,
            status="skipped",
            detail=str(exc),
        )
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        notify_ingestion(
            state.settings,
            filename=filename,
            department=notification_department,
            status="skipped",
            detail=str(exc),
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        state.logger.exception("Document ingestion failed")
        raise HTTPException(
            status_code=500,
            detail="Document ingestion failed. Check backend logs for the trace.",
        ) from exc


@router.post("/api/ingest/bulk")
async def ingest_bulk_documents(
    request: Request,
    files: list[UploadFile] = File(...),
    department: str = Form(...),
    chunk_strategy: str = Form("recursive"),
    identity: IdentityContext = Depends(rate_limited_identity),
):
    state = request.app.state
    if not files:
        raise HTTPException(status_code=400, detail="Select at least one document.")
    if len(files) > state.settings.MAX_BULK_FILES:
        raise HTTPException(
            status_code=413,
            detail=f"Bulk upload is limited to {state.settings.MAX_BULK_FILES} files.",
        )
    if chunk_strategy not in _ALLOWED_CHUNK_STRATEGIES:
        raise HTTPException(status_code=400, detail="Unsupported chunk strategy.")
    department = normalize_department(department)
    try:
        authorize_ingestion(identity, department)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    total_bytes = 0
    seen_names = set()
    results = []
    for upload in files:
        filename = (upload.filename or "upload").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        if filename.casefold() in seen_names:
            results.append(
                {
                    "filename": filename,
                    "status": "skipped",
                    "message": "Duplicate filename in this bulk request.",
                }
            )
            continue
        seen_names.add(filename.casefold())
        try:
            content = await upload.read(MAX_FILE_BYTES + 1)
            if len(content) > MAX_FILE_BYTES:
                raise DocumentValidationError(
                    f"File exceeds the {MAX_FILE_BYTES // (1024 * 1024)} MB per-file limit."
                )
            total_bytes += len(content)
            if total_bytes > state.settings.MAX_BULK_UPLOAD_BYTES:
                raise DocumentValidationError(
                    f"Bulk request exceeds the {state.settings.MAX_BULK_UPLOAD_BYTES // (1024 * 1024)} MB total limit."
                )
            validate_upload(content, filename)
            if state.queue_service:
                scan_content(
                    content,
                    enabled=state.settings.MALWARE_SCAN_ENABLED,
                    host=state.settings.MALWARE_SCAN_HOST,
                    port=state.settings.MALWARE_SCAN_PORT,
                    timeout=state.settings.MALWARE_SCAN_TIMEOUT_SECONDS,
                )
                queued = await run_in_threadpool(
                    state.queue_service.enqueue,
                    content,
                    filename,
                    department,
                    chunk_strategy,
                )
                results.append({**queued, "filename": filename})
                notify_ingestion(
                    state.settings,
                    filename=filename,
                    department=department,
                    status="queued",
                    job_id=queued.get("job_id", ""),
                )
            else:
                result = await run_in_threadpool(
                    state.ingestion_service.ingest,
                    content,
                    filename,
                    department,
                    chunk_strategy,
                )
                results.append(
                    {"filename": filename, "status": "completed", "result": result}
                )
                notify_ingestion(
                    state.settings,
                    filename=filename,
                    department=department,
                    status="completed",
                    detail=str(result),
                )
        except MalwareDetected as exc:
            results.append({"filename": filename, "status": "rejected", "message": str(exc)})
            notify_ingestion(
                state.settings,
                filename=filename,
                department=department,
                status="rejected",
                detail=str(exc),
            )
        except MalwareScanUnavailable as exc:
            results.append({"filename": filename, "status": "failed", "message": str(exc)})
            notify_ingestion(
                state.settings,
                filename=filename,
                department=department,
                status="failed",
                detail=f"Malware scanner unavailable: {exc}",
            )
        except DocumentValidationError as exc:
            results.append({"filename": filename, "status": "skipped", "message": str(exc)})
            notify_ingestion(
                state.settings,
                filename=filename,
                department=department,
                status="skipped",
                detail=str(exc),
            )
        except ValueError as exc:
            results.append({"filename": filename, "status": "skipped", "message": str(exc)})
        except Exception as exc:
            state.logger.exception("Bulk ingestion failed for %s", filename)
            results.append(
                {
                    "filename": filename,
                    "status": "failed",
                    "message": "Ingestion failed; inspect backend logs.",
                }
            )
            notify_ingestion(
                state.settings,
                filename=filename,
                department=department,
                status="failed",
                detail=f"{type(exc).__name__}: {exc}",
            )
    for item in results:
        record_business_event(
            request,
            {
                "event_type": "document.ingestion.bulk_item",
                "actor_subject": identity.subject,
                "department": department,
                "filename": item.get("filename"),
                "job_id": item.get("job_id"),
                "status": item.get("status"),
            },
        )
    return JSONResponse(
        status_code=202 if state.queue_service else 200,
        content={
            "status": "accepted" if state.queue_service else "completed",
            "jobs": results,
        },
    )


@router.get("/api/ingest/status/bulk")
async def get_bulk_ingestion_status(
    request: Request,
    job_ids: str,
    identity: IdentityContext = Depends(rate_limited_identity),
):
    state = request.app.state
    if not state.queue_service:
        raise HTTPException(status_code=404, detail="Queue-based ingestion is disabled.")
    ids = [value.strip() for value in job_ids.split(",") if value.strip()]
    if not ids or len(ids) > state.settings.MAX_BULK_FILES:
        raise HTTPException(status_code=400, detail="Provide a valid set of bulk job IDs.")
    results = []
    for job_id in ids:
        status = await run_in_threadpool(state.queue_service.get_status, job_id)
        if status is None:
            results.append({"job_id": job_id, "status": "not_found"})
            continue
        try:
            authorize_department_read(identity, status.get("department", ""))
        except (PermissionError, ValueError):
            results.append({"job_id": job_id, "status": "forbidden"})
            continue
        results.append(status)
    return {"jobs": results}


@router.get("/api/ingest/status/{job_id}")
async def get_ingestion_status(
    request: Request,
    job_id: str,
    identity: IdentityContext = Depends(rate_limited_identity),
):
    state = request.app.state
    if not state.queue_service:
        raise HTTPException(status_code=404, detail="Queue-based ingestion is disabled.")
    status = await run_in_threadpool(state.queue_service.get_status, job_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Ingestion job was not found.")
    try:
        authorize_department_read(identity, status.get("department", ""))
    except (PermissionError, ValueError) as exc:
        raise HTTPException(
            status_code=403,
            detail="Not authorized to view this ingestion job.",
        ) from exc
    return status
