"""
Unit tests for the tightened Pydantic validators on PortfolioRequest.
"""
import pytest
from pydantic import ValidationError

from app.schemas.portfolio import PortfolioRequest


def _base() -> dict:
    return {
        "name": "Jane Doe",
        "education": "B.S. Computer Science",
        "skills": ["Python", "SQL", "Pandas"],
        "interests": ["machine learning"],
        "experience": 2,
        "location": "Remote",
        "goal": "Machine Learning Engineer",
    }


def test_request_accepts_well_formed_input():
    req = PortfolioRequest(**_base())
    assert req.name == "Jane Doe"
    assert req.goal == "Machine Learning Engineer"


def test_request_strips_whitespace_around_name_and_goal():
    req = PortfolioRequest(**(_base() | {
        "name": "  Jane Doe  ",
        "goal": "  ML Engineer  ",
    }))
    assert req.name == "Jane Doe"
    assert req.goal == "ML Engineer"


def test_request_rejects_punctuation_only_name():
    with pytest.raises(ValidationError, match="alphabetic"):
        PortfolioRequest(**(_base() | {"name": "!!!"}))


def test_request_rejects_punctuation_only_goal():
    with pytest.raises(ValidationError, match="alphabetic"):
        PortfolioRequest(**(_base() | {"goal": "$$$"}))


def test_request_rejects_whitespace_only_skill():
    with pytest.raises(ValidationError, match="empty or whitespace-only"):
        PortfolioRequest(**(_base() | {"skills": ["Python", "  "]}))


def test_request_rejects_over_length_skill():
    with pytest.raises(ValidationError, match="80 characters"):
        PortfolioRequest(**(_base() | {"skills": ["x" * 200]}))


def test_request_rejects_goal_in_skills():
    payload = _base() | {
        "goal": "ML Engineer",
        "skills": ["Python", "ML Engineer"],
    }
    with pytest.raises(ValidationError, match="appears in skills"):
        PortfolioRequest(**payload)


def test_request_rejects_negative_experience():
    with pytest.raises(ValidationError):
        PortfolioRequest(**(_base() | {"experience": -1}))


def test_request_rejects_empty_interests_list_item():
    with pytest.raises(ValidationError):
        PortfolioRequest(**(_base() | {"interests": [""]}))