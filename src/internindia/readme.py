"""Generate the README listings table from the SQLite job database."""

from __future__ import annotations

import html
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from internindia.cleaning import canonicalize_url
from internindia.dates import age_in_days
from internindia.models import JobPosting
from internindia.storage import JobRepository

START_MARKER = "<!-- INTERNINDIA:START -->"
END_MARKER = "<!-- INTERNINDIA:END -->"
_MARKDOWN_PUNCTUATION = re.compile(r"([\\`*_{}\[\]()#+.!|>~-])")


def escape_markdown_cell(value: str) -> str:
    text = " ".join(value.split())
    escaped_html = html.escape(text, quote=False)
    return _MARKDOWN_PUNCTUATION.sub(r"\\\1", escaped_html)


def _apply_cell(url: str) -> str:
    canonical = canonicalize_url(url)
    if not canonical:
        return "Not available"
    safe_url = quote(canonical, safe="/:?&=#%+,-._~")
    return f"[Apply](<{safe_url}>)"


def render_job_table(
    jobs: list[JobPosting], *, now: datetime | None = None
) -> str:
    ordered = sorted(
        jobs,
        key=lambda job: (job.first_seen_at, job.company.casefold(), job.role.casefold()),
        reverse=True,
    )
    rows = [
        "| Company | Role | City | Stipend | Age | Apply |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for job in ordered:
        days = age_in_days(job.first_seen_at, now=now)
        age = (
            f"{days} day{'s' if days != 1 else ''}"
            if days is not None
            else "Not disclosed"
        )
        values = (
            job.company,
            job.role,
            job.city or "Not disclosed",
            job.stipend or "Not disclosed",
            age,
        )
        cells = [escape_markdown_cell(value) for value in values]
        rows.append(f"| {' | '.join(cells)} | {_apply_cell(job.apply_url)} |")
    return "\n".join(rows)


def replace_job_table(content: str, table: str) -> str:
    if content.count(START_MARKER) != 1 or content.count(END_MARKER) != 1:
        raise ValueError("README must contain exactly one job-table marker pair")
    start = content.index(START_MARKER) + len(START_MARKER)
    end = content.index(END_MARKER)
    if start > end:
        raise ValueError("README job-table markers are out of order")
    return f"{content[:start]}\n\n{table}\n\n{content[end:]}"


def update_readme(
    database_path: str | Path = "data/internindia.sqlite3",
    readme_path: str | Path = "README.md",
    *,
    now: datetime | None = None,
) -> bool:
    readme_file = Path(readme_path)
    content = readme_file.read_text(encoding="utf-8")
    with JobRepository(database_path) as repository:
        table = render_job_table(repository.list_jobs(), now=now)
    updated = replace_job_table(content, table)
    if updated == content:
        return False
    readme_file.write_text(updated, encoding="utf-8", newline="\n")
    return True
