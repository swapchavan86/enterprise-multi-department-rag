def test_document_catalogue_route_is_registered():
    from backend.main import app
    assert "/api/documents" in app.openapi()["paths"]

def test_authenticated_identity_endpoint_is_registered():
    from backend.main import app
    assert "/api/me" in app.openapi()["paths"]
