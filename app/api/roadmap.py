"""
API endpoints for handling roadmap generation.
"""
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.schemas.roadmap import RoadmapRequest, RoadmapResponse
from app.services.roadmap_service import RoadmapService
from app.dependencies import get_ai_client
from app.utils.logger import logger

router = APIRouter()

@router.post("/", response_model=RoadmapResponse)
async def generate_roadmap(
    request: RoadmapRequest,
    include_meta: bool = Query(
        False, description="Include LLM model + token meta in the response."
    ),
    save_html: bool = Query(
        False,
        description=(
            "When true, also render the roadmap as a standalone HTML file and "
            "write it to the local `reports/` directory. The saved path is "
            "returned on the response as `html_report_path`."
        ),
    ),
    ai_client=Depends(get_ai_client),
):
    """
    Generate a personalized learning or career roadmap.

    Set `?save_html=true` to also drop a rendered HTML copy of the roadmap
    into the `reports/` directory; the saved path comes back on the JSON
    response. File write failures are logged but do NOT fail the request —
    the JSON result is the contract.
    """
    try:
        service = RoadmapService(ai_client)
        return await service.generate(
            request, include_meta=include_meta, save_html=save_html
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail="Roadmap generation failed") from e


def _sse(event: str, data: dict) -> str:
    """Format a single Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


_SSE_EXAMPLE = (
    "event: token\n"
    'data: {"text": "{\\"milestones\\":["}\n\n'
    "event: token\n"
    'data: {"text": "..."}\n\n'
    "event: result\n"
    'data: {"target_role": "ML Engineer", "timeline_weeks": 6, '
    '"total_skills": 3, "milestones": [...], "summary": "...", '
    '"tips": [...], "llm_meta": null}\n\n'
)


@router.post(
    "/stream",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": (
                "Server-Sent Events stream. Each frame is "
                "`event: <name>\\ndata: <json>\\n\\n`. Event names: "
                "`token` (per-chunk text delta), `result` (final RoadmapResponse), "
                "`error` (failure after streaming began — HTTP status is already 200)."
            ),
            "content": {
                "text/event-stream": {
                    "schema": {"type": "string"},
                    "example": _SSE_EXAMPLE,
                }
            },
        }
    },
)
async def generate_roadmap_stream(
    request: RoadmapRequest,
    include_meta: bool = Query(
        False, description="Include LLM model + token meta in the result event."
    ),
    save_html: bool = Query(
        False,
        description=(
            "When true, after streaming completes, write the rendered HTML to "
            "the local `reports/` directory. The saved path is included on the "
            "`result` event's payload as `html_report_path`."
        ),
    ),
    ai_client=Depends(get_ai_client),
):
    """
    Stream a roadmap as Server-Sent Events.

    Event sequence:
      - `token`  : {"text": "<delta>"}            — emitted per LLM chunk
      - `result` : <RoadmapResponse JSON>         — emitted once after parsing
      - `error`  : {"detail": "...", "code": N}   — emitted instead of result on failure

    Swagger UI cannot render SSE incrementally — to actually see tokens arrive
    as they're generated, use `curl -N` or open `docs/stream_demo.html` in a
    browser.
    """
    service = RoadmapService(ai_client)

    async def event_source():
        try:
            async for event in service.generate_stream(
                request, include_meta=include_meta, save_html=save_html
            ):
                yield _sse(event["event"], event["data"])
        except ValueError as e:
            logger.warning("Roadmap stream value error: %s", str(e))
            yield _sse("error", {"detail": str(e), "code": 400})
        except Exception as e:  # pylint: disable=broad-exception-caught
            logger.error("Roadmap stream failed: %s", str(e))
            yield _sse("error", {"detail": "Roadmap streaming failed", "code": 500})

    return StreamingResponse(event_source(), media_type="text/event-stream")
