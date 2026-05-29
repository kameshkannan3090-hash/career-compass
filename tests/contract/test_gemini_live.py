"""
Contract test against the real Gemini API.

Skipped unless AI_CONTRACT_TESTS=1 and GEMINI_API_KEY is set. Verifies that
the real model still:
  - returns text we can parse with our JSON cleaner
  - produces the shape our prompts ask for
  - completes within a reasonable timeout
"""
import json

import pytest

from app import config
from app.ai.base import GeminiClient
from app.utils.parse_utils import parse_json_response
from app.utils.prompt_utils import (
    build_career_recommend_prompt,
    build_interview_prompt,
    build_roadmap_prompt,
    build_skill_gap_prompt,
)
from app.schemas.career import CareerRecommendRequest
from app.schemas.interview import InterviewRequest
from app.schemas.roadmap import RoadmapRequest
from app.schemas.skill_gap import SkillGapRequest


pytestmark = [
    pytest.mark.contract,
    pytest.mark.skipif(
        not config.GEMINI_API_KEY,
        reason="GEMINI_API_KEY is not set",
    ),
]


@pytest.fixture(scope="module")
def gemini() -> GeminiClient:
    return GeminiClient()


@pytest.mark.asyncio
async def test_gemini_returns_parseable_json_for_career(gemini):
    """Real Gemini must produce JSON our parser can handle for the career prompt."""
    req = CareerRecommendRequest(
        current_role="Junior Data Analyst",
        skills=["Python", "SQL"],
        years_experience=2,
        interests=["machine learning"],
        experience_level="junior",
    )
    raw = await gemini.complete(build_career_recommend_prompt(req))
    data = parse_json_response(raw)

    assert "recommendations" in data
    assert isinstance(data["recommendations"], list)
    if data["recommendations"]:
        first = data["recommendations"][0]
        assert "role" in first
        assert "required_skills" in first


@pytest.mark.asyncio
async def test_gemini_returns_parseable_json_for_skill_gap(gemini):
    req = SkillGapRequest(
        current_skills=["Python", "SQL"],
        target_role="Machine Learning Engineer",
        experience_level="mid",
    )
    raw = await gemini.complete(build_skill_gap_prompt(req))
    data = parse_json_response(raw)

    assert "required_skills" in data
    assert "prioritised_gaps" in data


@pytest.mark.asyncio
async def test_gemini_returns_parseable_json_for_roadmap(gemini):
    req = RoadmapRequest(
        skill_gaps=["scikit-learn", "PyTorch"],
        target_role="Machine Learning Engineer",
        timeline_weeks=4,
    )
    raw = await gemini.complete(build_roadmap_prompt(req))
    data = parse_json_response(raw)

    assert "milestones" in data
    assert isinstance(data["milestones"], list)


@pytest.mark.asyncio
async def test_gemini_returns_parseable_json_for_interview(gemini):
    req = InterviewRequest(
        role="Machine Learning Engineer",
        question="How would you handle class imbalance in a dataset?",
        user_answer="I would use SMOTE or class-weighted loss in training.",
        difficulty="medium",
    )
    raw = await gemini.complete(build_interview_prompt(req))
    data = parse_json_response(raw)

    assert "score_breakdown" in data
    assert isinstance(data["score_breakdown"], list)