"""
API endpoints for handling interview evaluations.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from app.schemas.interview import InterviewRequest, InterviewResponse
from app.services.interview_service import InterviewService
from app.dependencies import get_ai_client

router = APIRouter()

@router.post("/", response_model=InterviewResponse)
async def interview_feedback(
    request: InterviewRequest,
    include_meta: bool = Query(
        False, description="Include LLM model + token meta in the response."
    ),
    ai_client=Depends(get_ai_client),
):
    """
    Evaluate interview responses using the AI service.
    """
    try:
        service = InterviewService(ai_client)
        return await service.evaluate(request, include_meta=include_meta)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail="Interview evaluation failed") from e
