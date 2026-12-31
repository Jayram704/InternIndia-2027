from datetime import datetime, timezone

from internindia.readme import (
    END_MARKER,
    START_MARKER,
    escape_markdown_cell,
    render_job_table,
    replace_job_table,
    update_readme,
)
from internindia.storage import JobRepository
from test_cleaning import sample_posting


def test_table_is_newest_first_and_does_not_invent_stipend(tmp_path) -> None:
    database = tmp_path / "jobs.sqlite3"
    with JobRepository(database) as repository:
        repository.upsert_jobs(
            [sample_posting(company="Older Company")],
            now=datetime(2026, 12, 1, tzinfo=timezone.utc),
        )
        repository.upsert_jobs(
            [
                sample_posting(
                    source_id="new",
                    company="Newer Company",
                    apply_url="https://jobs.example/new",
                    stipend="",
                )
            ],
            now=datetime(2026, 12, 30, tzinfo=timezone.utc),
        )
        table = render_job_table(
            repository.list_jobs(),
            now=datetime(2026, 12, 31, tzinfo=timezone.utc),
        )

    assert table.index("Newer Company") < table.index("Older Company")
    assert "| Not disclosed | 1 day |" in table
    assert "₹" not in table
    assert "[Apply](<https://jobs.example/new>)" in table


def test_job_text_is_escaped_before_markdown_table_rendering() -> None:
    escaped = escape_markdown_cell(
        "<script>alert(1)</script> | *bad* _text_ `code`"
    )

    assert "<script>" not in escaped
    assert "&lt;script&gt;" in escaped
    assert r"\|" in escaped
    assert r"\*bad\*" in escaped
    assert r"\_text\_" in escaped


def test_replace_job_table_preserves_text_outside_markers() -> None:
    original = f"Before\n{START_MARKER}\nold table\n{END_MARKER}\nAfter\n"
    updated = replace_job_table(original, "| new |")

    assert updated.startswith(f"Before\n{START_MARKER}")
    assert "| new |" in updated
    assert updated.endswith(f"{END_MARKER}\nAfter\n")
    assert "old table" not in updated


def test_update_readme_is_idempotent(tmp_path) -> None:
    database = tmp_path / "jobs.sqlite3"
    readme = tmp_path / "README.md"
    readme.write_text(
        f"Intro\n{START_MARKER}\n\n| Company | Role | City | Stipend | Age | Apply |\n"
        f"| --- | --- | --- | --- | --- | --- |\n\n{END_MARKER}\n",
        encoding="utf-8",
    )
    with JobRepository(database) as repository:
        repository.upsert_jobs([sample_posting()])

    assert update_readme(database, readme)
    assert not update_readme(database, readme)
    assert START_MARKER in readme.read_text(encoding="utf-8")
