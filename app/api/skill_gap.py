"""
API endpoints for analyzing skill gaps.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from app.schemas.skill_gap import SkillGapRequest, SkillGapResponse
from app.services.skill_gap_service import SkillGapService
from app.dependencies import get_ai_client

router = APIRouter()

@router.post("/", response_model=SkillGapResponse)
async def analyze_skill_gap(
    request: SkillGapRequest,
    include_meta: bool = Query(
        False, description="Include LLM model + token meta in the response."
    ),
    ai_client=Depends(get_ai_client),
):
    """
    Handles the request to analyze skill gaps using the AI service.
    """
    try:
        service = SkillGapService(ai_client)
        return await service.analyze(request, include_meta=include_meta)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail="Skill gap analysis failed") from e
