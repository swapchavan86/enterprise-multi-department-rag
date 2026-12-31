"""Test settings (placeholders, no network) and in-memory Azure Storage fakes."""
import os
from types import SimpleNamespace

for _name, _value in {
    "AUTH_MODE": "local",
    "LOCAL_DEMO_TOKEN": "ci-only-placeholder-token-not-a-secret-000",
    "MALWARE_SCAN_ENABLED": "false",
    "AZURE_STORAGE_CONNECTION_STRING": "UseDevelopmentStorage=true",
    "AZURE_SEARCH_ENDPOINT": "https://ci-placeholder.search.windows.net",
    "AZURE_SEARCH_ADMIN_KEY": "ci-only-placeholder-key",
    "GEMINI_API_KEY": "ci-only-placeholder-key",
    "ANTHROPIC_API_KEY": "ci-only-placeholder-key",
}.items():
    os.environ.setdefault(_name, _value)

import pytest  # noqa: E402
from azure.core.exceptions import ResourceExistsError, ResourceModifiedError, ResourceNotFoundError  # noqa: E402


class FakeBlob:
    def __init__(self, store, name):
        self.store, self.name = store, name

    def _entry(self):
        if self.name not in self.store:
            raise ResourceNotFoundError("missing")
        return self.store[self.name]

    def upload_blob(self, data, overwrite=False, metadata=None, etag=None, match_condition=None):
        current = self.store.get(self.name)
        if current and not overwrite:
            raise ResourceExistsError("exists")
        if etag is not None and current and current["etag"] != etag:
            raise ResourceModifiedError("changed")
        data = data.encode() if isinstance(data, str) else bytes(data)
        self.store[self.name] = {"data": data, "metadata": metadata or {},
                                 "etag": (current["etag"] if current else 0) + 1}

    def download_blob(self):
        data = self._entry()["data"]
        return SimpleNamespace(readall=lambda: data)

    def get_blob_properties(self):
        entry = self._entry()
        return SimpleNamespace(etag=entry["etag"], metadata=entry["metadata"],
                               size=len(entry["data"]), last_modified=None)

    def delete_blob(self):
        self._entry()
        del self.store[self.name]

    def create_append_blob(self):
        self.upload_blob(b"", overwrite=False)

    def append_block(self, data):
        self._entry()["data"] += data

    def set_standard_blob_tier(self, tier):
        self._entry()["tier"] = tier

    def acquire_lease(self, lease_duration):
        return SimpleNamespace(renew=lambda: None, release=lambda: None)


class FakeBlobService:
    def __init__(self):
        self.store = {}

    def get_blob_client(self, container, blob):
        return FakeBlob(self.store, blob)

    def get_container_client(self, container):
        return SimpleNamespace(list_blobs=lambda name_starts_with="": [
            SimpleNamespace(name=name, last_modified=None)
            for name in sorted(self.store) if name.startswith(name_starts_with)
        ])

    def create_container(self, name):
        return None


@pytest.fixture
def blob_service():
    return FakeBlobService()


@pytest.fixture
def local_backends(monkeypatch, tmp_path):
    """Switch models and search to the local stand-ins for one test."""
    from backend.config import settings

    for name, value in {"APP_MODE": "local", "AI_PROVIDER": "local", "SEARCH_BACKEND": "local",
                        "LOCAL_SEARCH_PATH": str(tmp_path / "search.sqlite3")}.items():
        monkeypatch.setattr(settings, name, value)
    return settings
