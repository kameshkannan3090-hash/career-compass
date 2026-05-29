"""
Unit tests for the CareerRecommendService orchestration logic.

End-to-end coverage of the /career/recommend endpoint lives in
tests/integration/test_career_api.py. Utility-level coverage for
calculate_skill_gap / calculate_match_score lives in tests/test_skill_utils.py.
"""
from unittest.mock import AsyncMock, patch

import pytest

from app.ai.base import BaseAIClient
from app.schemas.career import (
    CareerRecommendRequest,
    CareerRecommendResponse,
    CareerSuggestion,
)
from app.services.career_service import CareerRecommendService
from tests.conftest import WrappingAIMock, WrappingCallMock


@pytest.fixture
def mock_ai_client():
    """Fixture providing a mocked BaseAIClient."""
    client = AsyncMock(spec=BaseAIClient)
    client.complete = WrappingAIMock()
    return client


@pytest.fixture
def service(mock_ai_client):
    """Fixture providing the CareerRecommendService initialized with the mock AI client."""
    return CareerRecommendService(ai_client=mock_ai_client)


@pytest.fixture
def sample_request():
    """Fixture providing a standard recommendation request."""
    return CareerRecommendRequest(
        skills=["Python", "SQL", "Docker"],
        current_role="Software Engineer",
        years_experience=3,
        interests=["Data Engineering", "Cloud Architecture"],
    )


@pytest.mark.asyncio
@patch("app.services.career_service.build_career_recommend_prompt")
@patch("app.services.career_service.call_ai_and_parse", new_callable=WrappingCallMock)
@patch("app.services.career_service.calculate_skill_gap")
@patch("app.services.career_service.calculate_match_score")
async def test_recommend_success(
    mock_score,
    mock_gap,
    mock_parse,
    mock_build_prompt,
    service,
    mock_ai_client,
    sample_request,
):
    """
    Test the happy path of the recommend method.
    Ensures prompts are built, AI is called, parsing occurs,
    enrichment calculations are performed, and output is structured.
    """
    mock_build_prompt.return_value = "System: mock prompt content"
    mock_ai_client.complete.return_value = "{'mock': 'json_response'}"

    mock_parse.return_value = {
        "recommendations": [
            {
                "role": "Data Engineer",
                "industry": "Technology",
                "reasoning": "Strong background in SQL.",
                "required_skills": ["Python", "SQL", "Spark"],
                "estimated_transition_months": 3,
            }
        ]
    }

    mock_gap.return_value = {"missing_skills": ["Spark"]}
    mock_score.return_value = 0.85

    result = await service.recommend(sample_request)

    mock_build_prompt.assert_called_once_with(sample_request)
    mock_parse.assert_called_once_with(mock_ai_client, "System: mock prompt content")
    mock_gap.assert_called_once_with(["Python", "SQL", "Docker"], ["Python", "SQL", "Spark"])
    mock_score.assert_called_once_with(["Python", "SQL", "Docker"], ["Python", "SQL", "Spark"])

    assert isinstance(result, CareerRecommendResponse)
    assert result.total == 1
    assert result.based_on_skills == ["Python", "SQL", "Docker"]

    suggestion = result.recommendations[0]
    assert isinstance(suggestion, CareerSuggestion)
    assert suggestion.role == "Data Engineer"
    assert suggestion.match_score == 0.85
    assert suggestion.missing_skills == ["Spark"]


@pytest.mark.asyncio
@patch("app.services.career_service.build_career_recommend_prompt")
@patch("app.services.career_service.call_ai_and_parse", new_callable=WrappingCallMock)
@patch("app.services.career_service.calculate_skill_gap")
@patch("app.services.career_service.calculate_match_score")
async def test_recommend_ranks_by_match_score_descending(
    mock_score,
    mock_gap,
    mock_parse,
    mock_build_prompt,
    service,
    sample_request,
):
    """Ensures suggestions are sorted in descending order of their match score."""
    mock_build_prompt.return_value = "Prompt"
    mock_parse.return_value = {
        "recommendations": [
            {
                "role": "Low Match Role",
                "industry": "Tech",
                "reasoning": "r1",
                "required_skills": ["A"],
            },
            {
                "role": "High Match Role",
                "industry": "Tech",
                "reasoning": "r2",
                "required_skills": ["B"],
            },
            {
                "role": "Medium Match Role",
                "industry": "Tech",
                "reasoning": "r3",
                "required_skills": ["C"],
            },
        ]
    }
    mock_gap.return_value = {"missing_skills": []}

    mock_score.side_effect = [0.30, 0.95, 0.70]

    result = await service.recommend(sample_request)

    assert len(result.recommendations) == 3
    assert result.recommendations[0].role == "High Match Role"
    assert result.recommendations[0].match_score == 0.95

    assert result.recommendations[1].role == "Medium Match Role"
    assert result.recommendations[1].match_score == 0.70

    assert result.recommendations[2].role == "Low Match Role"
    assert result.recommendations[2].match_score == 0.30


@pytest.mark.asyncio
@patch("app.services.career_service.build_career_recommend_prompt")
@patch("app.services.career_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_recommend_empty_ai_response(
    mock_parse,
    mock_build_prompt,
    service,
    sample_request,
):
    """
    Ensures that empty recommendations in the AI response payload
    are gracefully handled, resulting in an empty response without failure.
    """
    mock_build_prompt.return_value = "Prompt"
    mock_parse.return_value = {}

    result = await service.recommend(sample_request)

    assert isinstance(result, CareerRecommendResponse)
    assert result.total == 0
    assert len(result.recommendations) == 0


@pytest.mark.asyncio
@patch("app.services.career_service.build_career_recommend_prompt")
async def test_recommend_ai_exception_propagation(
    mock_build_prompt,
    service,
    mock_ai_client,
    sample_request,
):
    """
    Verifies that any unexpected API or client exception from the AI layer
    is allowed to propagate naturally up to the caller/middleware.
    """
    mock_build_prompt.return_value = "Prompt"
    mock_ai_client.complete.side_effect = RuntimeError("API service unavailable")

    with pytest.raises(RuntimeError) as exc_info:
        await service.recommend(sample_request)

    assert "API service unavailable" in str(exc_info.value)


@pytest.mark.asyncio
@patch("app.services.career_service.build_career_recommend_prompt")
@patch("app.services.career_service.call_ai_and_parse", new_callable=WrappingCallMock)
@patch("app.services.career_service.calculate_skill_gap")
@patch("app.services.career_service.calculate_match_score")
async def test_recommend_drops_incomplete_items(
    mock_score,
    mock_gap,
    mock_parse,
    mock_build_prompt,
    service,
    sample_request,
):
    """Items missing required string fields or with non-list required_skills are dropped."""
    mock_build_prompt.return_value = "Prompt"
    mock_parse.return_value = {
        "recommendations": [
            # Valid — should be kept.
            {
                "role": "Data Engineer",
                "industry": "Tech",
                "reasoning": "Strong SQL background.",
                "required_skills": ["Python", "Spark"],
            },
            # Missing reasoning — drop.
            {
                "role": "ML Engineer",
                "industry": "Tech",
                "required_skills": ["Python", "PyTorch"],
            },
            # required_skills is a string, not a list — drop (would crash skill calc).
            {
                "role": "Cloud Architect",
                "industry": "Tech",
                "reasoning": "Cloud experience.",
                "required_skills": "AWS, GCP",
            },
            # Not a dict at all — drop.
            "garbage",
        ]
    }
    mock_gap.return_value = {"missing_skills": ["Spark"]}
    mock_score.return_value = 0.5

    result = await service.recommend(sample_request)

    assert result.total == 1
    assert result.recommendations[0].role == "Data Engineer"


@pytest.mark.asyncio
@patch("app.services.career_service.build_career_recommend_prompt")
@patch("app.services.career_service.call_ai_and_parse", new_callable=WrappingCallMock)
@patch("app.services.career_service.calculate_skill_gap")
@patch("app.services.career_service.calculate_match_score")
async def test_recommend_estimated_transition_months_optional(
    mock_score,
    mock_gap,
    mock_parse,
    mock_build_prompt,
    service,
    sample_request,
):
    """Missing or non-int estimated_transition_months becomes None rather than 0."""
    mock_build_prompt.return_value = "Prompt"
    mock_parse.return_value = {
        "recommendations": [
            {
                "role": "A",
                "industry": "Tech",
                "reasoning": "r",
                "required_skills": ["X"],
                # field omitted
            },
            {
                "role": "B",
                "industry": "Tech",
                "reasoning": "r",
                "required_skills": ["X"],
                "estimated_transition_months": "six",  # garbage
            },
            {
                "role": "C",
                "industry": "Tech",
                "reasoning": "r",
                "required_skills": ["X"],
                "estimated_transition_months": 4,
            },
        ]
    }
    mock_gap.return_value = {"missing_skills": []}
    mock_score.return_value = 0.5

    result = await service.recommend(sample_request)

    by_role = {s.role: s.estimated_transition_months for s in result.recommendations}
    assert by_role == {"A": None, "B": None, "C": 4}


@pytest.mark.asyncio
@patch("app.services.career_service.build_career_recommend_prompt")
@patch("app.services.career_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_recommend_drops_payload_when_recommendations_not_a_list(
    mock_parse,
    mock_build_prompt,
    service,
    mock_ai_client,
    sample_request,
):
    """
    When the AI returns `recommendations` as a non-list value, the service
    must coerce it to an empty list and return zero recommendations rather
    than crashing during iteration.
    """
    mock_build_prompt.return_value = "p"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {"recommendations": "this is not a list"}

    result = await service.recommend(sample_request)

    assert result.recommendations == []
    assert result.total == 0
    assert result.based_on_skills == sample_request.skills


@pytest.mark.asyncio
@patch("app.services.career_service.build_career_recommend_prompt")
@patch("app.services.career_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_recommend_drops_item_with_non_string_required_skills(
    mock_parse,
    mock_build_prompt,
    service,
    mock_ai_client,
    sample_request,
):
    """
    `required_skills` containing non-string entries makes the whole item
    invalid; the service drops it and reports zero recommendations.
    """
    mock_build_prompt.return_value = "p"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "recommendations": [
            {
                "role": "Engineer",
                "industry": "Tech",
                "reasoning": "fine",
                "required_skills": ["Python", 42, None],  # not all strings
                "estimated_transition_months": 3,
            }
        ]
    }

    result = await service.recommend(sample_request)
    assert result.recommendations == []
    assert result.total == 0


@pytest.mark.asyncio
@patch("app.services.career_service.build_career_recommend_prompt")
@patch("app.services.career_service.call_ai_and_parse", new_callable=WrappingCallMock)
@patch("app.services.career_service.calculate_skill_gap")
@patch("app.services.career_service.calculate_match_score")
async def test_recommend_coerces_non_numeric_months_to_none(
    mock_score, mock_gap, mock_parse, mock_build_prompt,
    service, mock_ai_client, sample_request,
):
    """
    `estimated_transition_months` of an unexpected type (None, str, list)
    must round-trip as None — not raise and not silently keep garbage.
    """
    mock_build_prompt.return_value = "p"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "recommendations": [
            {
                "role": "X", "industry": "Tech", "reasoning": "r",
                "required_skills": ["Python"],
                "estimated_transition_months": None,  # not int, not bool → None
            }
        ]
    }
    mock_gap.return_value = {"missing_skills": []}
    mock_score.return_value = 0.8

    result = await service.recommend(sample_request)
    assert result.total == 1
    assert result.recommendations[0].estimated_transition_months is None


@pytest.mark.asyncio
@patch("app.services.career_service.build_career_recommend_prompt")
@patch("app.services.career_service.call_ai_and_parse", new_callable=WrappingCallMock)
@patch("app.services.career_service.calculate_skill_gap")
@patch("app.services.career_service.calculate_match_score")
async def test_recommend_rejects_bool_as_transition_months(
    mock_score, mock_gap, mock_parse, mock_build_prompt,
    service, mock_ai_client, sample_request,
):
    """
    bool is an int subclass; `True`/`False` for `estimated_transition_months`
    is rejected explicitly (otherwise schema coercion would silently keep
    them as 1/0).
    """
    mock_build_prompt.return_value = "p"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "recommendations": [
            {
                "role": "X", "industry": "Tech", "reasoning": "r",
                "required_skills": ["Python"],
                "estimated_transition_months": True,  # bool → must coerce to None
            }
        ]
    }
    mock_gap.return_value = {"missing_skills": []}
    mock_score.return_value = 0.8

    result = await service.recommend(sample_request)
    assert result.recommendations[0].estimated_transition_months is None
