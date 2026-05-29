from app.utils.roadmap_utils import assemble_roadmap

# ── helpers ───────────────────────────────────────────────

def make_milestone(week=1, focus="ML basics", skills=None,
                   resources=None, deliverable="Build a model"):
    return {
        "week"        : week,
        "focus"       : focus,
        "skills"      : skills or ["scikit-learn"],
        "resources"   : resources or ["Hands-On ML by Géron"],
        "deliverable" : deliverable
    }


# ── basic structure ───────────────────────────────────────

def test_assemble_multiple_milestones():
    milestones = [make_milestone(week=i) for i in range(1, 5)]
    result = assemble_roadmap(milestones, timeline_weeks=4)
    assert len(result) == 4

def test_assemble_empty_milestones():
    result = assemble_roadmap([], timeline_weeks=4)
    assert result == []


# ── week numbering ────────────────────────────────────────

def test_assemble_week_numbers_are_sequential():
    milestones = [make_milestone(week=i) for i in range(1, 5)]
    result = assemble_roadmap(milestones, timeline_weeks=4)
    weeks = [m["week"] for m in result]
    assert weeks == list(range(1, len(result) + 1))

def test_assemble_week_numbers_overrides_input_week():
    milestones = [
        make_milestone(week=99),
        make_milestone(week=50),
        make_milestone(week=1)
    ]
    result = assemble_roadmap(milestones, timeline_weeks=4)
    assert result[0]["week"] == 1
    assert result[1]["week"] == 2
    assert result[2]["week"] == 3


# ── timeline enforcement ──────────────────────────────────

def test_assemble_truncates_to_timeline_weeks():
    milestones = [make_milestone(week=i) for i in range(1, 13)]
    result = assemble_roadmap(milestones, timeline_weeks=4)
    assert len(result) == 4

def test_assemble_handles_fewer_milestones_than_timeline():
    milestones = [make_milestone(week=i) for i in range(1, 3)]
    result = assemble_roadmap(milestones, timeline_weeks=8)
    assert len(result) == 2

def test_assemble_exact_timeline_match():
    milestones = [make_milestone(week=i) for i in range(1, 9)]
    result = assemble_roadmap(milestones, timeline_weeks=8)
    assert len(result) == 8


# ── field preservation ────────────────────────────────────

def test_assemble_preserves_focus():
    milestones = [make_milestone(focus="Statistics foundations")]
    result = assemble_roadmap(milestones, timeline_weeks=4)
    assert result[0]["focus"] == "Statistics foundations"

def test_assemble_preserves_skills():
    milestones = [make_milestone(skills=["scikit-learn", "Statistics"])]
    result = assemble_roadmap(milestones, timeline_weeks=4)
    assert result[0]["skills"] == ["scikit-learn", "Statistics"]

def test_assemble_preserves_resources():
    milestones = [make_milestone(resources=["Hands-On ML", "fast.ai"])]
    result = assemble_roadmap(milestones, timeline_weeks=4)
    assert result[0]["resources"] == ["Hands-On ML", "fast.ai"]

def test_assemble_preserves_deliverable():
    milestones = [make_milestone(deliverable="Train a classifier on Iris dataset")]
    result = assemble_roadmap(milestones, timeline_weeks=4)
    assert result[0]["deliverable"] == "Train a classifier on Iris dataset"

# ── missing fields fallback ───────────────────────────────

def test_assemble_missing_focus_defaults_to_empty():
    milestone = {"skills": ["Python"], "resources": [], "deliverable": "Do something"}
    result = assemble_roadmap([milestone], timeline_weeks=4)
    assert result[0]["focus"] == ""

def test_assemble_missing_skills_defaults_to_empty_list():
    milestone = {"focus": "Python basics", "resources": [], "deliverable": "Do something"}
    result = assemble_roadmap([milestone], timeline_weeks=4)
    assert result[0]["skills"] == []

def test_assemble_missing_resources_defaults_to_empty_list():
    milestone = {"focus": "Python basics", "skills": ["Python"], "deliverable": "Do something"}
    result = assemble_roadmap([milestone], timeline_weeks=4)
    assert result[0]["resources"] == []

def test_assemble_missing_deliverable_defaults_to_empty():
    milestone = {"focus": "Python basics", "skills": ["Python"], "resources": []}
    result = assemble_roadmap([milestone], timeline_weeks=4)
    assert result[0]["deliverable"] == ""

def test_assemble_completely_empty_milestone():
    result = assemble_roadmap([{}], timeline_weeks=4)
    milestone = result[0]
    assert milestone["week"]        == 1
    assert milestone["focus"]       == ""
    assert milestone["skills"]      == []
    assert milestone["resources"]   == []
    assert milestone["deliverable"] == ""

