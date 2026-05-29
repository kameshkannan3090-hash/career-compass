"""
Render a PortfolioResponse as a standalone HTML5 document.

Pure function — no FastAPI types, no filesystem. Every user/AI string is
passed through html.escape so a malicious profile name or LLM hallucination
can't break out of its tag context.
"""
# pylint: disable=duplicate-code
# The HTML5 doctype/head boilerplate is intentionally identical to
# roadmap_html.render_roadmap_html so both report types share the same shell.
from html import escape

from app.schemas.portfolio import PortfolioResponse
from app.utils.html_utils import meta_footer


_STYLE = """
  :root { color-scheme: light; }
  body { font: 16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
         max-width: 900px; margin: 2rem auto; padding: 0 1rem; color: #1c1c1c; }
  h1 { font-size: 1.8rem; margin: 0; }
  h2 { font-size: 1.15rem; margin-top: 2rem; border-left: 3px solid #5b6bd9;
       padding-left: 0.6rem; }
  .goal { color: #555; margin-top: 0.3rem; font-size: 1rem; }
  .project { border: 1px solid #d8d8df; border-radius: 6px;
             padding: 0.85rem 1rem; margin: 0.7rem 0; background: #fff; }
  .project h3 { margin: 0 0 0.4rem; font-size: 1.05rem; color: #2a2a2a; }
  .project-meta { display: flex; gap: 0.6rem; flex-wrap: wrap;
                  margin: 0.25rem 0 0.55rem; font-size: 0.85em; }
  .difficulty { padding: 0.12rem 0.55rem; border-radius: 10px;
                font-weight: 600; letter-spacing: 0.02em; }
  .difficulty.beginner     { background: #d4edda; color: #155724; }
  .difficulty.intermediate { background: #fff3cd; color: #856404; }
  .difficulty.advanced     { background: #f8d7da; color: #721c24; }
  .est-time { color: #555; }
  .description { margin: 0.35rem 0; color: #333; }
  .techs { margin: 0.4rem 0; }
  .tech-badge { display: inline-block; background: #5b6bd9; color: #fff;
                padding: 0.12rem 0.5rem; border-radius: 10px;
                margin: 0 0.25rem 0.25rem 0; font-size: 0.78em; }
  .row { font-size: 0.9em; margin: 0.3rem 0; }
  .row strong { color: #444; }
  ul { margin: 0.4rem 0 0.6rem; padding-left: 1.3rem; }
  li { margin: 0.2rem 0; }
  .meta { margin-top: 2rem; padding-top: 0.9rem;
          border-top: 1px solid #ddd; color: #777; font-size: 0.83em; }
"""


def _project_block(project) -> str:
    """Render one PortfolioProject as a card."""
    difficulty_class = project.difficulty  # already validated by the Literal type
    technologies = "".join(
        f'<span class="tech-badge">{escape(t)}</span>'
        for t in project.technologies
    ) or '<span class="tech-badge">—</span>'
    skills = ", ".join(escape(s) for s in project.skills_showcased) or "—"
    resources = ", ".join(escape(r) for r in project.resources) or "—"
    return (
        '<article class="project">'
        f"<h3>{escape(project.title)}</h3>"
        '<div class="project-meta">'
        f'<span class="difficulty {difficulty_class}">'
        f"{escape(project.difficulty.title())}</span>"
        f'<span class="est-time">⏱ {escape(project.estimated_time)}</span>'
        "</div>"
        f'<p class="description">{escape(project.description)}</p>'
        f'<div class="techs"><strong>Technologies:</strong> {technologies}</div>'
        f'<p class="row"><strong>Skills showcased:</strong> {skills}</p>'
        f'<p class="row"><strong>Why valuable:</strong> '
        f"{escape(project.why_valuable)}</p>"
        f'<p class="row"><strong>Resources:</strong> {resources}</p>'
        "</article>"
    )


def _bullet_list(items: list[str], empty_label: str) -> str:
    """Render a <ul>; show an italic placeholder when the list is empty."""
    if not items:
        return f"<li><em>{empty_label}</em></li>"
    return "".join(f"<li>{escape(item)}</li>" for item in items)


def render_portfolio_html(response: PortfolioResponse) -> str:
    """
    Build a complete, standalone HTML5 document for a PortfolioResponse.

    The output is self-contained (inline CSS, no external assets) so it can
    be saved as a `.html` file and opened directly in any browser.
    """
    name = escape(response.name)
    goal = escape(response.goal)
    project_count = len(response.projects)
    project_blocks = "\n".join(_project_block(p) for p in response.projects)
    if not project_blocks:
        project_blocks = (
            '<article class="project"><em>No projects produced.</em></article>'
        )
    tips_html = _bullet_list(response.portfolio_tips, "No tips provided.")
    practices_html = _bullet_list(
        response.github_best_practices, "No GitHub best practices provided."
    )

    return (
        "<!doctype html>"
        '<html lang="en">'
        "<head>"
        '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Portfolio — {name}</title>"
        f"<style>{_STYLE}</style>"
        "</head>"
        "<body>"
        f"<h1>{name}'s Portfolio</h1>"
        f'<p class="goal">Career goal: <strong>{goal}</strong> · '
        f"{project_count} project{'' if project_count == 1 else 's'}</p>"
        "<h2>Recommended Projects</h2>"
        '<section class="projects">'
        f"{project_blocks}"
        "</section>"
        "<h2>Portfolio Tips</h2>"
        f"<ul>{tips_html}</ul>"
        "<h2>GitHub Best Practices</h2>"
        f"<ul>{practices_html}</ul>"
        f"{meta_footer(response.llm_meta)}"
        "</body>"
        "</html>"
    )
