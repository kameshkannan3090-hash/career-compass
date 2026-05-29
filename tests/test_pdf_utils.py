"""
Unit tests for app.utils.pdf_utils.extract_text_from_pdf.

PdfReader is mocked at the import boundary so the tests don't need real PDF
fixtures — we're verifying our concat / truncation / empty-text logic, not
pypdf's parser.
"""
from unittest.mock import MagicMock, patch

import pytest

from app.utils.pdf_utils import extract_text_from_pdf


def _fake_reader(pages_text: list[str]):
    """Build a MagicMock that quacks like a pypdf PdfReader."""
    reader = MagicMock()
    reader.pages = [
        MagicMock(extract_text=MagicMock(return_value=t)) for t in pages_text
    ]
    return reader


def test_extract_concatenates_pages_separated_by_blank_lines():
    with patch(
        "app.utils.pdf_utils.PdfReader",
        return_value=_fake_reader(["Page 1 content", "Page 2 content"]),
    ):
        out = extract_text_from_pdf(b"<pdf bytes>")
    assert out == "Page 1 content\n\nPage 2 content"


def test_extract_strips_trailing_whitespace_per_page():
    with patch(
        "app.utils.pdf_utils.PdfReader",
        return_value=_fake_reader(["  spaced  \n", "  more  "]),
    ):
        out = extract_text_from_pdf(b"<pdf>")
    # Inner whitespace preserved; overall .strip() removes outer.
    assert out.startswith("spaced")
    assert out.endswith("more")


def test_extract_returns_empty_pages_handled_as_empty_string():
    """pypdf can return None for image-only pages — our code coerces to ''."""
    reader = MagicMock()
    reader.pages = [
        MagicMock(extract_text=MagicMock(return_value=None)),
        MagicMock(extract_text=MagicMock(return_value="real text here")),
    ]
    with patch("app.utils.pdf_utils.PdfReader", return_value=reader):
        out = extract_text_from_pdf(b"<pdf>")
    assert out == "real text here"  # leading None-page collapses to ""


def test_extract_raises_when_all_pages_empty():
    """A PDF with no extractable text (scanned image) must raise ValueError."""
    with patch(
        "app.utils.pdf_utils.PdfReader",
        return_value=_fake_reader(["", "", ""]),
    ), pytest.raises(ValueError, match="no extractable text"):
        extract_text_from_pdf(b"<pdf>")


def test_extract_truncates_when_text_exceeds_max_chars():
    long_text = "x" * 30_000
    with patch(
        "app.utils.pdf_utils.PdfReader",
        return_value=_fake_reader([long_text]),
    ):
        out = extract_text_from_pdf(b"<pdf>", max_chars=5_000)
    assert len(out) == 5_000
    assert out == "x" * 5_000


def test_extract_does_not_truncate_when_under_limit():
    with patch(
        "app.utils.pdf_utils.PdfReader",
        return_value=_fake_reader(["short text"]),
    ):
        out = extract_text_from_pdf(b"<pdf>", max_chars=1_000)
    assert out == "short text"