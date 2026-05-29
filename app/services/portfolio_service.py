"""
Service layer for portfolio recommendation generation.

Orchestrates the prompt build, LLM call (via call_ai_and_parse), validation
of each project entry, and the optional HTML report write. Mirrors the
RoadmapService pattern: a single service-level flag, `save_html`, drives
the side effect; the JSON contract is the primary deliverable and a flaky
disk cannot fail the request.
"""
# pylint: disable=too-few-public-methods
from app.ai.base import BaseAIClient
from app.schemas.portfolio import (
    PortfolioProject,
    PortfolioRequest,
    PortfolioResponse,
)
from app.utils.llm_call import call_ai_and_parse, raise_if_validation_error
from app.utils.logger import logger
from app.utils.parse_utils import extract_list_field
from app.utils.prompt_utils import build_portfolio_prompt
from app.utils.report_writer import maybe_save_and_stamp, save_portfolio_html


_VALID_DIFFICULTIES = ("beginner", "intermediate", "advanced")
_DEFAULT_DIFFICULTY = "intermediate"


def _coerce_list(value: object, name: str) -> list:
    """Return value if it's a list; otherwise log and return []."""
    if isinstance(value, list):
        return value
    logger.warning(
        "Portfolio: %r was %s, expected list — using []",
        name, type(value).__name__,
    )
    return []


def _coerce_difficulty(value: object) -> str:
    """
    Coerce an AI-returned difficulty to one of the allowed Literal values.

    PortfolioProject.difficulty is a closed enum; an unexpected string from
    the LLM would otherwise raise ValidationError and lose the whole project.
    """
    if isinstance(value, str) and value.lower().strip() in _VALID_DIFFICULTIES:
        return value.lower().strip()
    logger.warning(
        "Portfolio: unknown difficulty %r, coercing to %s",
        value, _DEFAULT_DIFFICULTY,
    )
    return _DEFAULT_DIFFICULTY


def _build_project(item: object) -> PortfolioProject | None:
    """Validate one raw project dict; return None to drop the entry."""
    if not isinstance(item, dict):
        return None
    title = str(item.get("title", "")).strip()
    description = str(item.get("description", "")).strip()
    if not title or not description:
        return None
    return PortfolioProject(
        title=title,
        description=description,
        difficulty=_coerce_difficulty(item.get("difficulty")),
        estimated_time=str(item.get("estimated_time", "Not specified")),
        technologies=extract_list_field(item, "technologies"),
        skills_showcased=extract_list_field(item, "skills_showcased"),
        why_valuable=str(item.get("why_valuable", "")),
        resources=extract_list_field(item, "resources"),
    )


class PortfolioService:
    """
    Service responsible for building a personalized portfolio recommendation
    payload from the user's profile and career goal.
    """

    def __init__(self, ai_client: BaseAIClient):
        self.ai = ai_client

    async def generate(
        self,
        request: PortfolioRequest,
        include_meta: bool = False,
        save_html: bool = False,
    ) -> PortfolioResponse:
        """
        Build the prompt, call the AI, validate projects, and optionally
        write the HTML report to disk. Returns the structured response.
        """
        logger.info(
            "Portfolio: name=%s goal=%s skills=%d",
            request.name, request.goal, len(request.skills),
        )

        prompt = build_portfolio_prompt(request)
        data, meta = await call_ai_and_parse(self.ai, prompt)
        raise_if_validation_error(data)

        raw_projects = _coerce_list(data.get("projects", []), "projects")
        projects: list[PortfolioProject] = []
        dropped = 0
        for item in raw_projects:
            built = _build_project(item)
            if built is None:
                dropped += 1
                continue
            projects.append(built)

        if dropped:
            logger.warning(
                "Portfolio: dropped %d invalid project entries", dropped
            )

        response = PortfolioResponse(
            name=request.name,
            goal=request.goal,
            projects=projects,
            portfolio_tips=extract_list_field(data, "portfolio_tips"),
            github_best_practices=extract_list_field(data, "github_best_practices"),
            llm_meta=meta if include_meta else None,
        )
        maybe_save_and_stamp(response, save_html, save_portfolio_html, "Portfolio")
        return response
