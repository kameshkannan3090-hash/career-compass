"""
Integration tests for POST /portfolio/.

Exercises router → PortfolioService → call_ai_and_parse pipeline with a
fake AI client. JSON happy path, validation, include_meta, save_html
side-effect, and error mapping all covered.
"""
import json


VALID_REQUEST = {
    "name": "Jane Doe",
    "education": "B.S. Computer Science",
    "skills": ["Python", "SQL"],
    "interests": ["machine learning"],
    "experience": 2,
    "location": "Remote",
    "goal": "Machine Learning Engineer",
}


def _ai_payload(num_projects: int = 3) -> str:
    projects = [
        {
            "title": f"Project {i + 1}",
            "description": f"Description {i + 1}",
            "difficulty": ["beginner", "intermediate", "advanced"][i % 3],
            "estimated_time": "1-2 weeks",
            "technologies": ["Python"],
            "skills_showcased": ["skill"],
            "why_valuable": "Useful",
            "resources": ["docs"],
        }
        for i in range(num_projects)
    ]
    return json.dumps({
        "projects": projects,
        "portfolio_tips": ["Document metrics"],
        "github_best_practices": ["Pin dependencies"],
    })


# ─── Happy path ────────────────────────────────────────────────────────────

def test_portfolio_success(client, fake_ai):
    fake_ai.response = _ai_payload(3)
    res = client.post("/portfolio/", json=VALID_REQUEST)

    assert res.status_code == 200, res.text
    body = res.json()
    assert body["name"] == "Jane Doe"
    assert body["goal"] == "Machine Learning Engineer"
    assert len(body["projects"]) == 3
    assert body["projects"][0]["difficulty"] == "beginner"
    assert body["portfolio_tips"] == ["Document metrics"]
    assert body["github_best_practices"] == ["Pin dependencies"]
    assert body["llm_meta"] is None
    assert body["html_report_path"] is None


def test_portfolio_include_meta(client, fake_ai):
    fake_ai.response = _ai_payload(1)
    res = client.post("/portfolio/?include_meta=true", json=VALID_REQUEST)
    assert res.status_code == 200
    assert res.json()["llm_meta"]["model"] == "fake-model"


# ─── ?save_html=true side-effect ───────────────────────────────────────────

def test_portfolio_save_html_writes_file_and_returns_path(
    client, fake_ai, tmp_path, monkeypatch,
):
    monkeypatch.setattr(
        "app.utils.report_writer.DEFAULT_REPORTS_DIR", tmp_path
    )
    fake_ai.response = _ai_payload(2)

    res = client.post("/portfolio/?save_html=true", json=VALID_REQUEST)
    assert res.status_code == 200

    body = res.json()
    assert body["html_report_path"] is not None
    saved = tmp_path / body["html_report_path"].rsplit("/", 1)[-1]
    assert saved.exists()
    text = saved.read_text("utf-8")
    assert "Jane Doe's Portfolio" in text
    assert "Project 1" in text


def test_portfolio_default_does_not_write_html(
    client, fake_ai, tmp_path, monkeypatch,
):
    monkeypatch.setattr(
        "app.utils.report_writer.DEFAULT_REPORTS_DIR", tmp_path
    )
    fake_ai.response = _ai_payload(1)

    res = client.post("/portfolio/", json=VALID_REQUEST)
    assert res.status_code == 200
    assert res.json()["html_report_path"] is None
    assert list(tmp_path.iterdir()) == []


# ─── Input validation ──────────────────────────────────────────────────────

def test_portfolio_rejects_missing_required_fields(client):
    """Missing skills should produce a 422 from Pydantic."""
    payload = {**VALID_REQUEST}
    del payload["skills"]
    res = client.post("/portfolio/", json=payload)
    assert res.status_code == 422


def test_portfolio_rejects_empty_skills_list(client):
    payload = {**VALID_REQUEST, "skills": []}
    res = client.post("/portfolio/", json=payload)
    assert res.status_code == 422


def test_portfolio_rejects_negative_experience(client):
    payload = {**VALID_REQUEST, "experience": -1}
    res = client.post("/portfolio/", json=payload)
    assert res.status_code == 422


# ─── Error mapping ─────────────────────────────────────────────────────────

def test_portfolio_returns_500_on_ai_runtime_error(client, fake_ai):
    fake_ai.raises = RuntimeError("provider exploded")
    res = client.post("/portfolio/", json=VALID_REQUEST)
    assert res.status_code == 500
    assert res.json()["detail"] == "Portfolio generation failed"


def test_portfolio_returns_400_on_value_error(client, fake_ai):
    fake_ai.raises = ValueError("Prompt was blocked by safety filters.")
    res = client.post("/portfolio/", json=VALID_REQUEST)
    assert res.status_code == 400
    assert "safety filters" in res.json()["detail"]

def test_portfolio_returns_400_when_llm_flags_validation_error(client, fake_ai):
    import json as _j
    fake_ai.response = _j.dumps({
        "validation_error": "Career goal is not a recognisable role."
    })
    res = client.post("/portfolio/", json=VALID_REQUEST)
    assert res.status_code == 400
    assert "not a recognisable role" in res.json()["detail"]
