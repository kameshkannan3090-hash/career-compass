"""
Utility functions for calculating skill gaps and processing match metrics.
"""
def calculate_skill_gap(
    current_skills: list[str],
    required_skills: list[str]
) -> dict:
    """
    Compares current user skills against required benchmark skills to isolate gaps.
    """
    current  = {s.lower().strip() for s in current_skills}
    required = {s.lower().strip() for s in required_skills}

    return {
        "matched_skills" : sorted(current & required),
        "missing_skills" : sorted(required - current),
        "extra_skills"   : sorted(current - required)
    }

def calculate_match_score(
    current_skills: list[str],
    required_skills: list[str],
    weights: dict[str, float] | None = None
) -> float:
    """
    Computes a mathematical match score or percentage between two skill sets.
    """
    if not required_skills:
        return 1.0

    current  = {s.lower().strip() for s in current_skills}
    required = {s.lower().strip() for s in required_skills}
    matched  = current & required

    if weights:
        score = sum(weights.get(s, 1.0) for s in matched)
        total = sum(weights.get(s, 1.0) for s in required)
        return round(score / total, 2)

    return round(len(matched) / len(required), 2)
