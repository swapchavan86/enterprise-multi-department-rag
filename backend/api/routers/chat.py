"""Department-scoped RAG chat route."""

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request

from backend.api.dependencies import rate_limited_identity, record_business_event
from backend.departments import normalize_department
from backend.identity import IdentityContext, authorize_chat_scope
from backend.rag_engine import (
    ClassificationError,
    classify_query_intent,
    execute_hybrid_search,
    generate_grounded_response,
)
from backend.telemetry import summarize, track_usage

router = APIRouter()
logger = logging.getLogger("api.ingestion")


class ChatRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    department: str = "All"

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Query cannot be empty or whitespace.")
        return normalized

    @field_validator("department")
    @classmethod
    def validate_department(cls, value: str) -> str:
        return normalize_department(value, allow_all=True)


@router.post("/api/chat")
async def chat_endpoint(
    request: Request,
    req: ChatRequest,
    identity: IdentityContext = Depends(rate_limited_identity),
):
    with track_usage() as model_calls:
        try:
            classification = await run_in_threadpool(
                classify_query_intent,
                req.query,
                req.department,
            )
        except ClassificationError as exc:
            logger.warning(
                "query_classification_failed",
                extra={"error_type": type(exc).__name__},
            )
            raise HTTPException(
                status_code=502,
                detail="Could not route the question. Retry or select a department.",
            ) from exc
        try:
            classification["target_departments"] = authorize_chat_scope(
                identity,
                req.department,
                classification.get("target_departments", []),
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        retrieved_docs = await run_in_threadpool(
            execute_hybrid_search,
            req.query,
            classification["target_departments"],
        )
        answer = await run_in_threadpool(
            generate_grounded_response,
            req.query,
            retrieved_docs,
            classification,
        )
    usage = summarize(model_calls)
    await run_in_threadpool(
        record_business_event,
        request,
        {
            "event_type": "rag.chat.completed",
            "actor_subject": identity.subject,
            "requested_department": req.department,
            "resolved_departments": classification["target_departments"],
            "retrieved_document_count": len(retrieved_docs),
            "answer_characters": len(answer),
            "usage_requests": 1,
            **usage,
        },
    )
    return {
        "answer": answer,
        "classification": classification,
        "sources": retrieved_docs,
        "usage": usage,
    }
