"""
Unit tests for ResumeAnalyzerService.

The PDF text-extraction boundary is mocked so the tests don't need real PDF
fixtures. `call_ai_and_parse` is patched per-test the same way the other
service unit tests do it, via WrappingCallMock.
"""
from unittest.mock import MagicMock, patch

import pytest

from app.services.resume_service import ResumeAnalyzerService
from app.schemas.resume import ResumeResponse
from tests.conftest import WrappingAIMock, WrappingCallMock


@pytest.fixture
def mock_ai_client():
    """Concrete BaseAIClient stand-in (call_ai_and_parse is patched separately)."""
    client = MagicMock()
    client.complete = WrappingAIMock()
    return client


@pytest.fixture
def service(mock_ai_client):  # pylint: disable=redefined-outer-name
    return ResumeAnalyzerService(ai_client=mock_ai_client)


@pytest.mark.asyncio
@patch("app.services.resume_service.build_resume_prompt")
@patch("app.services.resume_service.extract_text_from_pdf")
@patch(
    "app.services.resume_service.call_ai_and_parse",
    new_callable=WrappingCallMock,
)
async def test_analyze_happy_path(
    mock_call, mock_extract, mock_build_prompt, service, mock_ai_client,
):
    """
    Service should: extract text → build prompt → call AI → wrap each list
    field via extract_list_field → construct ResumeResponse.
    """
    mock_extract.return_value = "RESUME TEXT"
    mock_build_prompt.return_value = "PROMPT"
    mock_call.return_value = {
        "summary": "Strong backend resume.",
        "strengths": ["Clear bullets", "Quantified results"],
        "improvements": ["Add a metrics-driven bullet to Acme"],
        "missing_keywords": ["Kubernetes"],
        "action_steps": ["Tailor headline to target role"],
    }

    response = await service.analyze(b"<pdf bytes>", "jane.pdf")

    mock_extract.assert_called_once_with(b"<pdf bytes>", max_chars=24_000)
    mock_build_prompt.assert_called_once_with("RESUME TEXT", "jane.pdf")
    mock_call.assert_called_once_with(mock_ai_client, "PROMPT")

    assert isinstance(response, ResumeResponse)
    assert response.summary == "Strong backend resume."
    assert response.strengths == ["Clear bullets", "Quantified results"]
    assert response.improvements == ["Add a metrics-driven bullet to Acme"]
    assert response.missing_keywords == ["Kubernetes"]
    assert response.action_steps == ["Tailor headline to target role"]
    # include_meta default False → llm_meta omitted.
    assert response.llm_meta is None


@pytest.mark.asyncio
@patch("app.services.resume_service.build_resume_prompt")
@patch("app.services.resume_service.extract_text_from_pdf")
@patch(
    "app.services.resume_service.call_ai_and_parse",
    new_callable=WrappingCallMock,
)
async def test_analyze_include_meta_attaches_llm_meta(
    mock_call, mock_extract, mock_build_prompt, service,
):
    mock_extract.return_value = "TEXT"
    mock_build_prompt.return_value = "P"
    mock_call.return_value = {
        "summary": "ok", "strengths": [], "improvements": [],
        "missing_keywords": [], "action_steps": [],
    }

    response = await service.analyze(b"<>", "x.pdf", include_meta=True)

    assert response.llm_meta is not None
    assert response.llm_meta.model == "fake-model"


@pytest.mark.asyncio
@patch("app.services.resume_service.build_resume_prompt")
@patch("app.services.resume_service.extract_text_from_pdf")
@patch(
    "app.services.resume_service.call_ai_and_parse",
    new_callable=WrappingCallMock,
)
async def test_analyze_handles_missing_fields_with_safe_defaults(
    mock_call, mock_extract, mock_build_prompt, service,
):
    """An LLM that omits some fields shouldn't crash — empty defaults apply."""
    mock_extract.return_value = "T"
    mock_build_prompt.return_value = "P"
    mock_call.return_value = {"summary": "minimal"}  # everything else missing

    response = await service.analyze(b"<>", "x.pdf")
    assert response.summary == "minimal"
    assert response.strengths == []
    assert response.improvements == []
    assert response.missing_keywords == []
    assert response.action_steps == []


@pytest.mark.asyncio
@patch("app.services.resume_service.extract_text_from_pdf")
async def test_analyze_propagates_empty_pdf_value_error(mock_extract, service):
    """ValueError from the PDF extractor must propagate so the route can 400."""
    mock_extract.side_effect = ValueError("PDF contains no extractable text.")

    with pytest.raises(ValueError, match="no extractable text"):
        await service.analyze(b"<scanned image pdf>", "image.pdf")