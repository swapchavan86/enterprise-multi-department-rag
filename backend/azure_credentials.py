"""Shared, lazy Microsoft Entra credentials for cloud Azure SDK clients."""

from functools import lru_cache

from azure.identity import DefaultAzureCredential


class _LazyCredential:
    """TokenCredential-compatible wrapper that defers identity construction."""

    def __init__(self, client_id: str | None):
        self.client_id = client_id
        self._credential = None

    def _get_credential(self):
        if self._credential is None:
            try:
                self._credential = _build_credential(self.client_id)
            except Exception as exc:
                raise RuntimeError("Microsoft Entra credential initialization failed.") from exc
        return self._credential

    def get_token(self, *scopes, claims=None, tenant_id=None, enable_cae=False, **kwargs):
        return self._get_credential().get_token(
            *scopes,
            claims=claims,
            tenant_id=tenant_id,
            enable_cae=enable_cae,
            **kwargs,
        )

    def close(self):
        credential = self._credential
        if credential is not None and hasattr(credential, "close"):
            credential.close()


@lru_cache(maxsize=8)
def _build_credential(client_id: str | None):
    """Build one reusable credential per optional user-assigned identity."""
    if client_id:
        return DefaultAzureCredential(managed_identity_client_id=client_id)
    return DefaultAzureCredential()


def get_azure_credential(app_settings):
    """Return the process-shared cloud credential, or ``None`` in local mode."""
    if getattr(app_settings, "APP_MODE", "local") != "cloud":
        return None
    return _build_lazy_credential(getattr(app_settings, "AZURE_CLIENT_ID", None))


@lru_cache(maxsize=8)
def _build_lazy_credential(client_id: str | None):
    return _LazyCredential(client_id)


def clear_azure_credential_cache() -> None:
    """Clear cached credentials so tests and process reconfiguration are deterministic."""
    _build_credential.cache_clear()
    _build_lazy_credential.cache_clear()
