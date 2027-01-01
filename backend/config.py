from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_MODE: Literal["local", "cloud"] = "cloud"
    AI_PROVIDER: Literal["cloud", "local"] = "cloud"
    SEARCH_BACKEND: Literal["azure", "local"] = "azure"
    LOCAL_SEARCH_PATH: str = ".local/search.sqlite3"
    AZURE_STORAGE_CONNECTION_STRING: str = ""
    AZURE_STORAGE_BLOB_ENDPOINT: str | None = None
    AZURE_STORAGE_QUEUE_ENDPOINT: str | None = None
    AZURE_CLIENT_ID: str | None = None
    AZURE_BLOB_CONTAINER_NAME: str = "documents"
    AZURE_SEARCH_ENDPOINT: str = ""
    AZURE_SEARCH_ADMIN_KEY: str = ""
    AZURE_SEARCH_QUERY_KEY: str | None = None
    AZURE_SEARCH_INDEX_NAME: str = "multidept-rag-index"
    GEMINI_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None
    LLM_MODEL: str = "claude-haiku-5-5"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    GEMINI_EMBEDDING_DIMENSIONS: int = Field(default=768, ge=1, le=3072)
    GEMINI_VISION_MODEL: str = "gemini-3.1-flash-lite"
    ANTHROPIC_VISION_MODEL: str = "claude-haiku-5-5"
    AZURE_DOCUMENT_INTELLIGENCE_MODEL: str = "prebuilt-layout"
    AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT: str | None = None
    AZURE_DOCUMENT_INTELLIGENCE_KEY: str | None = None
    AZURE_DOCUMENT_INTELLIGENCE_ENABLED: bool = False
    INGESTION_QUEUE_ENABLED: bool = False
    AZURE_INGESTION_QUEUE_NAME: str = "document-ingestion"
    INGESTION_QUEUE_MAX_DEQUEUE_COUNT: int = Field(default=3, ge=1, le=20)
    INGESTION_QUEUE_VISIBILITY_TIMEOUT_SECONDS: int = Field(default=900, ge=60, le=3600)
    INGESTION_QUEUE_LEASE_RENEW_INTERVAL_SECONDS: int = Field(default=300, ge=15, le=1800)
    INGESTION_STATUS_RETENTION_DAYS: int = Field(default=7, ge=1, le=365)
    INGESTION_STATUS_CLEANUP_INTERVAL_SECONDS: int = Field(default=86400, ge=60)
    INGESTION_PROMOTION_RECONCILE_INTERVAL_SECONDS: int = Field(default=300, ge=30, le=3600)
    DOCUMENT_ARCHIVE_PREFIX: str = "archive"
    ARCHIVED_BLOB_ACCESS_TIER: str = "Cool"
    AUTH_MODE: Literal["jwt", "local"] = "jwt"
    AUTH_JWKS_URL: str | None = None
    AUTH_ISSUER: str | None = None
    AUTH_AUDIENCE: str | None = None
    LOCAL_DEMO_TOKEN: str | None = None
    LOCAL_DEMO_SUBJECT: str = "local-demo-user"
    LOCAL_DEMO_ROLES: str = "rag.admin"
    LOCAL_DEMO_DEPARTMENTS: str = "IT,Health,HR,Finance"
    CORS_ALLOWED_ORIGINS: str = ""
    RATE_LIMIT_REQUESTS: int = Field(default=120, ge=1, le=10000)
    RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1, le=3600)
    RATE_LIMIT_INGEST_REQUESTS: int = Field(default=20, ge=1, le=10000)
    RATE_LIMIT_CHAT_REQUESTS: int = Field(default=60, ge=1, le=10000)
    RATE_LIMIT_IP_REQUESTS: int = Field(default=600, ge=1, le=100000)
    # USD per million tokens. Left unset, token counts are recorded without a cost estimate.
    LLM_INPUT_COST_PER_MTOK: float | None = Field(default=None, ge=0)
    LLM_OUTPUT_COST_PER_MTOK: float | None = Field(default=None, ge=0)
    OTEL_CONSOLE_EXPORT: bool = False
    MAX_BULK_FILES: int = Field(default=20, ge=1, le=100)
    MAX_BULK_UPLOAD_BYTES: int = Field(default=500 * 1024 * 1024, ge=1 * 1024 * 1024, le=2 * 1024 * 1024 * 1024)
    AZURE_INGESTION_DEADLETTER_QUEUE_NAME: str = "document-ingestion-deadletter"
    INGESTION_QUEUE_SEND_RETRIES: int = Field(default=3, ge=1, le=10)
    INGESTION_QUEUE_CONTENTION_VISIBILITY_SECONDS: int = Field(default=30, ge=1, le=300)
    INGESTION_EMBEDDING_BATCH_SIZE: int = Field(default=64, ge=1, le=256)
    INGESTION_SEARCH_BATCH_SIZE: int = Field(default=100, ge=1, le=500)
    MALWARE_SCAN_ENABLED: bool = True
    MALWARE_SCAN_HOST: str = "127.0.0.1"
    MALWARE_SCAN_PORT: int = Field(default=3310, ge=1, le=65535)
    MALWARE_SCAN_TIMEOUT_SECONDS: float = Field(default=10.0, ge=1.0, le=120.0)
    SMTP_HOST: str | None = None
    SMTP_PORT: int = Field(default=587, ge=1, le=65535)
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM: str | None = None
    NOTIFICATION_EMAIL_TO: str | None = None
    SMTP_USE_TLS: bool = True

    @model_validator(mode="after")
    def validate_queue_timing(self):
        if self.INGESTION_QUEUE_LEASE_RENEW_INTERVAL_SECONDS >= self.INGESTION_QUEUE_VISIBILITY_TIMEOUT_SECONDS:
            raise ValueError("Queue lease renewal interval must be shorter than the visibility timeout.")
        if self.AUTH_MODE == "jwt" and not all((
            self.AUTH_JWKS_URL, self.AUTH_ISSUER, self.AUTH_AUDIENCE
        )):
            raise ValueError("JWT authentication requires AUTH_JWKS_URL, AUTH_ISSUER, and AUTH_AUDIENCE.")
        if self.AUTH_MODE == "local" and (
            not self.LOCAL_DEMO_TOKEN
            or len(self.LOCAL_DEMO_TOKEN) < 32
            or self.LOCAL_DEMO_TOKEN.startswith("REPLACE_WITH_")
        ):
            raise ValueError("Local authentication requires a unique LOCAL_DEMO_TOKEN of at least 32 characters.")
        if self.AUTH_MODE == "local" and (
            not self.LOCAL_DEMO_SUBJECT.strip() or not self.LOCAL_DEMO_ROLES.strip()
            or not self.LOCAL_DEMO_DEPARTMENTS.strip()
        ):
            raise ValueError("Local demo subject, roles, and departments must be configured.")
        if (self.AI_PROVIDER == "local" or self.SEARCH_BACKEND == "local") and self.APP_MODE != "local":
            raise ValueError("Local AI and search backends require APP_MODE=local.")
        if self.APP_MODE == "local" and not self.AZURE_STORAGE_CONNECTION_STRING:
            raise ValueError("Local mode requires AZURE_STORAGE_CONNECTION_STRING for Azurite or local storage.")
        if self.APP_MODE == "cloud":
            endpoints = {
                "AZURE_STORAGE_BLOB_ENDPOINT": self.AZURE_STORAGE_BLOB_ENDPOINT,
                "AZURE_SEARCH_ENDPOINT": self.AZURE_SEARCH_ENDPOINT,
            }
            if self.INGESTION_QUEUE_ENABLED:
                endpoints["AZURE_STORAGE_QUEUE_ENDPOINT"] = self.AZURE_STORAGE_QUEUE_ENDPOINT
            if self.AZURE_DOCUMENT_INTELLIGENCE_ENABLED:
                endpoints["AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT"] = self.AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT
            for name, endpoint in endpoints.items():
                if not endpoint or urlparse(endpoint).scheme != "https" or not urlparse(endpoint).netloc:
                    raise ValueError(f"{name} must be a valid HTTPS endpoint in cloud mode.")
            legacy_keys = {
                "AZURE_STORAGE_CONNECTION_STRING": self.AZURE_STORAGE_CONNECTION_STRING,
                "AZURE_SEARCH_ADMIN_KEY": self.AZURE_SEARCH_ADMIN_KEY,
                "AZURE_SEARCH_QUERY_KEY": self.AZURE_SEARCH_QUERY_KEY,
                "AZURE_DOCUMENT_INTELLIGENCE_KEY": self.AZURE_DOCUMENT_INTELLIGENCE_KEY,
            }
            if any(legacy_keys.values()):
                raise ValueError(
                    "Cloud mode uses Microsoft Entra ID; remove legacy Azure key "
                    "and connection-string settings."
                )
        elif self.SEARCH_BACKEND == "azure" and not self.AZURE_SEARCH_ENDPOINT:
            raise ValueError("AZURE_SEARCH_ENDPOINT is required when SEARCH_BACKEND=azure.")
        if self.AI_PROVIDER == "cloud" and not self.ANTHROPIC_API_KEY:
            raise ValueError("ANTHROPIC_API_KEY is required for the Anthropic chat provider.")
        if self.AI_PROVIDER == "cloud" and not self.GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY is required for Gemini embeddings.")
        if not self.LLM_MODEL.strip() or not self.GEMINI_EMBEDDING_MODEL.strip():
            raise ValueError("LLM_MODEL and GEMINI_EMBEDDING_MODEL must not be empty.")
        if self.ARCHIVED_BLOB_ACCESS_TIER not in {"Hot", "Cool", "Cold", "Archive"}:
            raise ValueError("ARCHIVED_BLOB_ACCESS_TIER must be Hot, Cool, Cold, or Archive.")
        if not self.DOCUMENT_ARCHIVE_PREFIX.strip("/"):
            raise ValueError("DOCUMENT_ARCHIVE_PREFIX cannot be empty.")
        return self

    class Config:
        env_file = ".env"
        env_ignore_empty = True
        extra = "ignore"


settings = Settings()
