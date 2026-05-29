"""
Integration tests for POST /skill-gap/.

Exercises the full FastAPI pipeline (router → service → AI → parse → enrich)
with a fake AI client injected via dependency override.
"""
import json

VALID_REQUEST = {
    "current_skills": ["Python", "SQL"],
    "target_role": "Machine Learning Engineer",
    "experience_level": "mid",
}

MOCK_AI_RESPONSE = json.dumps({
    "required_skills": ["Python", "SQL", "scikit-learn", "PyTorch"],
    "prioritised_gaps": [
        {"skill": "scikit-learn", "priority": "critical",
         "reason": "Core ML library"},
        {"skill": "pytorch", "priority": "important",
         "reason": "Deep learning workflows"},
    ],
    "summary": "Solid analytics base, missing ML-specific tooling.",
    "next_step": "Build a scikit-learn end-to-end pipeline on a Kaggle dataset.",
})


# ── happy path ────────────────────────────────────────────

def test_skill_gap_success(client, fake_ai):
    fake_ai.response = MOCK_AI_RESPONSE
    res = client.post("/skill-gap/", json=VALID_REQUEST)

    assert res.status_code == 200
    body = res.json()
    assert body["target_role"] == "Machine Learning Engineer"
    assert body["experience_level"] == "mid"
    assert "scikit-learn" in body["missing_skills"]
    assert body["match_percentage"] == int(body["match_score"] * 100)
    assert 0.0 <= body["match_score"] <= 1.0
    assert body["summary"]
    assert body["next_step"]


def test_skill_gap_filters_priorities_to_missing_only(client, fake_ai):
    """prioritised_gaps must drop AI items the user already has."""
    payload_with_extra = json.dumps({
        "required_skills": ["Python", "SQL", "scikit-learn"],
        "prioritised_gaps": [
            {"skill": "python",       "priority": "critical", "reason": "x"},
            {"skill": "scikit-learn", "priority": "critical", "reason": "y"},
        ],
        "summary": "...",
        "next_step": "...",
    })
    fake_ai.response = payload_with_extra
    res = client.post("/skill-gap/", json=VALID_REQUEST)

    assert res.status_code == 200
    skills = [g["skill"] for g in res.json()["prioritised_gaps"]]
    assert "python" not in skills
    assert "scikit-learn" in skills


def test_skill_gap_invokes_ai_once_with_prompt(client, fake_ai):
    fake_ai.response = MOCK_AI_RESPONSE
    client.post("/skill-gap/", json=VALID_REQUEST)
    assert len(fake_ai.calls) == 1
    assert "Machine Learning Engineer" in fake_ai.calls[0]


# ── validation (422) ──────────────────────────────────────

def test_skill_gap_rejects_empty_current_skills(client):
    res = client.post("/skill-gap/", json={**VALID_REQUEST, "current_skills": []})
    assert res.status_code == 422


def test_skill_gap_rejects_missing_target_role(client):
    payload = {k: v for k, v in VALID_REQUEST.items() if k != "target_role"}
    res = client.post("/skill-gap/", json=payload)
    assert res.status_code == 422


def test_skill_gap_rejects_invalid_experience_level(client):
    res = client.post(
        "/skill-gap/", json={**VALID_REQUEST, "experience_level": "expert"}
    )
    assert res.status_code == 422


# ── error paths ───────────────────────────────────────────

def test_skill_gap_ai_value_error_returns_400(client, fake_ai):
    fake_ai.raises = ValueError("Prompt blocked by safety filter")
    res = client.post("/skill-gap/", json=VALID_REQUEST)
    assert res.status_code == 400


def test_skill_gap_ai_runtime_error_returns_500(client, fake_ai):
    fake_ai.raises = RuntimeError("Provider connection lost")
    res = client.post("/skill-gap/", json=VALID_REQUEST)
    assert res.status_code == 500


def test_skill_gap_malformed_ai_json_returns_400(client, fake_ai):
    """parse_utils raises ValueError on unparseable AI output → 400."""
    fake_ai.response = "not json at all { ] }"
    res = client.post("/skill-gap/", json=VALID_REQUEST)
    assert res.status_code == 400

# ─── Pydantic validation: returns 422 with field detail ────────────────────

def test_skill_gap_returns_422_on_whitespace_skill_entries(client):
    payload = {**VALID_REQUEST, "current_skills": ["Python", "   "]}
    res = client.post("/skill-gap/", json=payload)
    assert res.status_code == 422
    detail = json.dumps(res.json())
    assert "whitespace-only" in detail


def test_skill_gap_returns_422_on_over_length_skill(client):
    payload = {**VALID_REQUEST, "current_skills": ["x" * 200]}
    res = client.post("/skill-gap/", json=payload)
    assert res.status_code == 422
    assert "80 characters" in json.dumps(res.json())


def test_skill_gap_returns_422_on_punctuation_only_target_role(client):
    payload = {**VALID_REQUEST, "target_role": "!!!"}
    res = client.post("/skill-gap/", json=payload)
    assert res.status_code == 422
    assert "alphabetic" in json.dumps(res.json())


def test_skill_gap_returns_422_when_target_role_collides_with_skills(client):
    payload = {
        **VALID_REQUEST,
        "current_skills": ["Python", "Machine Learning Engineer"],
    }
    res = client.post("/skill-gap/", json=payload)
    assert res.status_code == 422
    assert "already appears in current_skills" in json.dumps(res.json())


# ─── LLM-side validation: returns 400 with the LLM's message ───────────────

def test_skill_gap_returns_400_when_llm_flags_validation_error(client, fake_ai):
    """
    When the LLM emits a `validation_error` for the request, the route maps
    that to HTTP 400 with the LLM's user-facing detail.
    """
    fake_ai.response = json.dumps({
        "validation_error": "Skills appear to be unrelated to a technical role."
    })
    res = client.post("/skill-gap/", json=VALID_REQUEST)
    assert res.status_code == 400
    assert "unrelated to a technical role" in res.json()["detail"]
