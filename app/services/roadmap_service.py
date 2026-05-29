"""
Service layer for orchestrating learning and career roadmap generation.

Builds a prompt from the user's skill gaps + target role, calls the AI
provider, then normalizes the returned milestones into the requested weekly
timeline via assemble_roadmap.
"""
# pylint: disable=too-few-public-methods
from app.ai.base import BaseAIClient
from app.schemas.roadmap import RoadmapRequest, RoadmapResponse, WeeklyMilestone
from app.utils.llm_call import call_ai_and_parse, raise_if_validation_error
from app.utils.logger import logger
from app.utils.prompt_utils import build_roadmap_prompt
from app.utils.parse_utils import parse_json_response
from app.utils.report_writer import maybe_save_and_stamp, save_roadmap_html
from app.utils.roadmap_utils import assemble_roadmap


def _coerce_list(value: object, name: str) -> list:
    """Return value if it's a list; otherwise log and return []."""
    if isinstance(value, list):
        return value
    logger.warning(
        "Roadmap: %r was %s, expected list — using []", name, type(value).__name__
    )
    return []


class RoadmapService:
    """
    Service responsible for managing business logic, interacting with AI clients,
    and transforming raw model outputs into structured learning roadmaps.
    """
    def __init__(self, ai_client: BaseAIClient):
        """Initialize the service with a configured AI client."""
        self.ai = ai_client

    async def generate(
        self,
        request: RoadmapRequest,
        include_meta: bool = False,
        save_html: bool = False,
    ) -> RoadmapResponse:
        """
        Generate a complete, validated weekly roadmap for the requested
        skill gaps and timeline.

        When `save_html` is set, also render the response as HTML and write
        it to the reports/ directory; the path is stamped on the response.
        Write failures are logged, not raised — the JSON is the contract.
        """
        logger.info(
            "Roadmap: role=%s timeline_weeks=%d skill_gaps=%d",
            request.target_role, request.timeline_weeks, len(request.skill_gaps),
        )

        # 1. Build prompt and call AI.
        prompt = build_roadmap_prompt(request)
        data, meta = await call_ai_and_parse(self.ai, prompt)
        raise_if_validation_error(data)
        response = self._build_response(data, meta, request, include_meta)
        maybe_save_and_stamp(response, save_html, save_roadmap_html, "Roadmap")
        return response

    def _build_response(self, data, meta, request, include_meta):
        """
        Apply the milestone normalization + tips coercion used by both
        generate() and generate_stream(), and assemble the final RoadmapResponse.
        """
        raw_milestones_list = _coerce_list(data.get("milestones", []), "milestones")
        raw_milestones = [m for m in raw_milestones_list if isinstance(m, dict)]
        dropped = len(raw_milestones_list) - len(raw_milestones)
        if dropped:
            logger.warning("Roadmap: dropped %d non-dict milestone entries", dropped)
        milestones = assemble_roadmap(raw_milestones, request.timeline_weeks)
        tips = _coerce_list(data.get("tips", []), "tips")
        logger.info(
            "Roadmap: returning %d milestones (timeline_weeks=%d, dropped=%d)",
            len(milestones), request.timeline_weeks, dropped,
        )
        return RoadmapResponse(
            target_role=request.target_role,
            timeline_weeks=request.timeline_weeks,
            total_skills=len(request.skill_gaps),
            milestones=[WeeklyMilestone(**m) for m in milestones],
            summary=str(data.get("summary", "")),
            tips=tips,
            llm_meta=meta if include_meta else None,
        )

    async def generate_stream(
        self,
        request: RoadmapRequest,
        include_meta: bool = False,
        save_html: bool = False,
    ):
        """
        Stream the LLM's tokens, then yield a final structured RoadmapResponse.

        Yields dicts of shape {"event": <name>, "data": <payload>}. Events:
          - "token":  {"text": "<incremental delta>"}
          - "result": full RoadmapResponse as a dict (with llm_meta if requested,
                     and html_report_path populated if save_html was set)
        Token accumulation, parsing, validation, and milestone normalization
        happen *after* the stream completes — the final post-processed object
        is sent as a single "result" event.
        """
        logger.info(
            "Roadmap stream: role=%s timeline_weeks=%d skill_gaps=%d",
            request.target_role, request.timeline_weeks, len(request.skill_gaps),
        )

        prompt = build_roadmap_prompt(request)

        parts: list[str] = []
        last_meta = None
        async for chunk in self.ai.stream(prompt):
            if chunk.text:
                parts.append(chunk.text)
                yield {"event": "token", "data": {"text": chunk.text}}
            if chunk.meta is not None:
                last_meta = chunk.meta

        if last_meta is not None:
            logger.info(
                "LLM stream done: model=%s prompt_tokens=%d completion_tokens=%d total_tokens=%d",
                last_meta.model, last_meta.prompt_tokens,
                last_meta.completion_tokens, last_meta.total_tokens,
            )

        raw = "".join(parts)
        data = parse_json_response(raw) or {}
        raise_if_validation_error(data)
        response = self._build_response(data, last_meta, request, include_meta)
        maybe_save_and_stamp(response, save_html, save_roadmap_html, "Roadmap")
        yield {"event": "result", "data": response.model_dump()}
