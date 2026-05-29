"""
Career recommendation service implementation.

This module orchestrates building LLM prompts, calling the AI client,
parsing the unstructured response, enriching the suggestions with computed
skill metrics (gaps and match scores), and ranking the final recommendations.
"""
# pylint: disable=too-few-public-methods
from app.ai.base import BaseAIClient
from app.schemas.career import (
    CareerRecommendRequest,
    CareerRecommendResponse,
    CareerSuggestion
)
from app.utils.llm_call import call_ai_and_parse, raise_if_validation_error
from app.utils.logger import logger
from app.utils.prompt_utils import build_career_recommend_prompt
from app.utils.skill_utils import calculate_match_score, calculate_skill_gap

# Fields that must be present and non-empty for a recommendation item to be kept.
_REQUIRED_STRING_FIELDS = ("role", "industry", "reasoning")


def _validate_recommendation(item: object) -> tuple[bool, list[str]]:
    """Return (is_valid, missing_or_invalid_fields) for a raw AI recommendation.

    An item is valid iff it is a dict with non-empty string `role`, `industry`,
    `reasoning`, and a non-empty list of strings for `required_skills`.
    """
    if not isinstance(item, dict):
        return False, ["<not-a-dict>"]

    bad: list[str] = []
    for field in _REQUIRED_STRING_FIELDS:
        value = item.get(field)
        if not isinstance(value, str) or not value.strip():
            bad.append(field)

    required_skills = item.get("required_skills")
    if not isinstance(required_skills, list) or not required_skills:
        bad.append("required_skills")
    elif not all(isinstance(s, str) and s.strip() for s in required_skills):
        bad.append("required_skills")

    return (not bad), bad


def _coerce_transition_months(value: object) -> int | None:
    """Return a non-negative int or None if the AI omitted/garbled the value."""
    if isinstance(value, bool):  # bool is an int subclass; reject it.
        return None
    if isinstance(value, int) and value >= 0:
        return value
    return None


class CareerRecommendService:
    """
    Service for generating and enriching career recommendations.

    Attributes:
        ai: Client interface for interacting with the AI model.
    """
    def __init__(self, ai_client: BaseAIClient):
        """Initialize the career recommendation service.

        Args:
            ai_client: The configured AI provider client implementation.
        """
        self.ai = ai_client

    async def recommend(
        self, request: CareerRecommendRequest, include_meta: bool = False
    ) -> CareerRecommendResponse:
        """Analyze current user skills and generate ranked career recommendations.

        Args:
            request: The recommendation payload containing current skills.
            include_meta: When True, attach the LLM call's model + token meta
                to the response.

        Returns:
            A CareerRecommendResponse containing sorted recommendations, total count,
            and baseline validation lists.
        """
        logger.info(
            "Career recommend: role=%s skills=%d interests=%d",
            request.current_role, len(request.skills), len(request.interests)
        )

        prompt = build_career_recommend_prompt(request)
        data, meta = await call_ai_and_parse(self.ai, prompt)
        raise_if_validation_error(data)

        raw_recommendations = data.get("recommendations", [])
        if not isinstance(raw_recommendations, list):
            # Malformed: AI returned a non-list under "recommendations". Treat as empty
            # but make the failure visible — distinct from "AI returned an empty list".
            logger.warning(
                "Career recommend: 'recommendations' was %s, expected list — dropping payload",
                type(raw_recommendations).__name__
            )
            raw_recommendations = []

        enriched: list[CareerSuggestion] = []
        dropped = 0
        for item in raw_recommendations:
            is_valid, bad_fields = _validate_recommendation(item)
            if not is_valid:
                dropped += 1
                logger.warning(
                    "Career recommend: dropping incomplete suggestion, bad fields=%s",
                    bad_fields
                )
                continue

            required = item["required_skills"]
            gap = calculate_skill_gap(request.skills, required)
            score = calculate_match_score(request.skills, required)

            enriched.append(CareerSuggestion(
                role=item["role"],
                industry=item["industry"],
                reasoning=item["reasoning"],
                required_skills=required,
                missing_skills=gap["missing_skills"],
                match_score=score,
                estimated_transition_months=_coerce_transition_months(
                    item.get("estimated_transition_months")
                )
            ))

        enriched.sort(key=lambda x: x.match_score, reverse=True)

        logger.info(
            "Career recommend: returning %d suggestions (dropped %d)",
            len(enriched), dropped
        )

        return CareerRecommendResponse(
            recommendations=enriched,
            total=len(enriched),
            based_on_skills=request.skills,
            llm_meta=meta if include_meta else None,
        )
