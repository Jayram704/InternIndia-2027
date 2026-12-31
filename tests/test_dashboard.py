from datetime import datetime, timezone
from pathlib import Path

from streamlit.testing.v1 import AppTest

from internindia.status_storage import StatusRepository
from internindia.storage import JobRepository
from test_cleaning import sample_posting


def test_dashboard_search_and_status_are_functional(
    tmp_path, monkeypatch
) -> None:
    jobs_path = tmp_path / "jobs.sqlite3"
    statuses_path = tmp_path / "personal-status.sqlite3"
    monkeypatch.setenv("INTERNINDIA_DB_PATH", str(jobs_path))
    monkeypatch.setenv("INTERNINDIA_STATUS_DB_PATH", str(statuses_path))
    with JobRepository(jobs_path) as repository:
        repository.upsert_jobs(
            [
                sample_posting(
                    role="Backend Intern",
                    city="Bengaluru",
                    description="Python service work",
                ),
                sample_posting(
                    source_id="other",
                    role="Frontend Intern",
                    city="Pune",
                    apply_url="https://jobs.example/other",
                ),
            ],
            now=datetime(2026, 12, 30, tzinfo=timezone.utc),
        )

    app_path = Path(__file__).parents[1] / "streamlit_app.py"
    app = AppTest.from_file(str(app_path)).run()

    assert not app.exception
    assert app.metric[0].value == "2"
    app.text_input(key="job_search").set_value("Python").run()
    assert not app.exception
    assert app.metric[0].value == "1"

    job_url = "https://boards.example/jobs/123"
    status_key = app.selectbox[0].key
    app.selectbox(key=status_key).select("applied").run()

    with StatusRepository(statuses_path) as repository:
        assert repository.get_statuses()[job_url] == "applied"
