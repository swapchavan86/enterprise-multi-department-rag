"""FastAPI application entry point."""

import logging
import os

import yaml
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.lifespan import lifespan
from backend.api.middleware import register_middleware
from backend.api.rate_limiters import build_rate_limiters
from backend.api.routers import chat, documents, health, identity, ingestion
from backend.audit_ledger import BlobAuditLedger
from backend.azure_search import create_or_update_index
from backend.config import settings
from backend.ingestion.logging_config import configure_ingestion_logging
from backend.ingestion.queueing import IngestionQueue
from backend.ingestion.router import FallbackRouter
from backend.ingestion.service import DocumentIngestionService
from backend.telemetry import configure_tracing

configure_ingestion_logging()
configure_tracing()
logger = logging.getLogger("api.ingestion")


def load_ingestion_config():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml")
    with open(path, encoding="utf-8") as config_file:
        return yaml.safe_load(config_file) or {}


app = FastAPI(
    title="Enterprise Multi-Department RAG Backend",
    lifespan=lifespan,
)
ingestion_router = FallbackRouter(load_ingestion_config(), settings)
ingestion_service = DocumentIngestionService(parser=ingestion_router)
rate_limiters = build_rate_limiters(ingestion_service, settings)
_audit_ledger = BlobAuditLedger(
    ingestion_service.blob_service,
    settings.AZURE_BLOB_CONTAINER_NAME,
)
queue_service = (
    IngestionQueue(settings, ingestion_service.blob_service)
    if settings.INGESTION_QUEUE_ENABLED
    else None
)

app.state.settings = settings
app.state.logger = logger
app.state.ingestion_service = ingestion_service
app.state.queue_service = queue_service
app.state.rate_limiters = rate_limiters
app.state.audit_ledger = _audit_ledger
app.state.create_or_update_index = create_or_update_index
app.state.ready = False

_ip_rate_limiter = rate_limiters["ip"]
_rate_limiter = rate_limiters["general"]
_ingest_rate_limiter = rate_limiters["ingest"]
_chat_rate_limiter = rate_limiters["chat"]

allowed_origins = [
    origin.strip()
    for origin in settings.CORS_ALLOWED_ORIGINS.split(",")
    if origin.strip()
]
if allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

register_middleware(app)
app.include_router(health.router)
app.include_router(identity.router)
app.include_router(documents.router)
app.include_router(ingestion.router)
app.include_router(chat.router)
