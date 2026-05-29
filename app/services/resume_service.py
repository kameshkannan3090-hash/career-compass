"""
Service layer for resume analysis.

Orchestrates PDF text extraction, prompt building, LLM call, and parses the
returned structured feedback into a ResumeResponse. PDF parsing lives in
`app.utils.pdf_utils`; the LLM call + JSON parse lives in
`app.utils.llm_call.call_ai_and_parse`.
"""
# pylint: disable=too-few-public-methods
from app.ai.base import BaseAIClient
from app.schemas.resume import ResumeResponse
from app.utils.llm_call import call_ai_and_parse, raise_if_validation_error
from app.utils.logger import logger
from app.utils.parse_utils import extract_list_field
from app.utils.pdf_utils import DEFAULT_MAX_CHARS, extract_text_from_pdf
from app.utils.prompt_utils import build_resume_prompt


class ResumeAnalyzerService:
    """
    Service responsible for turning an uploaded PDF resume into structured AI
    feedback: summary, strengths, improvements, missing keywords, action steps.
    """

    def __init__(self, ai_client: BaseAIClient, max_chars: int = DEFAULT_MAX_CHARS):
        self.ai = ai_client
        self.max_chars = max_chars

    async def analyze(
        self,
        file_bytes: bytes,
        file_name: str,
        include_meta: bool = False,
    ) -> ResumeResponse:
        """
        Extract text from the PDF and ask the AI for structured feedback.

        Raises:
            ValueError: PDF has no extractable text (scanned image, encrypted).
                The route maps this to HTTP 400.
        """
        logger.info(
            "Resume analyze: file=%s bytes=%d", file_name, len(file_bytes)
        )
        resume_text = extract_text_from_pdf(file_bytes, max_chars=self.max_chars)
        prompt = build_resume_prompt(resume_text, file_name)
        data, meta = await call_ai_and_parse(self.ai, prompt)
        raise_if_validation_error(data)

        return ResumeResponse(
            summary=str(data.get("summary", "")),
            strengths=extract_list_field(data, "strengths"),
            improvements=extract_list_field(data, "improvements"),
            missing_keywords=extract_list_field(data, "missing_keywords"),
            action_steps=extract_list_field(data, "action_steps"),
            llm_meta=meta if include_meta else None,
        )
