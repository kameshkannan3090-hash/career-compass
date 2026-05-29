import pytest
from app.utils.skill_utils import calculate_skill_gap, calculate_match_score

# ==========================================
# Tests for calculate_skill_gap
# ==========================================

def test_skill_gap_basic_match():
    """Test standard case with some overlapping, missing, and extra skills."""
    current = ["Python", " SQL ", "Docker"]
    required = ["python", "AWS", "SQL"]
    
    expected = {
        "matched_skills": ["python", "sql"],
        "missing_skills": ["aws"],
        "extra_skills": ["docker"]
    }
    
    assert calculate_skill_gap(current, required) == expected

def test_skill_gap_case_and_whitespace_insensitivity():
    """Ensure that casing and leading/trailing spaces are normalized properly."""
    current = ["  Java  ", "c++"]
    required = ["java", "C++"]
    
    expected = {
        "matched_skills": ["c++", "java"],
        "missing_skills": [],
        "extra_skills": []
    }
    assert calculate_skill_gap(current, required) == expected

def test_skill_gap_perfect_match():
    """All current skills match required — no missing, no extra."""
    assert calculate_skill_gap(["Python", "SQL"], ["sql", "python"]) == {
        "matched_skills": ["python", "sql"],
        "missing_skills": [],
        "extra_skills": [],
    }


def test_skill_gap_zero_overlap():
    """Disjoint skill sets — every skill is either missing or extra."""
    assert calculate_skill_gap(["Java", "C++"], ["Python", "SQL"]) == {
        "matched_skills": [],
        "missing_skills": ["python", "sql"],
        "extra_skills": ["c++", "java"],
    }


def test_skill_gap_empty_inputs():
    """Verify behavior when one or both lists are empty."""
    # Both empty
    assert calculate_skill_gap([], []) == {
        "matched_skills": [], "missing_skills": [], "extra_skills": []
    }
    # Empty current — everything is missing
    assert calculate_skill_gap([], ["Python"]) == {
        "matched_skills": [], "missing_skills": ["python"], "extra_skills": []
    }
    # Empty required — everything is extra
    assert calculate_skill_gap(["Python"], []) == {
        "matched_skills": [], "missing_skills": [], "extra_skills": ["python"]
    }


# ==========================================
# Tests for calculate_match_score
# ==========================================

def test_match_score_no_required_skills():
    """Should return 1.0 if required_skills is empty to avoid ZeroDivisionError."""
    assert calculate_match_score(["python"], []) == 1.0

def test_match_score_unweighted():
    """Test unweighted scoring logic."""
    current = ["Python", "SQL", "Git"]
    required = ["Python", "SQL", "AWS", "Docker"]  # 2 matched out of 4

    assert calculate_match_score(current, required) == 0.50


def test_match_score_unweighted_precision_rounding():
    """2 out of 3 → 0.6666… must round to 0.67."""
    assert calculate_match_score(["Python", "SQL"], ["Python", "SQL", "Docker"]) == 0.67


def test_match_score_unweighted_normalisation():
    """Case + whitespace differences must not affect the score."""
    current = ["  PyThOn  ", "sql"]
    required = ["python", "  SQL  ", "Docker"]  # 2 out of 3 after normalisation
    assert calculate_match_score(current, required) == 0.67

@pytest.mark.parametrize("current, required, weights, expected_score", [
    # Case 1: All matched skills have high weights
    (
        ["Python", "SQL"], 
        ["Python", "SQL", "HTML"], 
        {"python": 2.0, "sql": 2.0, "html": 0.5}, 
        0.89  # 4.0 / 4.5
    ),
    # Case 2: Matched skills have low weights
    (
        ["HTML"], 
        ["Python", "SQL", "HTML"], 
        {"python": 2.0, "sql": 2.0, "html": 0.5}, 
        0.11  # 0.5 / 4.5
    ),
    # Case 3: Missing weights default to 1.0
    (
        ["Python"], 
        ["Python", "SQL"], 
        {"python": 1.5}, # sql defaults to 1.0
        0.60  # 1.5 / 2.5
    )
])
def test_match_score_weighted(current, required, weights, expected_score):
    """Test weighted scoring logic with various scenarios using parameterization."""
    assert calculate_match_score(current, required, weights) == expected_score