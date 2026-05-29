"""
API router for portfolio recommendation generation.

Accepts a JSON user profile and returns structured portfolio project ideas.
With `?save_html=true`, also writes a styled HTML report to the local
`reports/` directory (path surfaced as `html_report_path` on the response).
"""
# pylint: disable=duplicate-code
# The service-dispatch + try/except block mirrors api.roadmap by design;
# both endpoints share the same JSON + ?save_html=true contract.
from fastapi import APIRouter, Depends, HTTPException, Query

from app.dependencies import get_ai_client
from app.schemas.portfolio import PortfolioRequest, PortfolioResponse
from app.services.portfolio_service import PortfolioService
from app.utils.logger import logger


router = APIRouter()


@router.post("/", response_model=PortfolioResponse)
async def generate_portfolio(
    request: PortfolioRequest,
    include_meta: bool = Query(
        False, description="Include LLM model + token meta in the response."
    ),
    save_html: bool = Query(
        False,
        description=(
            "When true, also render the portfolio as a standalone HTML file "
            "and write it to the local `reports/` directory. The saved path "
            "is returned on the response as `html_report_path`."
        ),
    ),
    ai_client=Depends(get_ai_client),
):
    """
    Generate tailored portfolio project ideas for the supplied user profile.

    Set `?save_html=true` to also drop a rendered HTML copy into `reports/`
    — useful for sharing the suggestions outside Swagger. File-write
    failures are logged but do NOT fail the request; the JSON is the
    contract.
    """
    try:
        service = PortfolioService(ai_client)
        return await service.generate(
            request, include_meta=include_meta, save_html=save_html
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error("Portfolio generation failed: %s", str(e))
        raise HTTPException(
            status_code=500, detail="Portfolio generation failed"
        ) from e
