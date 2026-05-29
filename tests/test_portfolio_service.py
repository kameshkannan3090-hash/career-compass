"""
Unit tests for PortfolioService.

Patches `call_ai_and_parse` at the service module via WrappingCallMock so
tests can set `mock_call.return_value = {...}` and the dict gets wrapped
into the (data, meta) tuple shape automatically.
"""
from unittest.mock import MagicMock, patch

import pytest

from app.schemas.portfolio import PortfolioRequest, PortfolioResponse
from app.services.portfolio_service import (
    PortfolioService,
    _build_project,
    _coerce_difficulty,
)
from tests.conftest import WrappingAIMock, WrappingCallMock


@pytest.fixture
def mock_ai_client():
    client = MagicMock()
    client.complete = WrappingAIMock()
    return client


@pytest.fixture
def service(mock_ai_client):  # pylint: disable=redefined-outer-name
    return PortfolioService(ai_client=mock_ai_client)


@pytest.fixture
def sample_request():
    return PortfolioRequest(
        name="Jane Doe",
        education="B.S. Computer Science",
        skills=["Python", "SQL", "Pandas"],
        interests=["machine learning"],
        experience=2,
        location="Remote",
        goal="Machine Learning Engineer",
    )


# ─── _coerce_difficulty ────────────────────────────────────────────────────

def test_coerce_difficulty_accepts_valid_lowercase():
    assert _coerce_difficulty("beginner") == "beginner"
    assert _coerce_difficulty("intermediate") == "intermediate"
    assert _coerce_difficulty("advanced") == "advanced"


def test_coerce_difficulty_lowercases_and_trims():
    """AI often returns 'Beginner' or '  Advanced  ' — accept and normalize."""
    assert _coerce_difficulty("Beginner") == "beginner"
    assert _coerce_difficulty("  ADVANCED  ") == "advanced"


def test_coerce_difficulty_falls_back_to_intermediate_for_unknown():
    assert _coerce_difficulty("expert") == "intermediate"
    assert _coerce_difficulty(None) == "intermediate"
    assert _coerce_difficulty(7) == "intermediate"


# ─── _build_project ────────────────────────────────────────────────────────

def test_build_project_drops_non_dict():
    assert _build_project("not a dict") is None
    assert _build_project(["a", "b"]) is None


def test_build_project_drops_when_title_or_description_missing():
    assert _build_project({"title": "x", "description": "  "}) is None
    assert _build_project({"title": "", "description": "y"}) is None


def test_build_project_fills_defaults_for_missing_optional_fields():
    project = _build_project({"title": "Build X", "description": "A thing"})
    assert project is not None
    assert project.estimated_time == "Not specified"
    assert project.technologies == []
    assert project.skills_showcased == []
    assert project.resources == []
    assert project.why_valuable == ""
    assert project.difficulty == "intermediate"  # default fallback


# ─── PortfolioService.generate ─────────────────────────────────────────────

@pytest.mark.asyncio
@patch("app.services.portfolio_service.build_portfolio_prompt")
@patch(
    "app.services.portfolio_service.call_ai_and_parse",
    new_callable=WrappingCallMock,
)
async def test_generate_happy_path(
    mock_call, mock_build_prompt, service, mock_ai_client, sample_request,
):
    mock_build_prompt.return_value = "PROMPT"
    mock_call.return_value = {
        "projects": [
            {
                "title": "Iris classifier",
                "description": "Train sklearn model on Iris dataset.",
                "difficulty": "beginner",
                "estimated_time": "1-2 weeks",
                "technologies": ["Python", "scikit-learn"],
                "skills_showcased": ["Classification", "Evaluation"],
                "why_valuable": "Foundational ML workflow",
                "resources": ["scikit-learn docs"],
            },
            {
                "title": "Image captioner",
                "description": "End-to-end vision+text pipeline.",
                "difficulty": "Advanced",  # AI capitalization variant
                "estimated_time": "6-8 weeks",
                "technologies": ["PyTorch", "Transformers"],
                "skills_showcased": ["Multimodal"],
                "why_valuable": "Shows production-style ML",
                "resources": ["Hugging Face course"],
            },
        ],
        "portfolio_tips": ["Document each project's metrics"],
        "github_best_practices": ["Pin dependencies", "Add CI"],
    }

    response = await service.generate(sample_request)

    mock_build_prompt.assert_called_once_with(sample_request)
    mock_call.assert_called_once_with(mock_ai_client, "PROMPT")

    assert isinstance(response, PortfolioResponse)
    assert response.name == "Jane Doe"
    assert response.goal == "Machine Learning Engineer"
    assert len(response.projects) == 2
    assert response.projects[0].difficulty == "beginner"
    # Coerced from "Advanced" → "advanced".
    assert response.projects[1].difficulty == "advanced"
    assert response.portfolio_tips == ["Document each project's metrics"]
    assert response.github_best_practices == ["Pin dependencies", "Add CI"]
    assert response.llm_meta is None
    assert response.html_report_path is None


@pytest.mark.asyncio
@patch("app.services.portfolio_service.build_portfolio_prompt")
@patch(
    "app.services.portfolio_service.call_ai_and_parse",
    new_callable=WrappingCallMock,
)
async def test_generate_drops_invalid_projects(
    mock_call, mock_build_prompt, service, sample_request,
):
    """Non-dict items and items missing title/description are dropped."""
    mock_build_prompt.return_value = "P"
    mock_call.return_value = {
        "projects": [
            "garbage-string",
            {"title": "", "description": "no title"},
            {"title": "Valid project", "description": "real content"},
            {"description": "no title field"},
        ],
        "portfolio_tips": [],
        "github_best_practices": [],
    }

    response = await service.generate(sample_request)
    assert len(response.projects) == 1
    assert response.projects[0].title == "Valid project"


@pytest.mark.asyncio
@patch("app.services.portfolio_service.build_portfolio_prompt")
@patch(
    "app.services.portfolio_service.call_ai_and_parse",
    new_callable=WrappingCallMock,
)
async def test_generate_handles_non_list_projects_field(
    mock_call, mock_build_prompt, service, sample_request,
):
    """`projects` as a non-list (string) degrades to [] with a warning."""
    mock_build_prompt.return_value = "P"
    mock_call.return_value = {
        "projects": "this is not a list",
        "portfolio_tips": [],
        "github_best_practices": [],
    }

    response = await service.generate(sample_request)
    assert response.projects == []


@pytest.mark.asyncio
@patch("app.services.portfolio_service.build_portfolio_prompt")
@patch(
    "app.services.portfolio_service.call_ai_and_parse",
    new_callable=WrappingCallMock,
)
async def test_generate_include_meta_attaches_llm_meta(
    mock_call, mock_build_prompt, service, sample_request,
):
    mock_build_prompt.return_value = "P"
    mock_call.return_value = {
        "projects": [
            {"title": "x", "description": "y"},
        ],
        "portfolio_tips": [],
        "github_best_practices": [],
    }

    response = await service.generate(sample_request, include_meta=True)
    assert response.llm_meta is not None
    assert response.llm_meta.model == "fake-model"


@pytest.mark.asyncio
async def test_generate_propagates_ai_runtime_error(mock_ai_client, sample_request):
    """AI-layer exceptions should bubble for the route to convert to 500."""
    mock_ai_client.complete.side_effect = RuntimeError("provider exploded")
    service_obj = PortfolioService(ai_client=mock_ai_client)

    with pytest.raises(RuntimeError, match="provider exploded"):
        await service_obj.generate(sample_request)


@pytest.mark.asyncio
@patch("app.services.portfolio_service.build_portfolio_prompt")
@patch(
    "app.services.portfolio_service.call_ai_and_parse",
    new_callable=WrappingCallMock,
)
async def test_generate_save_html_writes_file_and_sets_path(
    mock_call, mock_build_prompt, service, sample_request,
    tmp_path, monkeypatch,
):
    """save_html=True triggers a disk write and stamps the path on the response."""
    monkeypatch.setattr(
        "app.utils.report_writer.DEFAULT_REPORTS_DIR", tmp_path
    )
    mock_build_prompt.return_value = "P"
    mock_call.return_value = {
        "projects": [
            {"title": "p1", "description": "d1"},
        ],
        "portfolio_tips": ["t1"],
        "github_best_practices": ["g1"],
    }

    response = await service.generate(sample_request, save_html=True)

    assert response.html_report_path is not None
    saved = tmp_path / response.html_report_path.rsplit("/", 1)[-1]
    assert saved.exists()
    assert "Jane Doe" in saved.read_text("utf-8")


@pytest.mark.asyncio
@patch("app.services.portfolio_service.build_portfolio_prompt")
@patch(
    "app.services.portfolio_service.call_ai_and_parse",
    new_callable=WrappingCallMock,
)
async def test_generate_save_html_io_failure_does_not_raise(
    mock_call, mock_build_prompt, service, sample_request,
    tmp_path, monkeypatch,
):
    """A flaky disk must not fail the request; html_report_path stays None."""
    blocker = tmp_path / "blocker"
    blocker.write_text("x")  # file blocking the directory creation
    monkeypatch.setattr(
        "app.utils.report_writer.DEFAULT_REPORTS_DIR", blocker
    )
    mock_build_prompt.return_value = "P"
    mock_call.return_value = {
        "projects": [{"title": "p", "description": "d"}],
        "portfolio_tips": [],
        "github_best_practices": [],
    }

    response = await service.generate(sample_request, save_html=True)
    assert response.html_report_path is None