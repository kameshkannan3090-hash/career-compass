"""
Small tests for the bits that the existing suite doesn't naturally exercise:
  - app.dependencies.get_ai_dependency (wraps base.get_ai_client)
  - app.main exception handlers reached via raw transport errors
"""
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


def test_get_ai_dependency_delegates_to_get_ai_client():
    """Imported via app.dependencies; should just delegate to base.get_ai_client."""
    from app import dependencies  # noqa: WPS433
    sentinel = object()
    with patch("app.dependencies.get_ai_client", return_value=sentinel) as fac:
        result = dependencies.get_ai_dependency()
    fac.assert_called_once_with()
    assert result is sentinel


def test_validation_handler_includes_body_in_log_path(caplog):
    """
    Hits the RequestValidationError handler with a body the validator rejects.
    The handler tries to `request.json()` to log it; for a well-formed JSON
    body this succeeds (the parser branch). We just need to verify the handler
    returns 422 with the standard error envelope, exercising the body-log
    code path.
    """
    with TestClient(app) as client:
        # Missing required fields → triggers RequestValidationError.
        res = client.post("/roadmap/", json={"target_role": ""})
    assert res.status_code == 422
    assert "detail" in res.json()


def test_validation_handler_unparseable_body_branch():
    """
    Sends a body that's NOT valid JSON but with a JSON content-type. The
    handler's `await request.json()` raises, and the except branch substitutes
    'Could not parse request body as JSON' for logging — exercising the
    fallback path.
    """
    with TestClient(app) as client:
        res = client.post(
            "/roadmap/",
            content=b"<<< not json >>>",
            headers={"content-type": "application/json"},
        )
    # FastAPI still returns 422 because Pydantic rejects the body.
    assert res.status_code == 422