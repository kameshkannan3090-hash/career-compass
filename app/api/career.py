"""
API router for career-related guidance endpoints.

This module defines endpoints that accept user profile information and process
recommendations via the CareerRecommendService layer.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from app.schemas.career import CareerRecommendRequest, CareerRecommendResponse
from app.services.career_service import CareerRecommendService
from app.dependencies import get_ai_client
from app.utils.logger import logger

router = APIRouter()

@router.post("/recommend", response_model=CareerRecommendResponse)
async def recommend_careers(
    request: CareerRecommendRequest,
    include_meta: bool = Query(
        False, description="Include LLM model + token meta in the response."
    ),
    ai_client=Depends(get_ai_client),
):
    """
    Generate ranked career path recommendations based on the user's profile.

    Args:
        request: The parsed request body containing role, skills, and experience.
        ai_client: Injected AI client wrapper instance.

    Returns:
        CareerRecommendResponse containing structured recommendations.

    Raises:
        HTTPException: 400 for input value errors, or 500 for unhandled errors.
    """
    try:
        logger.info("Career Recommendation accessed")
        service = CareerRecommendService(ai_client)
        return await service.recommend(request, include_meta=include_meta)
    except ValueError as e:
        logger.error("Career recommendation value error: %s", str(e))
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error("Career recommendation failed: %s", str(e))
        raise HTTPException(status_code=500, detail="Career recommendation failed") from e
