"""
Unit tests for the pure portfolio HTML renderer.

Focus areas:
  - HTML structure (doctype, headings, project cards, sections)
  - HTML escaping of every user-controlled field (XSS prevention)
  - Difficulty CSS class (drives the badge color)
  - Empty-list fallbacks for tips / GitHub practices
  - Optional llm_meta footer
"""
from app.schemas.common import LLMMeta
from app.schemas.portfolio import PortfolioProject, PortfolioResponse
from app.utils.html_utils import meta_footer
from app.utils.portfolio_html import (
    _bullet_list,
    render_portfolio_html,
)


def _project(**overrides) -> PortfolioProject:
    defaults = dict(
        title="Iris classifier",
        description="Train sklearn model on the Iris dataset.",
        difficulty="beginner",
        estimated_time="1-2 weeks",
        technologies=["Python", "scikit-learn"],
        skills_showcased=["Classification"],
        why_valuable="Foundational ML workflow.",
        resources=["scikit-learn docs"],
    )
    defaults.update(overrides)
    return PortfolioProject(**defaults)


def _response(*, with_meta: bool = False, projects=None, tips=None,
              practices=None, name: str = "Jane Doe",
              goal: str = "Machine Learning Engineer") -> PortfolioResponse:
    return PortfolioResponse(
        name=name,
        goal=goal,
        projects=projects if projects is not None else [_project()],
        portfolio_tips=tips if tips is not None else ["Document metrics"],
        github_best_practices=(
            practices if practices is not None else ["Pin dependencies"]
        ),
        llm_meta=(
            LLMMeta(
                model="gemini-1.5-pro",
                prompt_tokens=120,
                completion_tokens=340,
                total_tokens=460,
            )
            if with_meta
            else None
        ),
    )


# ─── Structure ─────────────────────────────────────────────────────────────

def test_render_produces_doctype_and_required_sections():
    body = render_portfolio_html(_response())
    assert body.lstrip().lower().startswith("<!doctype html>")
    assert "<h1>Jane Doe's Portfolio</h1>" in body
    assert "Machine Learning Engineer" in body
    assert "<h2>Recommended Projects</h2>" in body
    assert "<h2>Portfolio Tips</h2>" in body
    assert "<h2>GitHub Best Practices</h2>" in body


def test_render_uses_singular_project_word_when_one_project():
    body = render_portfolio_html(_response(projects=[_project()]))
    assert "1 project" in body
    assert "1 projects" not in body


def test_render_uses_plural_project_word_when_many():
    body = render_portfolio_html(
        _response(projects=[_project(title="A"), _project(title="B")])
    )
    assert "2 projects" in body


def test_render_difficulty_class_drives_badge_color():
    """Each difficulty value must produce a matching CSS class on the span."""
    body = render_portfolio_html(_response(projects=[_project(difficulty="advanced")]))
    assert 'class="difficulty advanced"' in body
    assert ">Advanced<" in body  # title-cased label


# ─── Security: HTML escaping ───────────────────────────────────────────────

def test_render_escapes_name():
    body = render_portfolio_html(_response(name="<script>x</script>"))
    assert "<script>x</script>" not in body
    assert "&lt;script&gt;x&lt;/script&gt;" in body


def test_render_escapes_project_title_and_technologies():
    project = _project(
        title="<img src=x onerror=alert(1)>",
        technologies=["</style>", "Python"],
    )
    body = render_portfolio_html(_response(projects=[project]))
    # Title: the raw payload must NOT appear; its escaped form must.
    assert "<img src=x" not in body
    assert "&lt;img src=x onerror=alert(1)&gt;" in body
    # Technology badge: user-supplied "</style>" must appear escaped, so it
    # can't close the document's inline <style> block early. (The document
    # itself contains a legitimate "</style>" closing the CSS — that's fine.)
    assert "&lt;/style&gt;" in body
    # Make sure the user "</style>" wasn't placed inside the inline CSS.
    style_end = body.index("</style>")
    assert "&lt;/style&gt;" not in body[:style_end]


def test_render_escapes_tips_and_practices():
    body = render_portfolio_html(
        _response(
            tips=["<b>bold tip</b>"],
            practices=["<script>x</script>"],
        )
    )
    assert "<b>bold tip</b>" not in body
    assert "&lt;b&gt;bold tip&lt;/b&gt;" in body
    assert "<script>x</script>" not in body


# ─── Empty-list fallbacks ──────────────────────────────────────────────────

def test_render_falls_back_for_no_projects():
    body = render_portfolio_html(_response(projects=[]))
    assert "No projects produced." in body
    assert "0 project" in body


def test_render_falls_back_for_empty_tips():
    body = render_portfolio_html(_response(tips=[]))
    assert "No tips provided." in body


def test_render_falls_back_for_empty_practices():
    body = render_portfolio_html(_response(practices=[]))
    assert "No GitHub best practices provided." in body


def test_bullet_list_returns_li_per_item():
    out = _bullet_list(["a", "b<x>c"], "empty")
    assert out == "<li>a</li><li>b&lt;x&gt;c</li>"


def test_bullet_list_returns_em_placeholder_when_empty():
    assert _bullet_list([], "nothing here") == "<li><em>nothing here</em></li>"


# ─── Meta footer ───────────────────────────────────────────────────────────

def testmeta_footer_returns_empty_when_none():
    assert meta_footer(None) == ""


def testmeta_footer_renders_model_and_tokens():
    meta = LLMMeta(
        model="gemini-1.5-pro", prompt_tokens=120,
        completion_tokens=340, total_tokens=460,
    )
    out = meta_footer(meta)
    assert "<code>gemini-1.5-pro</code>" in out
    assert "prompt: 120" in out
    assert "<strong>total: 460</strong>" in out


def test_render_includesmeta_footer_when_llm_meta_present():
    body = render_portfolio_html(_response(with_meta=True))
    assert '<footer class="meta">' in body
    assert "<code>gemini-1.5-pro</code>" in body


def test_render_omitsmeta_footer_when_llm_meta_none():
    body = render_portfolio_html(_response(with_meta=False))
    assert '<footer class="meta">' not in body


# ─── Project content sanity ────────────────────────────────────────────────

def test_render_includes_project_metadata_fields():
    body = render_portfolio_html(_response())
    assert "Iris classifier" in body
    assert "1-2 weeks" in body
    assert "Foundational ML workflow." in body
    assert "scikit-learn docs" in body
    assert "Classification" in body
