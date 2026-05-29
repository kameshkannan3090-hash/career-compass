"""
Unit tests for the tightened Pydantic validators on SkillGapRequest.

Each test verifies a single failure mode (whitespace, length cap, punctuation
only, cross-field collision) or a normalisation behaviour (trimming).
"""
import pytest
from pydantic import ValidationError

from app.schemas.skill_gap import SkillGapRequest


def _base() -> dict:
    """Valid request body used as the starting point for negative tests."""
    return {
        "current_skills": ["Python", "SQL"],
        "target_role": "Machine Learning Engineer",
        "experience_level": "mid",
    }


# ─── current_skills validation ─────────────────────────────────────────────

def test_request_strips_whitespace_around_skills():
    req = SkillGapRequest(
        current_skills=["  Python  ", "\tSQL\n"],
        target_role="ML Engineer",
        experience_level="mid",
    )
    assert req.current_skills == ["Python", "SQL"]


def test_request_rejects_whitespace_only_skill():
    body = _base() | {"current_skills": ["Python", "   "]}
    with pytest.raises(ValidationError, match="empty or whitespace-only"):
        SkillGapRequest(**body)


def test_request_rejects_empty_string_skill():
    body = _base() | {"current_skills": [""]}
    with pytest.raises(ValidationError):
        SkillGapRequest(**body)


def test_request_rejects_over_length_skill():
    body = _base() | {"current_skills": ["x" * 200]}
    with pytest.raises(ValidationError, match="80 characters"):
        SkillGapRequest(**body)


def test_request_rejects_too_many_skills():
    body = _base() | {"current_skills": [f"skill_{i}" for i in range(101)]}
    with pytest.raises(ValidationError):
        SkillGapRequest(**body)


def test_request_rejects_non_string_skill():
    body = _base() | {"current_skills": ["Python", 42]}
    # Pydantic itself converts 42→"42" by default; with our list[str] type
    # it's rejected at the type-coercion layer before our validator runs.
    with pytest.raises(ValidationError):
        SkillGapRequest(**body)


# ─── target_role validation ───────────────────────────────────────────────

def test_request_strips_whitespace_around_target_role():
    req = SkillGapRequest(
        current_skills=["Python"],
        target_role="  Machine Learning Engineer  ",
        experience_level="mid",
    )
    assert req.target_role == "Machine Learning Engineer"


def test_request_rejects_punctuation_only_target_role():
    body = _base() | {"target_role": "!!!"}
    with pytest.raises(
        ValidationError, match="at least one alphabetic character"
    ):
        SkillGapRequest(**body)


def test_request_rejects_too_short_target_role():
    body = _base() | {"target_role": "x"}
    with pytest.raises(ValidationError):
        SkillGapRequest(**body)


def test_request_rejects_over_length_target_role():
    body = _base() | {"target_role": "x" * 200}
    with pytest.raises(ValidationError):
        SkillGapRequest(**body)


# ─── Cross-field validation ────────────────────────────────────────────────

def test_request_rejects_target_role_already_in_skills():
    body = _base() | {
        "current_skills": ["Python", "Machine Learning Engineer"],
        "target_role": "Machine Learning Engineer",
    }
    with pytest.raises(
        ValidationError, match="already appears in current_skills"
    ):
        SkillGapRequest(**body)


def test_request_cross_field_check_is_case_insensitive():
    body = _base() | {
        "current_skills": ["Python", "machine learning engineer"],
        "target_role": "Machine Learning Engineer",
    }
    with pytest.raises(ValidationError):
        SkillGapRequest(**body)


# ─── Happy path still works ───────────────────────────────────────────────

def test_request_accepts_well_formed_input():
    req = SkillGapRequest(**_base())
    assert req.current_skills == ["Python", "SQL"]
    assert req.target_role == "Machine Learning Engineer"
    assert req.experience_level == "mid"