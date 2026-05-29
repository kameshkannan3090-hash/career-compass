"""
Unit tests for the RoadmapService orchestration logic.

End-to-end coverage of the /roadmap endpoint lives in
tests/integration/test_roadmap_api.py.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.roadmap_service import RoadmapService
from app.schemas.roadmap import RoadmapRequest, RoadmapResponse, WeeklyMilestone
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
    """A schema-valid RoadmapRequest reused across cases."""
    return RoadmapRequest(
        target_role="Data Engineer",
        timeline_weeks=4,
        skill_gaps=["Apache Spark", "Airflow"],
    )


# ==========================================
# Service Orchestration Tests
# ==========================================

@pytest.mark.asyncio
@patch("app.services.roadmap_service.build_roadmap_prompt")
@patch("app.services.roadmap_service.call_ai_and_parse", new_callable=WrappingCallMock)
@patch("app.services.roadmap_service.assemble_roadmap")
async def test_generate_roadmap_success(
    mock_assemble,
    mock_parse,
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """Happy-path pipeline: prompt → AI → parse → assemble → response."""
    mock_build_prompt.return_value = "Generated AI Prompt String"
    mock_ai_client.complete.return_value = '{"raw_json": "from_ai"}'

    mock_parse.return_value = {
        "summary": "This is a great roadmap.",
        "tips": ["Practice daily", "Build projects"],
        "milestones": [{"focus": "Spark Basics"}],
    }
    mock_assemble.return_value = [
        {
            "week": 1,
            "focus": "Spark Basics",
            "skills": ["Spark Core", "PySpark"],
            "resources": ["Official Spark Quick Start"],
            "deliverable": "Build a simple ETL word count script",
        }
    ]

    service = RoadmapService(ai_client=mock_ai_client)
    response = await service.generate(sample_request)

    mock_build_prompt.assert_called_once_with(sample_request)
    mock_parse.assert_called_once_with(mock_ai_client, "Generated AI Prompt String")

    assert isinstance(response, RoadmapResponse)
    assert response.target_role == "Data Engineer"
    assert response.timeline_weeks == 4
    assert response.total_skills == 2
    assert response.summary == "This is a great roadmap."
    assert response.tips == ["Practice daily", "Build projects"]
    assert len(response.milestones) == 1
    assert isinstance(response.milestones[0], WeeklyMilestone)
    assert response.milestones[0].week == 1
    assert response.milestones[0].focus == "Spark Basics"
    assert "PySpark" in response.milestones[0].skills


@pytest.mark.asyncio
@patch("app.services.roadmap_service.build_roadmap_prompt")
async def test_generate_roadmap_propagates_ai_exception(
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """AI-layer exceptions must bubble up to the caller."""
    mock_build_prompt.return_value = "Prompt"
    mock_ai_client.complete.side_effect = RuntimeError("Gemini token limit exceeded")

    service = RoadmapService(ai_client=mock_ai_client)
    with pytest.raises(RuntimeError, match="Gemini token limit exceeded"):
        await service.generate(sample_request)


@pytest.mark.asyncio
@patch("app.services.roadmap_service.build_roadmap_prompt")
@patch("app.services.roadmap_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_generate_roadmap_handles_missing_keys_gracefully(
    mock_parse,
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """Absent 'summary', 'tips', 'milestones' keys fall back to safe defaults."""
    mock_build_prompt.return_value = "Prompt"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {}

    service = RoadmapService(ai_client=mock_ai_client)
    response = await service.generate(sample_request)

    assert response.summary == ""
    assert response.tips == []
    assert response.milestones == []
    assert response.total_skills == 2


@pytest.mark.asyncio
@patch("app.services.roadmap_service.build_roadmap_prompt")
@patch("app.services.roadmap_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_generate_roadmap_handles_malformed_payload(
    mock_parse,
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """Non-list milestones/tips and non-dict milestone entries must not crash."""
    mock_build_prompt.return_value = "P"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "milestones": [
            "garbage-string",  # non-dict, must be skipped
            {"focus": "Week 1", "skills": ["S"], "resources": [], "deliverable": "d"},
        ],
        "tips": "Be consistent",  # non-list, must degrade to []
    }

    service = RoadmapService(ai_client=mock_ai_client)
    response = await service.generate(sample_request)

    # Non-dict was filtered before assemble_roadmap; one valid milestone survives.
    assert len(response.milestones) == 1
    assert response.milestones[0].week == 1
    assert response.milestones[0].focus == "Week 1"
    assert response.tips == []


@pytest.mark.asyncio
@patch("app.services.roadmap_service.build_roadmap_prompt")
@patch("app.services.roadmap_service.call_ai_and_parse", new_callable=WrappingCallMock)
async def test_generate_roadmap_non_list_milestones(
    mock_parse,
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """A non-list 'milestones' value from the AI degrades to an empty milestone list."""
    mock_build_prompt.return_value = "P"
    mock_ai_client.complete.return_value = "{}"
    mock_parse.return_value = {
        "milestones": "week1: spark; week2: airflow",  # string, not list
        "tips": ["tip"],
    }

    service = RoadmapService(ai_client=mock_ai_client)
    response = await service.generate(sample_request)

    assert response.milestones == []
    assert response.tips == ["tip"]


@pytest.mark.asyncio
@patch("app.services.roadmap_service.build_roadmap_prompt")
async def test_generate_roadmap_real_parse_end_to_end(
    mock_build_prompt,
    mock_ai_client,
    sample_request,
):
    """Service wiring against real parse_json_response and real assemble_roadmap."""
    mock_build_prompt.return_value = "P"
    mock_ai_client.complete.return_value = """
    {
        "summary": "4-week Spark+Airflow path",
        "tips": ["Pair theory with hands-on labs"],
        "milestones": [
            {
                "focus": "Spark Core",
                "skills": ["RDD", "DataFrame"],
                "resources": ["spark.apache.org/docs/latest"],
                "deliverable": "Word count ETL"
            },
            {
                "focus": "Airflow DAGs",
                "skills": ["Operators", "Sensors"],
                "resources": ["airflow.apache.org/docs"],
                "deliverable": "Scheduled ETL DAG"
            }
        ]
    }
    """

    service = RoadmapService(ai_client=mock_ai_client)
    response = await service.generate(sample_request)

    assert response.target_role == "Data Engineer"
    assert response.timeline_weeks == 4
    assert response.total_skills == 2
    assert response.summary == "4-week Spark+Airflow path"
    assert response.tips == ["Pair theory with hands-on labs"]
    assert len(response.milestones) == 2
    # assemble_roadmap assigns week numbers in order.
    assert response.milestones[0].week == 1
    assert response.milestones[0].focus == "Spark Core"
    assert response.milestones[1].week == 2
    assert response.milestones[1].focus == "Airflow DAGs"
