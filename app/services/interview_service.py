"""
Service layer for orchestrating AI-driven mock interview evaluations.

Builds a prompt from the user's answer, calls the AI provider, parses the
returned scoring matrix, and computes an overall score + verdict.
"""
# pylint: disable=too-few-public-methods
from app.ai.base import BaseAIClient
from app.schemas.interview import (
    InterviewRequest,
    InterviewResponse,
    ScoreDimension
)
from app.utils.llm_call import call_ai_and_parse, raise_if_validation_error
from app.utils.logger import logger
from app.utils.prompt_utils import build_interview_prompt

# Verdict thresholds on the 0..10 overall_score scale.
STRONG_THRESHOLD = 8
ACCEPTABLE_THRESHOLD = 5

# Fields a score_breakdown item must carry (non-empty) to be kept.
_REQUIRED_DIMENSION_FIELDS = ("dimension", "feedback")


def _coerce_score(value: object) -> int | None:
    """Coerce an AI-returned score to a clamped 0..10 int, or None if unusable."""
    if isinstance(value, bool):  # bool is a subclass of int; reject it explicitly.
        return None
    if isinstance(value, int):
        return max(0, min(10, value))
    if isinstance(value, float):
        return max(0, min(10, int(round(value))))
    return None


def _coerce_str_list(value: object, name: str) -> list:
    """Return value if it's a list; otherwise log and return []."""
    if isinstance(value, list):
        return value
    logger.warning(
        "Interview: %r was %s, expected list — using []", name, type(value).__name__
    )
    return []


def _coerce_str(value: object, name: str) -> str:
    """Return value if it's a string; otherwise log and return ''."""
    if isinstance(value, str):
        return value
    if value is not None:
        logger.warning(
            "Interview: %r was %s, expected str — using ''", name, type(value).__name__
        )
    return ""


def _validate_dimension(item: object) -> tuple[bool, list[str]]:
    """Return (is_valid, bad_fields) for an AI-returned score_breakdown item."""
    if not isinstance(item, dict):
        return False, ["<not-a-dict>"]
    bad: list[str] = []
    for field in _REQUIRED_DIMENSION_FIELDS:
        value = item.get(field)
        if not isinstance(value, str) or not value.strip():
            bad.append(field)
    return (not bad), bad


def _derive_verdict(score: int) -> str:
    """Map a 0..10 overall score to a user-facing verdict."""
    if score >= STRONG_THRESHOLD:
        return "strong"
    if score >= ACCEPTABLE_THRESHOLD:
        return "acceptable"
    return "needs work"


class InterviewService:
    """
    Service responsible for orchestrating AI evaluations of interview answers
    and transforming raw responses into structured scoring + verdicts.
    """
    def __init__(self, ai_client: BaseAIClient):
        """Initialize the service with a configured AI client."""
        self.ai = ai_client

    async def evaluate(
        self, request: InterviewRequest, include_meta: bool = False
    ) -> InterviewResponse:
        """
        Build the prompt, call the AI, parse the scoring matrix, then compute
        an overall score and verdict.
        """
        logger.info(
            "Interview: role=%s difficulty=%s answer_chars=%d",
            request.role, request.difficulty, len(request.user_answer),
        )

        # 1. Build prompt and call AI.
        prompt = build_interview_prompt(request)
        data, meta = await call_ai_and_parse(self.ai, prompt)
        raise_if_validation_error(data)

        # 2. Parse score breakdown — drop items with bad fields or bad scores.
        score_breakdown: list[ScoreDimension] = []
        dropped = 0
        for item in _coerce_str_list(data.get("score_breakdown", []), "score_breakdown"):
            is_valid, bad_fields = _validate_dimension(item)
            if not is_valid:
                dropped += 1
                logger.warning(
                    "Interview: dropping malformed score dimension, bad fields=%s",
                    bad_fields
                )
                continue
            score = _coerce_score(item.get("score"))
            if score is None:
                dropped += 1
                logger.warning(
                    "Interview: dropping dimension %r with non-numeric score %r",
                    item.get("dimension"), item.get("score")
                )
                continue
            score_breakdown.append(ScoreDimension(
                dimension=item["dimension"],
                score=score,
                feedback=item["feedback"],
            ))

        # 3. Derive overall score: average of breakdown if present, else AI's overall.
        if score_breakdown:
            overall_score = round(
                sum(d.score for d in score_breakdown) / len(score_breakdown)
            )
        else:
            overall_score = _coerce_score(data.get("overall_score", 0)) or 0
            logger.info(
                "Interview: no score_breakdown — falling back to overall_score=%d",
                overall_score
            )

        verdict = _derive_verdict(overall_score)
        logger.info(
            "Interview: overall=%d verdict=%s dimensions=%d dropped=%d",
            overall_score, verdict, len(score_breakdown), dropped,
        )

        return InterviewResponse(
            role=request.role,
            question=request.question,
            difficulty=request.difficulty,
            overall_score=overall_score,
            score_breakdown=score_breakdown,
            strengths=_coerce_str_list(data.get("strengths", []), "strengths"),
            improvements=_coerce_str_list(data.get("improvements", []), "improvements"),
            model_answer=_coerce_str(data.get("model_answer", ""), "model_answer"),
            follow_up_questions=_coerce_str_list(
                data.get("follow_up_questions", []), "follow_up_questions"
            ),
            verdict=verdict,
            llm_meta=meta if include_meta else None,
        )
