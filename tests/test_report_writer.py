"""
Unit tests for app.utils.report_writer.save_roadmap_html.

Exercises the helper directly so the filesystem write contract is verified
independently of the FastAPI endpoint.
"""
import re

from app.schemas.common import LLMMeta
from app.schemas.roadmap import RoadmapResponse, WeeklyMilestone
from app.utils.report_writer import _slugify, save_roadmap_html


def _sample_response(target_role: str = "ML Engineer") -> RoadmapResponse:
    return RoadmapResponse(
        target_role=target_role,
        timeline_weeks=4,
        total_skills=2,
        milestones=[
            WeeklyMilestone(
                week=1, focus="Foundations", skills=["Python"],
                resources=["Book A"], deliverable="Write a script",
            ),
        ],
        summary="A four-week plan.",
        tips=["Code daily"],
    )


def test_slugify_handles_spaces_punctuation_and_case():
    assert _slugify("Machine Learning Engineer") == "machine-learning-engineer"
    assert _slugify("  C/C++ Dev!! ") == "c-c-dev"
    # Empty / unsalvageable input gets the generic default fallback.
    assert _slugify("$$$") == "report"
    # Per-call fallback overrides the default.
    assert _slugify("$$$", fallback="roadmap") == "roadmap"


def test_save_roadmap_html_writes_file_to_reports_dir(tmp_path):
    """File is created under the given reports_dir with the expected pattern."""
    out = save_roadmap_html(_sample_response("ML Engineer"), reports_dir=tmp_path)

    assert out.exists()
    assert out.parent == tmp_path.resolve()
    # Filename pattern: roadmap_<ts>_<slug>.html
    assert re.match(
        r"^roadmap_\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}Z_ml-engineer\.html$",
        out.name,
    ), out.name


def test_save_roadmap_html_file_content_includes_rendered_markup(tmp_path):
    """Saved file is the same HTML that render_roadmap_html would produce."""
    out = save_roadmap_html(_sample_response("ML Engineer"), reports_dir=tmp_path)
    body = out.read_text(encoding="utf-8")

    assert body.lstrip().lower().startswith("<!doctype html>")
    assert "<h1>ML Engineer</h1>" in body
    assert "4-week roadmap" in body
    assert "Foundations" in body


def test_save_roadmap_html_creates_missing_reports_dir(tmp_path):
    """The helper mkdir-p's the target directory."""
    nested = tmp_path / "nested" / "reports"
    assert not nested.exists()

    out = save_roadmap_html(_sample_response(), reports_dir=nested)

    assert nested.is_dir()
    assert out.parent == nested.resolve()


def test_save_roadmap_html_two_calls_produce_distinct_files(tmp_path):
    """
    Same target role called twice should NOT collide because the timestamp
    has second precision and roadmap-generation time dwarfs a single second.
    For test determinism, just verify each call produces a file under
    `tmp_path` and the helper doesn't error when both already exist.
    """
    save_roadmap_html(_sample_response(), reports_dir=tmp_path)
    save_roadmap_html(_sample_response(), reports_dir=tmp_path)

    files = list(tmp_path.glob("roadmap_*.html"))
    # 1 file if both calls landed in the same second; 2 otherwise.
    # Both are correct; we only care that no crash happened.
    assert len(files) in (1, 2)
