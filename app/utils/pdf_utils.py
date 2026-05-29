"""
PDF text extraction helper used by the resume analysis service.

Kept as a pure function so the service layer doesn't import `pypdf` directly,
and so tests can mock `PdfReader` at this boundary instead of in the service.
"""
from io import BytesIO

from pypdf import PdfReader

from app.utils.logger import logger


DEFAULT_MAX_CHARS = 24_000


def extract_text_from_pdf(file_bytes: bytes, max_chars: int = DEFAULT_MAX_CHARS) -> str:
    """
    Concatenate text from every page of a PDF and truncate to `max_chars`.

    Args:
        file_bytes: raw PDF bytes (e.g. from `UploadFile.read()`).
        max_chars: hard cap so the resulting prompt stays under the LLM
            context window. Truncation is logged when it actually applies.

    Returns:
        Trimmed UTF-8 text, with pages separated by blank lines.

    Raises:
        ValueError: the PDF parsed successfully but contained no extractable
            text. Common cause: scanned-image-only PDFs that need OCR.
    """
    reader = PdfReader(BytesIO(file_bytes))
    pages = [(page.extract_text() or "") for page in reader.pages]
    text = "\n\n".join(pages).strip()

    if not text:
        raise ValueError(
            "PDF contains no extractable text. "
            "Scanned-image PDFs require OCR before they can be analyzed."
        )

    if len(text) > max_chars:
        logger.info(
            "Resume: truncating extracted text from %d to %d chars",
            len(text), max_chars,
        )
        text = text[:max_chars]
    return text
