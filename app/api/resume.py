"""
API router for the resume analysis endpoint.

Accepts a multipart PDF upload, hands the bytes to ResumeAnalyzerService,
and returns the structured AI feedback as JSON.
"""
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from app.dependencies import get_ai_client
from app.schemas.resume import ResumeResponse
from app.services.resume_service import ResumeAnalyzerService
from app.utils.logger import logger


router = APIRouter()

# Hard cap on accepted upload size. Generous for resumes but bounded so a
# malicious client can't exhaust memory by sending a 1 GB "PDF".
_MAX_PDF_BYTES = 5 * 1024 * 1024


@router.post("/analyze", response_model=ResumeResponse)
async def analyze_resume(
    file: UploadFile = File(..., description="Resume PDF (max 5 MB)."),
    include_meta: bool = Query(
        False, description="Include LLM model + token meta in the response."
    ),
    ai_client=Depends(get_ai_client),
):
    """
    Analyze an uploaded PDF resume and return structured AI feedback.

    Content-type validation accepts both `application/pdf` and any file whose
    extension is `.pdf`. Empty PDFs, oversized payloads, and image-only
    resumes (no extractable text) all return HTTP 400 with a descriptive
    detail so the client can correct and retry.
    """
    content_type = (file.content_type or "").lower()
    filename = file.filename or "uploaded.pdf"
    if "pdf" not in content_type and not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400, detail="Please upload a PDF file."
        )

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(file_bytes) > _MAX_PDF_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"PDF exceeds maximum size of {_MAX_PDF_BYTES} bytes.",
        )

    try:
        service = ResumeAnalyzerService(ai_client)
        return await service.analyze(file_bytes, filename, include_meta=include_meta)
    except ValueError as e:
        # Raised by extract_text_from_pdf on empty / image-only PDFs.
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        logger.error("Resume analysis failed: %s", str(e))
        raise HTTPException(status_code=500, detail="Resume analysis failed") from e
