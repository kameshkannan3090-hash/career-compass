"""
Unit tests for the SkillGapService orchestration logic.

End-to-end coverage of the /skill-gap endpoint lives in
tests/integration/test_skill_gap_api.py.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.skill_gap_service import SkillGapService
from app.schemas.skill_gap import SkillGapRequest, SkillGapResponse, SkillPriority
from tests.conftest import WrappingAIMock, WrappingCallMock


# ==========================================
# Fixtures & Setup
# ==========================================

@pytest.fixture
def mock_ai_client():
    """Mocks the BaseAIClient interface dependency."""
    client = MagicMock()
    client.complete = WrappingAIMock()
    return client


@pytest.fixture
def sample_request():
    """A schema-valid SkillGapRequest reused across cases."""
    return SkillGapRequest(
        target_role="DevOps Engineer",
        experience_level="senior",
        current_skills=["Python", "Linux"],
    )


# ==========================================
# Test Suite Cases
# ==========================================

@pytest.mark.asyncio
@patch("app.services.skill_gap_service.calculate_skill_gap")
@patch("app.services.skill_gap_service.calculate_match_score")
@patch("app.services.skill_gap_service.build_skill_gap_prompt")
@patch("app.services.skill_gap_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_analyze_success_and_filtering(
    mock_parse,
    mock_build_prompt,
    mock_match_score,
    mock_skill_gap,
    mock_ai_client,
    sample_request,
):
    """Workflow mapping and conditional filtering of prioritized gaps."""
    mock_build_prompt.return_value = "Mock Prompt For AI"
    mock_ai_client.complete.return_value = '{"raw": "json"}'

    mock_parse.return_value = {
        "required_skills": ["Python", "Linux", "Kubernetes", "AWS"],
        "summary": "Solid foundation, but lacking cloud native infra skills.",
        "next_step": "Learn container orchestration via Kubernetes.",
        "prioritised_gaps": [
            # Realistic capitalized AI output — service must normalize before filtering.
            {"skill": "Kubernetes", "priority": "critical", "reason": "Used daily"},
            {"skill": "AWS", "priority": "important", "reason": "Cloud infra backend"},
            {"skill": "Python", "priority": "nice-to-have", "reason": "Already matches"},
        ],
    }

    mock_skill_gap.return_value = {
        "matched_skills": ["linux", "python"],
        "missing_skills": ["aws", "kubernetes"],
        "extra_skills": [],
    }
    mock_match_score.return_value = 0.50

    service = SkillGapService(ai_client=mock_ai_client)
    response = await service.analyze(sample_request)

    assert mock_skill_gap.call_count == 1
    mock_build_prompt.assert_called_once_with(sample_request)
    mock_parse.assert_called_once_with(mock_ai_client, "Mock Prompt For AI")
    mock_match_score.assert_called_once_with(
        sample_request.current_skills, ["Python", "Linux", "Kubernetes", "AWS"]
    )

    assert isinstance(response, SkillGapResponse)
    assert response.target_role == "DevOps Engineer"
    assert response.experience_level == "senior"
    assert response.match_score == 0.50
    assert response.match_percentage == 50
    assert response.summary == "Solid foundation, but lacking cloud native infra skills."

    # 'Python' is in matched_skills, not missing — must be filtered out.
    assert len(response.prioritised_gaps) == 2
    assert isinstance(response.prioritised_gaps[0], SkillPriority)
    skills_in_gaps = [item.skill for item in response.prioritised_gaps]
    assert "kubernetes" in skills_in_gaps
    assert "aws" in skills_in_gaps
    assert "python" not in skills_in_gaps


@pytest.mark.asyncio
@patch("app.services.skill_gap_service.build_skill_gap_prompt")
async def test_analyze_propagates_downstream_errors(
    mock_build_prompt, mock_ai_client, sample_request
):
    """Backend exceptions from the AI layer must bubble up to the caller."""
    mock_build_prompt.return_value = "Prompt Payload"
    mock_ai_client.complete.side_effect = RuntimeError("Ollama Timeout")

    service = SkillGapService(ai_client=mock_ai_client)

    with pytest.raises(RuntimeError, match="Ollama Timeout"):
        await service.analyze(sample_request)


@pytest.mark.asyncio
@patch("app.services.skill_gap_service.calculate_skill_gap")
@patch("app.services.skill_gap_service.calculate_match_score")
@patch("app.services.skill_gap_service.build_skill_gap_prompt")
@patch("app.services.skill_gap_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_analyze_coerces_invalid_priority(
    mock_parse,
    mock_build_prompt,
    mock_match_score,
    mock_skill_gap,
    mock_ai_client,
    sample_request,
):
    """Invalid priority from the AI is coerced to default so the response still constructs."""
    mock_build_prompt.return_value = "P"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "required_skills": ["Docker"],
        "prioritised_gaps": [
            {"skill": "Docker", "priority": "low", "reason": "Containerization"}
        ],
    }
    mock_skill_gap.return_value = {
        "matched_skills": [], "missing_skills": ["docker"], "extra_skills": []
    }
    mock_match_score.return_value = 0.0

    service = SkillGapService(ai_client=mock_ai_client)
    response = await service.analyze(sample_request)

    assert len(response.prioritised_gaps) == 1
    assert response.prioritised_gaps[0].skill == "docker"
    assert response.prioritised_gaps[0].priority == "important"


@pytest.mark.asyncio
@patch("app.services.skill_gap_service.calculate_skill_gap")
@patch("app.services.skill_gap_service.calculate_match_score")
@patch("app.services.skill_gap_service.build_skill_gap_prompt")
@patch("app.services.skill_gap_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_analyze_handles_malformed_ai_payload(
    mock_parse,
    mock_build_prompt,
    mock_match_score,
    mock_skill_gap,
    mock_ai_client,
    sample_request,
):
    """Non-list required_skills/prioritised_gaps and non-dict entries are tolerated."""
    mock_build_prompt.return_value = "P"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "required_skills": "Python, Docker",  # bad: string instead of list
        "prioritised_gaps": [
            "garbage-string",                  # bad: non-dict, must be skipped
            {"skill": "Docker", "priority": "critical", "reason": "ok"},
        ],
    }
    mock_skill_gap.return_value = {
        "matched_skills": [], "missing_skills": ["docker"], "extra_skills": []
    }
    mock_match_score.return_value = 0.0

    service = SkillGapService(ai_client=mock_ai_client)
    response = await service.analyze(sample_request)

    # The guard replaces the bad string with an empty list before passing it on.
    mock_skill_gap.assert_called_once_with(sample_request.current_skills, [])
    mock_match_score.assert_called_once_with(sample_request.current_skills, [])

    # The non-dict was skipped; only "Docker" survived.
    assert len(response.prioritised_gaps) == 1
    assert response.prioritised_gaps[0].skill == "docker"


@pytest.mark.asyncio
@patch("app.services.skill_gap_service.build_skill_gap_prompt")
@patch("app.services.skill_gap_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_analyze_real_utilities_end_to_end(
    mock_parse,
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """Service wiring against the real skill_utils functions (no util mocks)."""
    mock_build_prompt.return_value = "P"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "required_skills": ["Python", "Docker", "Kubernetes", "AWS"],
        "summary": "ok",
        "next_step": "ok",
        # Out of priority order so the sort step is actually exercised.
        "prioritised_gaps": [
            {"skill": "AWS", "priority": "nice-to-have", "reason": "cloud"},
            {"skill": "Kubernetes", "priority": "critical", "reason": "k8s"},
            {"skill": "Docker", "priority": "important", "reason": "containers"},
            # Duplicate of Kubernetes — must be deduped.
            {"skill": "kubernetes", "priority": "important", "reason": "dup"},
        ],
    }

    service = SkillGapService(ai_client=mock_ai_client)
    response = await service.analyze(sample_request)

    # current=[Python, Linux] vs required=[Python, Docker, Kubernetes, AWS]
    # matched={python}, missing={aws, docker, kubernetes}, extra={linux}, score=1/4=0.25
    assert sorted(response.matched_skills) == ["python"]
    assert sorted(response.missing_skills) == ["aws", "docker", "kubernetes"]
    assert sorted(response.extra_skills) == ["linux"]
    assert response.match_score == 0.25
    assert response.match_percentage == 25

    # All three unique entries are kept (duplicate Kubernetes dropped),
    # sorted critical → important → nice-to-have.
    assert [(p.skill, p.priority) for p in response.prioritised_gaps] == [
        ("kubernetes", "critical"),
        ("docker", "important"),
        ("aws", "nice-to-have"),
    ]


@pytest.mark.asyncio
@patch("app.services.skill_gap_service.build_skill_gap_prompt")
@patch("app.services.skill_gap_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_analyze_handles_non_list_prioritised_gaps(
    mock_parse,
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """
    When the AI emits `prioritised_gaps` as something other than a list, the
    service logs a warning, treats it as [], and still returns a valid
    SkillGapResponse with prioritised_gaps == [].
    """
    mock_build_prompt.return_value = "P"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "required_skills": ["Python", "ML"],
        "prioritised_gaps": "definitely not a list",
        "summary": "ok",
        "next_step": "ok",
    }

    service = SkillGapService(ai_client=mock_ai_client)
    response = await service.analyze(sample_request)

    assert response.prioritised_gaps == []
    # The deterministic gap analysis still ran.
    assert "ml" in response.missing_skills or "python" in response.matched_skills


# ─── LLM-side validation: validation_error pass-through ────────────────────

@pytest.mark.asyncio
@patch("app.services.skill_gap_service.build_skill_gap_prompt")
@patch(
    "app.services.skill_gap_service.call_ai_and_parse",
    new_callable=WrappingCallMock,
)
async def test_analyze_raises_value_error_when_llm_flags_invalid_input(
    mock_call, mock_build_prompt, mock_ai_client, sample_request,
):
    """
    When the LLM returns the `validation_error` contract, the service must
    raise ValueError with the LLM's message — no partial analysis attempted.
    The API layer then converts that to HTTP 400.
    """
    mock_build_prompt.return_value = "P"
    mock_call.return_value = {
        "validation_error": "The provided skills look like gibberish, not real technical skills."
    }

    service = SkillGapService(ai_client=mock_ai_client)
    with pytest.raises(ValueError, match="gibberish"):
        await service.analyze(sample_request)


@pytest.mark.asyncio
@patch("app.services.skill_gap_service.build_skill_gap_prompt")
@patch(
    "app.services.skill_gap_service.call_ai_and_parse",
    new_callable=WrappingCallMock,
)
async def test_analyze_ignores_empty_validation_error_and_proceeds(
    mock_call, mock_build_prompt, mock_ai_client, sample_request,
):
    """Empty `validation_error` must NOT short-circuit a legitimate analysis."""
    mock_build_prompt.return_value = "P"
    mock_call.return_value = {
        "validation_error": "",
        "required_skills": ["Docker"],
        "prioritised_gaps": [
            {"skill": "Docker", "priority": "critical", "reason": "ok"},
        ],
        "summary": "ok",
        "next_step": "ok",
    }
    service = SkillGapService(ai_client=mock_ai_client)
    response = await service.analyze(sample_request)
    assert response.target_role == sample_request.target_role
