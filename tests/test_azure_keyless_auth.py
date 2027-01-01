"""Mocked local/cloud authentication coverage with no live Azure calls."""

from types import SimpleNamespace

import pytest

from backend import azure_credentials, azure_search
from backend.config import Settings
from backend.ingestion.providers.azure_document_intelligence import (
    AzureDocumentIntelligenceParser,
)
from backend.ingestion.queueing import IngestionQueue
from backend.ingestion.service import DocumentIngestionService
from backend.search_client import get_search_client

TOKEN = object()


def cloud_settings(**overrides):
    values = {
        "APP_MODE": "cloud",
        "AUTH_MODE": "local",
        "LOCAL_DEMO_TOKEN": "ci-only-placeholder-token-not-a-secret-000",
        "AZURE_STORAGE_CONNECTION_STRING": "",
        "AZURE_STORAGE_BLOB_ENDPOINT": "https://storage.blob.core.windows.net",
        "AZURE_STORAGE_QUEUE_ENDPOINT": "https://storage.queue.core.windows.net",
        "AZURE_SEARCH_ENDPOINT": "https://search.search.windows.net",
        "AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT": "https://docs.cognitiveservices.azure.com",
        "AZURE_SEARCH_ADMIN_KEY": "",
        "AZURE_SEARCH_QUERY_KEY": "",
        "AZURE_DOCUMENT_INTELLIGENCE_KEY": "",
        "GEMINI_API_KEY": "placeholder",
        "ANTHROPIC_API_KEY": "placeholder",
    }
    values.update(overrides)
    return Settings(**values)


def test_credential_factory_is_lazy_cached_and_supports_user_assigned_identity(monkeypatch):
    calls = []

    class FakeCredential:
        def get_token(self, *scopes, **kwargs):
            return TOKEN

    def build(**kwargs):
        calls.append(kwargs)
        return FakeCredential()

    azure_credentials.clear_azure_credential_cache()
    monkeypatch.setattr(azure_credentials, "DefaultAzureCredential", build)
    settings = SimpleNamespace(APP_MODE="cloud", AZURE_CLIENT_ID="client-id")

    first = azure_credentials.get_azure_credential(settings)
    second = azure_credentials.get_azure_credential(settings)

    assert first is second
    assert first.get_token("https://storage.azure.com/.default") is TOKEN
    assert calls == [{"managed_identity_client_id": "client-id"}]


def test_local_mode_does_not_create_a_credential(monkeypatch):
    def fail(**kwargs):
        raise AssertionError("local mode must not initialize DefaultAzureCredential")

    monkeypatch.setattr(azure_credentials, "DefaultAzureCredential", fail)
    azure_credentials.clear_azure_credential_cache()
    assert azure_credentials.get_azure_credential(SimpleNamespace(APP_MODE="local")) is None


def test_credential_initialization_failure_is_explicit_and_secret_free(monkeypatch):
    azure_credentials.clear_azure_credential_cache()
    monkeypatch.setattr(
        azure_credentials,
        "_build_credential",
        lambda client_id: (_ for _ in ()).throw(RuntimeError("credential backend failed")),
    )
    credential = azure_credentials.get_azure_credential(
        SimpleNamespace(APP_MODE="cloud", AZURE_CLIENT_ID=None)
    )
    with pytest.raises(RuntimeError, match="Microsoft Entra credential initialization failed") as error:
        credential.get_token("https://storage.azure.com/.default")
    assert "credential backend failed" not in str(error.value)


def test_cloud_configuration_requires_endpoints_and_rejects_legacy_keys():
    with pytest.raises(ValueError, match="AZURE_STORAGE_BLOB_ENDPOINT"):
        cloud_settings(AZURE_STORAGE_BLOB_ENDPOINT=None)
    with pytest.raises(ValueError, match="legacy Azure key"):
        cloud_settings(AZURE_SEARCH_ADMIN_KEY="legacy-key")


def test_cloud_configuration_requires_queue_endpoint_when_queue_enabled():
    with pytest.raises(ValueError, match="AZURE_STORAGE_QUEUE_ENDPOINT"):
        cloud_settings(INGESTION_QUEUE_ENABLED=True, AZURE_STORAGE_QUEUE_ENDPOINT=None)


def test_local_configuration_keeps_connection_string_path():
    settings = Settings(
        APP_MODE="local",
        AUTH_MODE="local",
        LOCAL_DEMO_TOKEN="ci-only-placeholder-token-not-a-secret-000",
        AI_PROVIDER="local",
        SEARCH_BACKEND="local",
        AZURE_STORAGE_CONNECTION_STRING="UseDevelopmentStorage=true",
    )
    assert settings.AZURE_STORAGE_CONNECTION_STRING == "UseDevelopmentStorage=true"


def test_cloud_blob_service_uses_endpoint_and_token_credential(monkeypatch):
    created = {}

    class FakeBlobService:
        def __init__(self, **kwargs):
            created.update(kwargs)

    monkeypatch.setattr("backend.ingestion.service.BlobServiceClient", FakeBlobService)
    monkeypatch.setattr("backend.ingestion.service.get_azure_credential", lambda settings: TOKEN)
    service = DocumentIngestionService(cloud_settings(), parser=object())
    assert service.blob_service
    assert created == {
        "account_url": "https://storage.blob.core.windows.net",
        "credential": TOKEN,
    }


def test_cloud_queue_clients_use_endpoint_and_token_credential(monkeypatch):
    created = []

    class FakeQueueClient:
        def __init__(self, **kwargs):
            created.append(kwargs)

    monkeypatch.setattr("backend.ingestion.queueing.QueueClient", FakeQueueClient)
    monkeypatch.setattr("backend.ingestion.queueing.get_azure_credential", lambda settings: TOKEN)
    settings = cloud_settings(INGESTION_QUEUE_ENABLED=True)
    IngestionQueue(settings, object())
    assert [item["account_url"] for item in created] == [
        "https://storage.queue.core.windows.net",
        "https://storage.queue.core.windows.net",
    ]
    assert all(item["credential"] is TOKEN for item in created)


def test_document_intelligence_uses_injected_token_credential(monkeypatch):
    created = {}

    class FakeClient:
        def __init__(self, **kwargs):
            created.update(kwargs)

    monkeypatch.setattr(
        "backend.ingestion.providers.azure_document_intelligence.DocumentIntelligenceClient",
        FakeClient,
    )
    AzureDocumentIntelligenceParser(
        "https://docs.cognitiveservices.azure.com",
        model="prebuilt-layout",
        credential=TOKEN,
    )
    assert created == {
        "endpoint": "https://docs.cognitiveservices.azure.com",
        "credential": TOKEN,
    }


def test_search_clients_use_token_credential_for_query_and_index_management(monkeypatch):
    search_created = {}
    index_created = {}

    class FakeSearchClient:
        def __init__(self, **kwargs):
            search_created.update(kwargs)

    class FakeIndexClient:
        def __init__(self, **kwargs):
            index_created.update(kwargs)

    monkeypatch.setattr("backend.search_client.SearchClient", FakeSearchClient)
    monkeypatch.setattr("backend.search_client.get_azure_credential", lambda settings: TOKEN)
    monkeypatch.setattr(azure_search, "SearchIndexClient", FakeIndexClient)
    monkeypatch.setattr(azure_search, "get_azure_credential", lambda settings: TOKEN)
    settings = cloud_settings()
    monkeypatch.setattr(azure_search, "settings", settings)

    get_search_client(settings, read_only=True)
    azure_search.get_index_client()

    assert search_created["credential"] is TOKEN
    assert search_created["endpoint"] == settings.AZURE_SEARCH_ENDPOINT
    assert index_created["credential"] is TOKEN
    assert index_created["endpoint"] == settings.AZURE_SEARCH_ENDPOINT
