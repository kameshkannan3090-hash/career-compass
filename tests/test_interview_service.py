"""
Unit tests for the InterviewService orchestration logic.

End-to-end coverage of the /interview endpoint lives in
tests/integration/test_interview_api.py.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.interview_service import InterviewService
from app.schemas.interview import InterviewRequest, InterviewResponse, ScoreDimension
from tests.conftest import WrappingAIMock, WrappingCallMock


# ==========================================
# Fixtures & Setup
# ==========================================

@pytest.fixture
def mock_ai_client():
    """Mocks the BaseAIClient dependency."""
    client = MagicMock()
    client.complete = WrappingAIMock()
    return client


@pytest.fixture
def sample_request():
    """A schema-valid InterviewRequest reused across cases."""
    return InterviewRequest(
        role="Frontend Engineer",
        question="Explain React lifecycle hooks.",
        user_answer="React functional components use useEffect for lifecycle.",
        difficulty="medium",
    )


# ==========================================
# Service Orchestration Tests
# ==========================================

@pytest.mark.asyncio
@patch("app.services.interview_service.build_interview_prompt")
@patch("app.services.interview_service.call_ai_and_parse", new_callable=WrappingCallMock)
@pytest.mark.parametrize("scores, expected_overall, expected_verdict", [
    ([9, 8, 8], 8, "strong"),      # avg 8.33 -> 8 -> "strong"
    ([8, 8],    8, "strong"),      # boundary: 8 -> "strong"
    ([7, 7, 7], 7, "acceptable"),  # boundary: 7 -> "acceptable" (>=5, not >=8)
    ([6, 5, 4], 5, "acceptable"),  # avg 5.0 -> "acceptable"
    ([5],       5, "acceptable"),  # boundary: 5 -> "acceptable"
    ([4, 3],    4, "needs work"),  # avg 3.5 -> 4 -> "needs work" (<5)
])
async def test_evaluate_success_with_breakdown_averages(
    mock_parse,
    mock_build_prompt,
    mock_ai_client,
    sample_request,
    scores,
    expected_overall,
    expected_verdict,
):
    """Verdict calculations across the verdict thresholds and their boundaries."""
    mock_build_prompt.return_value = "Mock Prompt Text"
    mock_ai_client.complete.return_value = '{"raw": "json"}'

    mock_parse.return_value = {
        "score_breakdown": [
            {"dimension": f"Dim {i}", "score": s, "feedback": "Good"}
            for i, s in enumerate(scores)
        ],
        "strengths": ["Clean code"],
        "improvements": ["Optimize complexity"],
        "model_answer": "This is how you do it.",
        "follow_up_questions": ["What about performance?"],
    }

    service = InterviewService(ai_client=mock_ai_client)
    response = await service.evaluate(sample_request)

    mock_build_prompt.assert_called_once_with(sample_request)
    mock_parse.assert_called_once_with(mock_ai_client, "Mock Prompt Text")

    assert isinstance(response, InterviewResponse)
    assert response.role == "Frontend Engineer"
    assert response.overall_score == expected_overall
    assert response.verdict == expected_verdict
    assert len(response.score_breakdown) == len(scores)
    assert isinstance(response.score_breakdown[0], ScoreDimension)


@pytest.mark.asyncio
@patch("app.services.interview_service.build_interview_prompt")
@patch("app.services.interview_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_evaluate_fallback_to_overall_score(
    mock_parse,
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """When score_breakdown is empty, fall back to data['overall_score']."""
    mock_build_prompt.return_value = "Prompt"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "score_breakdown": [],
        "overall_score": 9,
        "strengths": [],
        "improvements": [],
    }

    service = InterviewService(ai_client=mock_ai_client)
    response = await service.evaluate(sample_request)

    assert response.overall_score == 9
    assert response.verdict == "strong"
    assert response.score_breakdown == []


@pytest.mark.asyncio
@patch("app.services.interview_service.build_interview_prompt")
@patch("app.services.interview_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_evaluate_coerces_scores_and_skips_bad_items(
    mock_parse,
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """Non-dict items, empty fields, and non-numeric/out-of-range scores are handled."""
    mock_build_prompt.return_value = "P"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "score_breakdown": [
            "garbage-string",                                         # non-dict -> drop
            {"dimension": "", "score": 8, "feedback": "ok"},          # empty dimension -> drop
            {"dimension": "Clarity", "score": "high", "feedback": "?"},  # bad score -> drop
            {"dimension": "Depth", "score": 11, "feedback": "?"},     # out-of-range -> clamp to 10
            {"dimension": "Correctness", "score": 8, "feedback": "ok"},
        ],
    }

    service = InterviewService(ai_client=mock_ai_client)
    response = await service.evaluate(sample_request)

    by_dim = {d.dimension: d.score for d in response.score_breakdown}
    assert by_dim == {"Depth": 10, "Correctness": 8}
    # avg(10, 8) = 9 -> "strong"
    assert response.overall_score == 9
    assert response.verdict == "strong"


@pytest.mark.asyncio
@patch("app.services.interview_service.build_interview_prompt")
@patch("app.services.interview_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_evaluate_handles_malformed_payload(
    mock_parse,
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """Non-list score_breakdown / strengths / follow_up_questions are tolerated."""
    mock_build_prompt.return_value = "P"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "score_breakdown": "not a list",     # bad: str, not list
        "strengths": "Clear",                # bad: str, not list
        "improvements": ["Practice"],
        "follow_up_questions": None,         # bad: None, not list
        "overall_score": 6,
        "model_answer": "ok",
    }

    service = InterviewService(ai_client=mock_ai_client)
    response = await service.evaluate(sample_request)

    assert response.score_breakdown == []
    assert response.strengths == []
    assert response.improvements == ["Practice"]
    assert response.follow_up_questions == []
    # No breakdown -> fell back to overall_score=6 -> "acceptable".
    assert response.overall_score == 6
    assert response.verdict == "acceptable"


@pytest.mark.asyncio
@patch("app.services.interview_service.build_interview_prompt")
@patch("app.services.interview_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_evaluate_clamps_overall_score_fallback(
    mock_parse,
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """Out-of-range overall_score from the AI is clamped to the schema range."""
    mock_build_prompt.return_value = "P"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "score_breakdown": [],
        "overall_score": 15,
    }

    service = InterviewService(ai_client=mock_ai_client)
    response = await service.evaluate(sample_request)

    assert response.overall_score == 10
    assert response.verdict == "strong"


@pytest.mark.asyncio
@patch("app.services.interview_service.build_interview_prompt")
async def test_evaluate_propagates_ai_exceptions(
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """AI-layer exceptions must bubble up to the caller."""
    mock_build_prompt.return_value = "Prompt"
    mock_ai_client.complete.side_effect = RuntimeError("Gemini Timeout")

    service = InterviewService(ai_client=mock_ai_client)
    with pytest.raises(RuntimeError, match="Gemini Timeout"):
        await service.evaluate(sample_request)


@pytest.mark.asyncio
@patch("app.services.interview_service.build_interview_prompt")
async def test_evaluate_real_parse_end_to_end(
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """Service wiring against the real parse_json_response (no parse mock)."""
    mock_build_prompt.return_value = "P"
    mock_ai_client.complete.return_value = """
    {
        "score_breakdown": [
            {"dimension": "Clarity", "score": 8, "feedback": "Clear"},
            {"dimension": "Depth", "score": 6, "feedback": "Could go deeper"}
        ],
        "strengths": ["Good structure"],
        "improvements": ["Add examples"],
        "model_answer": "An ideal answer would...",
        "follow_up_questions": ["What about edge cases?"]
    }
    """

    service = InterviewService(ai_client=mock_ai_client)
    response = await service.evaluate(sample_request)

    assert response.role == "Frontend Engineer"
    # avg(8, 6) = 7 -> "acceptable"
    assert response.overall_score == 7
    assert response.verdict == "acceptable"
    assert len(response.score_breakdown) == 2
    assert response.strengths == ["Good structure"]
    assert response.improvements == ["Add examples"]
    assert response.follow_up_questions == ["What about edge cases?"]


# ─── Coercion edge cases ───────────────────────────────────────────────

@pytest.mark.asyncio
@patch("app.services.interview_service.build_interview_prompt")
@patch("app.services.interview_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_evaluate_float_score_rounded_and_bool_score_rejected(
    mock_parse,
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """
    _coerce_score: floats are rounded to int (line 33); booleans are rejected
    (line 29) — the dimension carrying a bool score gets dropped while the
    one with a float score is kept and rounded.
    """
    mock_build_prompt.return_value = "P"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "score_breakdown": [
            {"dimension": "Clarity", "score": 7.6, "feedback": "ok"},
            {"dimension": "Depth", "score": True, "feedback": "boolish"},
        ],
        "strengths": [],
        "improvements": [],
        "model_answer": "x",
        "follow_up_questions": [],
    }

    service = InterviewService(ai_client=mock_ai_client)
    response = await service.evaluate(sample_request)

    # 7.6 rounded → 8; bool dropped → only one dimension kept.
    assert len(response.score_breakdown) == 1
    assert response.score_breakdown[0].score == 8
    assert response.overall_score == 8


@pytest.mark.asyncio
@patch("app.services.interview_service.build_interview_prompt")
@patch("app.services.interview_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_evaluate_non_string_model_answer_coerced_to_empty(
    mock_parse,
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """
    _coerce_str: when the AI returns a non-string value for `model_answer`
    (e.g. a dict), it logs a warning and falls back to "".
    """
    mock_build_prompt.return_value = "P"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "score_breakdown": [],
        "strengths": [],
        "improvements": [],
        "model_answer": {"unexpected": "shape"},
        "follow_up_questions": [],
    }

    service = InterviewService(ai_client=mock_ai_client)
    response = await service.evaluate(sample_request)

    assert response.model_answer == ""
