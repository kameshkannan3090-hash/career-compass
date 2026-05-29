"""
Unit tests for the tightened Pydantic validators on RoadmapRequest.
"""
import pytest
from pydantic import ValidationError

from app.schemas.roadmap import RoadmapRequest


def _base() -> dict:
    return {
        "skill_gaps": ["scikit-learn", "Statistics"],
        "target_role": "Machine Learning Engineer",
        "timeline_weeks": 8,
    }


def test_request_accepts_well_formed_input():
    req = RoadmapRequest(**_base())
    assert req.skill_gaps == ["scikit-learn", "Statistics"]


def test_request_strips_whitespace_around_skills_and_role():
    req = RoadmapRequest(**(_base() | {
        "skill_gaps": ["  scikit-learn  "],
        "target_role": "  ML Engineer  ",
    }))
    assert req.skill_gaps == ["scikit-learn"]
    assert req.target_role == "ML Engineer"


def test_request_rejects_whitespace_only_skill_gap():
    with pytest.raises(ValidationError, match="empty or whitespace-only"):
        RoadmapRequest(**(_base() | {"skill_gaps": [" "]}))


def test_request_rejects_over_length_skill_gap():
    with pytest.raises(ValidationError, match="80 characters"):
        RoadmapRequest(**(_base() | {"skill_gaps": ["x" * 200]}))


def test_request_rejects_punctuation_only_target_role():
    with pytest.raises(ValidationError, match="alphabetic"):
        RoadmapRequest(**(_base() | {"target_role": "!!!"}))


def test_request_rejects_target_role_in_skill_gaps():
    payload = _base() | {
        "target_role": "ML Engineer",
        "skill_gaps": ["Stats", "ML Engineer"],
    }
    with pytest.raises(ValidationError, match="appears in skill_gaps"):
        RoadmapRequest(**payload)


def test_request_rejects_timeline_below_min():
    with pytest.raises(ValidationError):
        RoadmapRequest(**(_base() | {"timeline_weeks": 2}))


def test_request_rejects_timeline_above_max():
    with pytest.raises(ValidationError):
        RoadmapRequest(**(_base() | {"timeline_weeks": 100}))