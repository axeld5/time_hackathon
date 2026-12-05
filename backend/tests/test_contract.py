"""The API contract (api/schemas.py) is declared on every route and exported to schemas/openapi.json."""

from fastapi.routing import APIRoute

from biscuitpilot.api import main


def test_every_route_declares_its_response_model():
    missing = [
        r.path
        for r in main.app.routes
        if isinstance(r, APIRoute) and r.path.startswith("/api") and r.response_model is None
    ]
    assert missing == []


def test_committed_openapi_is_current():
    assert main.OPENAPI_FILE.read_text() == main.openapi_text(), "run `make schema`"
