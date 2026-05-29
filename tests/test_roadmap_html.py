"""
Unit tests for the pure HTML renderer in app.utils.roadmap_html.

The /roadmap/ integration tests already exercise the happy path indirectly,
but two branches aren't reached that way:
  - the `meta_footer` body when `llm_meta` is provided (line 66)
  - the "No tips provided" fallback when `tips` is empty (line 88)
"""
from app.schemas.common import LLMMeta
from app.schemas.roadmap import RoadmapResponse, WeeklyMilestone
from app.utils.html_utils import meta_footer
from app.utils.roadmap_html import render_roadmap_html


def _milestone() -> WeeklyMilestone:
    return WeeklyMilestone(
        week=1,
        focus="Foundations",
        skills=["Python"],
        resources=["Book A"],
        deliverable="Write a script",
    )


def _response(
    *, with_meta: bool = False, tips: list[str] | None = None
) -> RoadmapResponse:
    return RoadmapResponse(
        target_role="ML Engineer",
        timeline_weeks=4,
        total_skills=1,
        milestones=[_milestone()],
        summary="A short plan.",
        tips=tips if tips is not None else ["Code daily"],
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


# ─── meta_footer ──────────────────────────────────────────────────────────

def testmeta_footer_returns_empty_when_meta_is_none():
    assert meta_footer(None) == ""


def testmeta_footer_renders_model_and_token_counts():
    """Covers the body of meta_footer (the previously-uncovered branch)."""
    meta = LLMMeta(
        model="gemini-1.5-pro", prompt_tokens=120,
        completion_tokens=340, total_tokens=460,
    )
    html = meta_footer(meta)
    assert html.startswith('<footer class="meta">')
    assert "<code>gemini-1.5-pro</code>" in html
    assert "prompt: 120" in html
    assert "completion: 340" in html
    assert "<strong>total: 460</strong>" in html


def testmeta_footer_escapes_model_name():
    """A malicious model field shouldn't escape its tag context."""
    meta = LLMMeta(
        model="<script>x</script>", prompt_tokens=1,
        completion_tokens=2, total_tokens=3,
    )
    html = meta_footer(meta)
    assert "<script>x</script>" not in html
    assert "&lt;script&gt;x&lt;/script&gt;" in html


# ─── render_roadmap_html: meta + tips branches ─────────────────────────────

def test_render_includesmeta_footer_when_llm_meta_set():
    """End-to-end: render() with include_meta-style response embeds the footer."""
    body = render_roadmap_html(_response(with_meta=True))
    assert '<footer class="meta">' in body
    assert "<code>gemini-1.5-pro</code>" in body
    assert "<strong>total: 460</strong>" in body


def test_render_omitsmeta_footer_when_llm_meta_is_none():
    body = render_roadmap_html(_response(with_meta=False))
    assert '<footer class="meta">' not in body


def test_render_uses_fallback_when_tips_empty():
    """Covers the empty-tips fallback (the previously-uncovered branch)."""
    body = render_roadmap_html(_response(tips=[]))
    assert "<li><em>No tips provided.</em></li>" in body


def test_render_singular_skill_word_when_total_skills_is_one():
    """Cosmetic — `total_skills == 1` should produce 'skill' (no plural 's')."""
    body = render_roadmap_html(_response())
    assert "1 skill to acquire" in body
    assert "1 skills" not in body
