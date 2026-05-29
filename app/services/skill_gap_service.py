"""
Service layer for orchestrating skill gap analysis processing.
"""
# pylint: disable=too-few-public-methods
from app.ai.base import BaseAIClient
from app.schemas.skill_gap import (
    SkillGapRequest,
    SkillGapResponse,
    SkillPriority
)
from app.utils.llm_call import call_ai_and_parse, raise_if_validation_error
from app.utils.logger import logger
from app.utils.prompt_utils import build_skill_gap_prompt
from app.utils.skill_utils import calculate_skill_gap, calculate_match_score

_VALID_PRIORITIES = ("critical", "important", "nice-to-have")
_DEFAULT_PRIORITY = "important"
_PRIORITY_RANK = {"critical": 0, "important": 1, "nice-to-have": 2}


def _coerce_priority(value: object) -> str:
    """Map an AI-returned priority to one of the allowed Literal values.

    SkillPriority.priority is a closed enum; an unexpected string from the LLM
    would raise ValidationError mid-construction and kill the whole response.
    Coerce unknown values to the default and log a WARNING.
    """
    if isinstance(value, str) and value in _VALID_PRIORITIES:
        return value
    logger.warning(
        "Skill gap: unknown priority %r, coercing to %s", value, _DEFAULT_PRIORITY
    )
    return _DEFAULT_PRIORITY


def _build_prioritised_gaps(
    raw_prioritised: object, missing_skills: list[str]
) -> list[SkillPriority]:
    """
    Filter the AI's prioritised gaps to skills the candidate actually lacks,
    dedup by normalized skill name, coerce priorities, and sort
    critical → important → nice-to-have.

    `calculate_skill_gap` lowercases its outputs, so AI skill names are
    normalized case-insensitively before membership-testing.
    """
    if not isinstance(raw_prioritised, list):
        logger.warning(
            "Skill gap: 'prioritised_gaps' was %s, expected list — using []",
            type(raw_prioritised).__name__,
        )
        raw_prioritised = []

    missing_set = set(missing_skills)
    seen: set[str] = set()
    out: list[SkillPriority] = []
    for item in raw_prioritised:
        if not isinstance(item, dict):
            logger.warning(
                "Skill gap: skipping non-dict prioritised gap entry: %r", item
            )
            continue
        skill_norm = str(item.get("skill", "")).lower().strip()
        if not skill_norm or skill_norm not in missing_set or skill_norm in seen:
            continue
        seen.add(skill_norm)
        out.append(SkillPriority(
            skill=skill_norm,
            priority=_coerce_priority(item.get("priority")),
            reason=str(item.get("reason", "")),
        ))

    out.sort(key=lambda p: _PRIORITY_RANK[p.priority])
    return out


class SkillGapService:
    """
    Service responsible for orchestrating AI evaluations of skill mismatches
    between a candidate profile and a target role.
    """
    def __init__(self, ai_client: BaseAIClient):
        """Initialize the service with a configured AI client."""
        self.ai = ai_client

    async def analyze(
        self, request: SkillGapRequest, include_meta: bool = False
    ) -> SkillGapResponse:
        """
        Build the prompt, call the AI, then deterministically compute
        matched/missing/extra skills and a match score against the AI's
        required-skill list.
        """
        logger.info(
            "Skill gap: role=%s level=%s current_skills=%d",
            request.target_role,
            request.experience_level,
            len(request.current_skills),
        )

        # 1. Build prompt and call AI for the target role's required skills.
        prompt = build_skill_gap_prompt(request)
        data, meta = await call_ai_and_parse(self.ai, prompt)

        # 2. If the LLM flagged the request as semantically invalid (e.g. the
        #    skills are gibberish), surface that as ValueError so the route
        #    can convert it to a 400 with the LLM's user-facing message.
        raise_if_validation_error(data)

        # 2. Deterministic gap analysis against AI-supplied required skills.
        required_skills = data.get("required_skills", [])
        if not isinstance(required_skills, list):
            logger.warning(
                "Skill gap: 'required_skills' was %s, expected list — using []",
                type(required_skills).__name__
            )
            required_skills = []
        gap = calculate_skill_gap(request.current_skills, required_skills)
        score = calculate_match_score(request.current_skills, required_skills)

        # 3. Reduce AI's prioritised_gaps to the candidate's missing skills.
        prioritised_gaps = _build_prioritised_gaps(
            data.get("prioritised_gaps", []), gap["missing_skills"]
        )

        match_percentage = int(round(score * 100))
        logger.info(
            "Skill gap: match=%d%% missing=%d prioritised=%d",
            match_percentage, len(gap["missing_skills"]), len(prioritised_gaps),
        )

        return SkillGapResponse(
            target_role=request.target_role,
            experience_level=request.experience_level,
            matched_skills=gap["matched_skills"],
            missing_skills=gap["missing_skills"],
            extra_skills=gap["extra_skills"],
            match_score=score,
            match_percentage=match_percentage,
            prioritised_gaps=prioritised_gaps,
            summary=data.get("summary", ""),
            next_step=data.get("next_step", ""),
            llm_meta=meta if include_meta else None,
        )
