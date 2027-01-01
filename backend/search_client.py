"""Single place that builds the document search client."""
from azure.search.documents import SearchClient

from backend.azure_credentials import get_azure_credential


def get_search_client(app_settings, *, read_only: bool = False):
    """Return the configured local or Microsoft Entra-authenticated client."""
    if getattr(app_settings, "SEARCH_BACKEND", "azure") == "local":
        from backend.local_search import LocalSearchClient
        return LocalSearchClient(app_settings.LOCAL_SEARCH_PATH)
    return SearchClient(
        endpoint=app_settings.AZURE_SEARCH_ENDPOINT,
        index_name=app_settings.AZURE_SEARCH_INDEX_NAME,
        credential=get_azure_credential(app_settings),
    )
