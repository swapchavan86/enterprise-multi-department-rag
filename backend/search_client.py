"""Single place that builds the document search client."""
from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient


def get_search_client(app_settings, *, read_only: bool = False):
    """Return the configured client. Read paths use the query key when one is set."""
    if getattr(app_settings, "SEARCH_BACKEND", "azure") == "local":
        from backend.local_search import LocalSearchClient
        return LocalSearchClient(app_settings.LOCAL_SEARCH_PATH)
    key = app_settings.AZURE_SEARCH_ADMIN_KEY
    if read_only:
        key = getattr(app_settings, "AZURE_SEARCH_QUERY_KEY", None) or key
    return SearchClient(
        endpoint=app_settings.AZURE_SEARCH_ENDPOINT,
        index_name=app_settings.AZURE_SEARCH_INDEX_NAME,
        credential=AzureKeyCredential(key),
    )
