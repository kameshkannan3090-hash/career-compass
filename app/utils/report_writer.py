"""
Side-effecting helpers that write a service's rendered HTML output to disk.

Opt-in: only invoked when a client passes `?save_html=true` to a roadmap or
portfolio endpoint. Kept separate from the pure `render_X_html` functions so
those stay free of filesystem concerns and easy to unit-test.

`save_html_report` is the shared low-level write; `save_roadmap_html` and
`save_portfolio_html` are thin per-service wrappers that bundle the render
call with the filename prefix and slug source.
"""
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from app.schemas.portfolio import PortfolioResponse
from app.schemas.roadmap import RoadmapResponse
from app.utils.logger import logger
from app.utils.portfolio_html import render_portfolio_html
from app.utils.roadmap_html import render_roadmap_html


# Module-level default. Tests monkeypatch this to redirect to tmp_path.
DEFAULT_REPORTS_DIR = Path("reports")


def _slugify(value: str, fallback: str = "report") -> str:
    """Lowercase, collapse non-alphanumerics to hyphens, trim, cap length."""
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:60] or fallback


def _timestamp() -> str:
    """UTC timestamp safe for filenames on Windows + macOS + Linux."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")


def save_html_report(
    html: str,
    *,
    prefix: str,
    slug_source: str,
    reports_dir: Path | None = None,
) -> Path:
    """
    Write `html` to `<reports_dir>/<prefix>_<UTC-timestamp>_<slug>.html`.

    `prefix` identifies the report type (e.g. "roadmap", "portfolio"),
    `slug_source` becomes the human-readable suffix after slugification.
    The directory is created if missing. Returns the absolute path.
    """
    out_dir = reports_dir if reports_dir is not None else DEFAULT_REPORTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{prefix}_{_timestamp()}_{_slugify(slug_source, fallback=prefix)}.html"
    out_path = out_dir / filename
    out_path.write_text(html, encoding="utf-8")
    return out_path.resolve()


def save_roadmap_html(
    response: RoadmapResponse,
    *,
    reports_dir: Path | None = None,
) -> Path:
    """Render a RoadmapResponse and write it under reports/ as `roadmap_*.html`."""
    return save_html_report(
        render_roadmap_html(response),
        prefix="roadmap",
        slug_source=response.target_role,
        reports_dir=reports_dir,
    )


def save_portfolio_html(
    response: PortfolioResponse,
    *,
    reports_dir: Path | None = None,
) -> Path:
    """Render a PortfolioResponse and write it under reports/ as `portfolio_*.html`."""
    return save_html_report(
        render_portfolio_html(response),
        prefix="portfolio",
        slug_source=response.name,
        reports_dir=reports_dir,
    )


def maybe_save_and_stamp(
    response,
    save_html: bool,
    save_func: Callable,
    label: str,
) -> None:
    """
    Optional side-effect helper used by services that support
    `?save_html=true`: when `save_html` is set, call `save_func(response)`,
    stamp the absolute path on `response.html_report_path`, and log it.
    OSError is caught + logged so a flaky disk cannot fail the API call —
    the JSON body remains the contract.
    """
    if not save_html:
        return
    try:
        saved = save_func(response)
        response.html_report_path = str(saved)
        logger.info("%s HTML saved to %s", label, saved)
    except OSError as write_err:
        logger.error(
            "Failed to write %s HTML report: %s", label.lower(), str(write_err)
        )
