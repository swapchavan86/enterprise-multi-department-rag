import json
from types import SimpleNamespace

from azure.core import MatchConditions
from azure.core.exceptions import ResourceExistsError, ResourceModifiedError, ResourceNotFoundError

from backend.shared_rate_limit import BlobRateLimiter


class FakeBlob:
    def __init__(self, store, name):
        self.store = store
        self.name = name

    def get_blob_properties(self):
        if self.name not in self.store:
            raise ResourceNotFoundError()
        value, etag = self.store[self.name]
        return SimpleNamespace(etag=etag)

    def download_blob(self):
        if self.name not in self.store:
            raise ResourceNotFoundError()
        return SimpleNamespace(readall=lambda: self.store[self.name][0])

    def upload_blob(self, data, overwrite=False, etag=None, match_condition=None):
        if not overwrite and self.name in self.store:
            raise ResourceExistsError()
        if match_condition == MatchConditions.IfNotModified:
            if self.name not in self.store or self.store[self.name][1] != etag:
                raise ResourceModifiedError()
        previous = self.store.get(self.name, (None, 0))[1]
        self.store[self.name] = (data.encode() if isinstance(data, str) else data, previous + 1)


class FakeBlobService:
    def __init__(self):
        self.store = {}

    def get_blob_client(self, container, blob):
        return FakeBlob(self.store, f"{container}/{blob}")


def test_shared_rate_limiter_is_shared_between_instances():
    storage = FakeBlobService()
    first = BlobRateLimiter(storage, "documents", "limits", 2, 60)
    second = BlobRateLimiter(storage, "documents", "limits", 2, 60)

    assert first.allow("user-a", now=100.0) == (True, 0.0)
    assert second.allow("user-a", now=101.0) == (True, 0.0)
    allowed, retry = first.allow("user-a", now=102.0)
    assert allowed is False
    assert retry == 58.0


def test_shared_rate_limiter_expires_old_events():
    storage = FakeBlobService()
    limiter = BlobRateLimiter(storage, "documents", "limits", 1, 10)
    assert limiter.allow("client", now=100.0)[0]
    assert limiter.allow("client", now=111.0) == (True, 0.0)


def test_shared_rate_limiter_fails_closed_after_contention(monkeypatch):
    storage = FakeBlobService()
    limiter = BlobRateLimiter(storage, "documents", "limits", 1, 10, retries=1)
    blob = storage.get_blob_client("documents", "limits")
    monkeypatch.setattr(blob, "get_blob_properties", lambda: (_ for _ in ()).throw(ResourceNotFoundError()))
    monkeypatch.setattr(blob, "upload_blob", lambda *args, **kwargs: (_ for _ in ()).throw(ResourceExistsError()))
    monkeypatch.setattr(limiter, "_blob", lambda key: blob)
    assert limiter.allow("client", now=100.0) == (False, 10.0)
