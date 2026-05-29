"""
Unit tests for the tightened Pydantic validators on CareerRecommendRequest.
"""
import pytest
from pydantic import ValidationError

from app.schemas.career import CareerRecommendRequest


def _base() -> dict:
    return {
        "current_role": "Junior Data Analyst",
        "skills": ["Python", "SQL", "Tableau"],
        "years_experience": 2,
        "interests": ["machine learning"],
        "preferred_industries": ["fintech"],
        "experience_level": "junior",
    }


def test_request_accepts_well_formed_input():
    req = CareerRecommendRequest(**_base())
    assert req.skills == ["Python", "SQL", "Tableau"]
    assert req.current_role == "Junior Data Analyst"


def test_request_strips_whitespace_around_role_and_items():
    req = CareerRecommendRequest(
        **(_base() | {
            "current_role": "  Junior Data Analyst  ",
            "skills": ["  Python  ", "SQL"],
            "interests": ["\tmachine learning\n"],
            "preferred_industries": ["  fintech  "],
        })
    )
    assert req.current_role == "Junior Data Analyst"
    assert req.skills == ["Python", "SQL"]
    assert req.interests == ["machine learning"]
    assert req.preferred_industries == ["fintech"]


def test_request_rejects_whitespace_only_skill():
    with pytest.raises(ValidationError, match="empty or whitespace-only"):
        CareerRecommendRequest(**(_base() | {"skills": ["Python", "  "]}))


def test_request_rejects_over_length_skill():
    with pytest.raises(ValidationError, match="80 characters"):
        CareerRecommendRequest(**(_base() | {"skills": ["x" * 200]}))


def test_request_rejects_punctuation_only_current_role():
    with pytest.raises(ValidationError, match="alphabetic"):
        CareerRecommendRequest(**(_base() | {"current_role": "!!!"}))


def test_request_rejects_current_role_appearing_in_skills():
    payload = _base() | {
        "current_role": "Data Analyst",
        "skills": ["Python", "Data Analyst"],
    }
    with pytest.raises(ValidationError, match="appears in skills"):
        CareerRecommendRequest(**payload)


def test_request_rejects_senior_with_zero_years():
    payload = _base() | {
        "experience_level": "senior",
        "years_experience": 0,
    }
    with pytest.raises(
        ValidationError, match="'senior' is incompatible with 0 year"
    ):
        CareerRecommendRequest(**payload)


def test_request_rejects_junior_with_twenty_years():
    payload = _base() | {
        "experience_level": "junior",
        "years_experience": 20,
    }
    with pytest.raises(
        ValidationError, match="'junior' is incompatible with 20 year"
    ):
        CareerRecommendRequest(**payload)


def test_request_allows_none_preferred_industries():
    req = CareerRecommendRequest(**(_base() | {"preferred_industries": None}))
    assert req.preferred_industries is None


def test_request_rejects_empty_string_in_industries():
    with pytest.raises(ValidationError):
        CareerRecommendRequest(**(_base() | {"preferred_industries": [""]}))