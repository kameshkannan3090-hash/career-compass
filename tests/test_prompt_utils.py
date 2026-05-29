"""
Unit tests for the LLM prompt builders in app/utils/prompt_utils.py.

Each builder is verified by checking that the load-bearing inputs (role,
skills, target, difficulty, etc.) are actually interpolated into the output
string. Tautological assertions (isinstance str, len > 0, "JSON" in prompt)
are intentionally omitted — they cannot fail unless the function is deleted
outright, at which point every other test in this file would also fail.
"""
from app.schemas.career import CareerRecommendRequest
from app.schemas.interview import InterviewRequest
from app.schemas.roadmap import RoadmapRequest
from app.schemas.skill_gap import SkillGapRequest
from app.utils.prompt_utils import (
    build_career_recommend_prompt,
    build_interview_prompt,
    build_roadmap_prompt,
    build_skill_gap_prompt,
)


# ── helpers ───────────────────────────────────────────────

def make_career_request(**kwargs):
    defaults = {
        "current_role"         : "Junior Data Analyst",
        "skills"               : ["Python", "SQL", "Tableau"],
        "years_experience"     : 2,
        "interests"            : ["machine learning", "product strategy"],
        "preferred_industries" : ["fintech", "healthtech"],
        "experience_level"     : "junior"
    }
    return CareerRecommendRequest(**{**defaults, **kwargs})


def make_skill_gap_request(**kwargs):
    defaults = {
        "current_skills"   : ["Python", "SQL"],
        "target_role"      : "Machine Learning Engineer",
        "experience_level" : "mid"
    }
    return SkillGapRequest(**{**defaults, **kwargs})


def make_roadmap_request(**kwargs):
    defaults = {
        "skill_gaps"     : ["scikit-learn", "Statistics", "Spark"],
        "target_role"    : "Machine Learning Engineer",
        "timeline_weeks" : 8
    }
    return RoadmapRequest(**{**defaults, **kwargs})


def make_interview_request(**kwargs):
    defaults = {
        "role"        : "Machine Learning Engineer",
        "question"    : "How would you handle class imbalance in a dataset?",
        "user_answer" : "I would use SMOTE or adjust class weights.",
        "difficulty"  : "medium"
    }
    return InterviewRequest(**{**defaults, **kwargs})


# ── build_career_recommend_prompt ─────────────────────────

def test_career_prompt_contains_current_role():
    prompt = build_career_recommend_prompt(make_career_request())
    assert "Junior Data Analyst" in prompt


def test_career_prompt_contains_all_skills():
    request = make_career_request(skills=["Python", "SQL", "Tableau"])
    prompt = build_career_recommend_prompt(request)
    assert "Python"  in prompt
    assert "SQL"     in prompt
    assert "Tableau" in prompt


def test_career_prompt_contains_years_experience():
    prompt = build_career_recommend_prompt(make_career_request(years_experience=5))
    assert "5" in prompt


def test_career_prompt_contains_experience_level():
    # `senior` needs >= 3 years per the cross-field validator; bump
    # years_experience so the request is constructible without redoing the
    # validator semantics in the test.
    prompt = build_career_recommend_prompt(
        make_career_request(experience_level="senior", years_experience=6)
    )
    assert "senior" in prompt


def test_career_prompt_contains_interests():
    request = make_career_request(interests=["machine learning", "product strategy"])
    prompt = build_career_recommend_prompt(request)
    assert "machine learning" in prompt
    assert "product strategy" in prompt


def test_career_prompt_contains_preferred_industries():
    request = make_career_request(preferred_industries=["fintech", "healthtech"])
    prompt = build_career_recommend_prompt(request)
    assert "fintech"    in prompt
    assert "healthtech" in prompt


def test_career_prompt_no_industries_shows_fallback():
    request = make_career_request(preferred_industries=None)
    prompt = build_career_recommend_prompt(request)
    assert "any industry" in prompt


# ── build_skill_gap_prompt ────────────────────────────────

def test_skill_gap_prompt_contains_current_skills():
    request = make_skill_gap_request(current_skills=["Python", "SQL"])
    prompt = build_skill_gap_prompt(request)
    assert "Python" in prompt
    assert "SQL"    in prompt


def test_skill_gap_prompt_contains_target_role():
    prompt = build_skill_gap_prompt(make_skill_gap_request())
    assert "Machine Learning Engineer" in prompt


def test_skill_gap_prompt_contains_experience_level():
    prompt = build_skill_gap_prompt(make_skill_gap_request(experience_level="senior"))
    assert "senior" in prompt


def test_skill_gap_prompt_includes_priority_levels():
    prompt = build_skill_gap_prompt(make_skill_gap_request())
    assert "critical"     in prompt
    assert "important"    in prompt
    assert "nice-to-have" in prompt


def test_skill_gap_prompt_requests_next_step():
    prompt = build_skill_gap_prompt(make_skill_gap_request())
    assert "next_step" in prompt


def test_skill_gap_prompt_requests_summary():
    prompt = build_skill_gap_prompt(make_skill_gap_request())
    assert "summary" in prompt


def test_skill_gap_prompt_multiple_skills_all_included():
    skills = ["Python", "SQL", "Tableau", "Excel", "Spark"]
    request = make_skill_gap_request(current_skills=skills)
    prompt = build_skill_gap_prompt(request)
    for skill in skills:
        assert skill in prompt


# ── build_roadmap_prompt ──────────────────────────────────

def test_roadmap_prompt_contains_target_role():
    prompt = build_roadmap_prompt(make_roadmap_request())
    assert "Machine Learning Engineer" in prompt


def test_roadmap_prompt_contains_all_skill_gaps():
    request = make_roadmap_request(skill_gaps=["scikit-learn", "Statistics", "Spark"])
    prompt = build_roadmap_prompt(request)
    assert "scikit-learn" in prompt
    assert "Statistics"   in prompt
    assert "Spark"        in prompt


def test_roadmap_prompt_timeline_reflected_correctly():
    prompt_4  = build_roadmap_prompt(make_roadmap_request(timeline_weeks=4))
    prompt_24 = build_roadmap_prompt(make_roadmap_request(timeline_weeks=24))
    assert "4"  in prompt_4
    assert "24" in prompt_24


def test_roadmap_prompt_requests_milestones():
    prompt = build_roadmap_prompt(make_roadmap_request())
    assert "milestones" in prompt


def test_roadmap_prompt_requests_deliverable():
    prompt = build_roadmap_prompt(make_roadmap_request())
    assert "deliverable" in prompt


def test_roadmap_prompt_requests_resources():
    prompt = build_roadmap_prompt(make_roadmap_request())
    assert "resources" in prompt


def test_roadmap_prompt_requests_tips():
    prompt = build_roadmap_prompt(make_roadmap_request())
    assert "tips" in prompt


# ── build_interview_prompt ────────────────────────────────

def test_interview_prompt_contains_role():
    prompt = build_interview_prompt(make_interview_request())
    assert "Machine Learning Engineer" in prompt


def test_interview_prompt_contains_question():
    prompt = build_interview_prompt(make_interview_request())
    assert "How would you handle class imbalance" in prompt


def test_interview_prompt_contains_user_answer():
    prompt = build_interview_prompt(make_interview_request())
    assert "SMOTE" in prompt


def test_interview_prompt_contains_difficulty():
    prompt = build_interview_prompt(make_interview_request(difficulty="hard"))
    assert "hard" in prompt


def test_interview_prompt_requests_score_breakdown():
    prompt = build_interview_prompt(make_interview_request())
    assert "score_breakdown" in prompt


def test_interview_prompt_requests_model_answer():
    prompt = build_interview_prompt(make_interview_request())
    assert "model_answer" in prompt


def test_interview_prompt_requests_follow_up_questions():
    prompt = build_interview_prompt(make_interview_request())
    assert "follow_up_questions" in prompt


def test_interview_prompt_requests_strengths_and_improvements():
    prompt = build_interview_prompt(make_interview_request())
    assert "strengths"    in prompt
    assert "improvements" in prompt


def test_interview_prompt_difficulty_affects_output():
    easy_prompt = build_interview_prompt(make_interview_request(difficulty="easy"))
    hard_prompt = build_interview_prompt(make_interview_request(difficulty="hard"))
    assert easy_prompt != hard_prompt