"""
Unit tests for the tightened Pydantic validators on InterviewRequest.

(`test_interview_schemas.py` already exists for the response-side schemas;
this file focuses specifically on the new request-side validators added
during the validation rollout.)
"""
import pytest
from pydantic import ValidationError

from app.schemas.interview import InterviewRequest


def _base() -> dict:
    return {
        "role": "Machine Learning Engineer",
        "question": "How would you handle class imbalance in a dataset?",
        "user_answer": "I would use SMOTE or adjust class weights in the model.",
        "difficulty": "medium",
    }


def test_request_accepts_well_formed_input():
    req = InterviewRequest(**_base())
    assert req.role == "Machine Learning Engineer"
    assert req.difficulty == "medium"


def test_request_strips_role():
    req = InterviewRequest(**(_base() | {"role": "  ML Engineer  "}))
    assert req.role == "ML Engineer"


def test_request_rejects_punctuation_only_role():
    with pytest.raises(ValidationError, match="alphabetic"):
        InterviewRequest(**(_base() | {"role": "!!!"}))


def test_request_rejects_too_thin_question():
    """A short numeric/punctuation-heavy question fails substantive-text check."""
    payload = _base() | {"question": "12345678901"}  # 11 chars, 0 alpha
    with pytest.raises(ValidationError, match="too thin to analyze"):
        InterviewRequest(**payload)


def test_request_rejects_thin_user_answer():
    """'idk because.' is 12 chars but only short alpha; depends on threshold.

    With min_alpha_chars=8 on user_answer, 'idkbecause' (10 alpha) passes;
    'idk' alone (3 alpha) fails. Verify the boundary.
    """
    with pytest.raises(ValidationError):
        # 10 alphas total — but min_length=10 chars and we need >= 8 alphas;
        # use a string that meets min_length but has too few alphas.
        InterviewRequest(**(_base() | {"user_answer": "...!!??!!!?"}))


def test_request_accepts_substantive_short_answer():
    """A real short answer that's still substantive should pass."""
    req = InterviewRequest(
        **(_base() | {"user_answer": "Use SMOTE or class weights."})
    )
    assert "SMOTE" in req.user_answer


def test_request_rejects_over_length_answer():
    with pytest.raises(ValidationError):
        InterviewRequest(**(_base() | {"user_answer": "a" * 9_000}))