from datetime import datetime, timezone
from pathlib import Path

from streamlit.testing.v1 import AppTest

from internindia.personal_storage import PersonalRepository
from internindia.profile import ResumeProfile
from internindia.status_storage import StatusRepository
from internindia.storage import JobRepository
from test_cleaning import sample_posting


def test_dashboard_search_and_status_are_functional(
    tmp_path, monkeypatch
) -> None:
    jobs_path = tmp_path / "jobs.sqlite3"
    statuses_path = tmp_path / "personal-status.sqlite3"
    personal_path = tmp_path / "personal-profile.sqlite3"
    monkeypatch.setenv("INTERNINDIA_DB_PATH", str(jobs_path))
    monkeypatch.setenv("INTERNINDIA_STATUS_DB_PATH", str(statuses_path))
    monkeypatch.setenv("INTERNINDIA_PERSONAL_DB_PATH", str(personal_path))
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
    status_widget = next(
        box for box in app.selectbox if box.label == "Application status"
    )
    assert status_widget.value == "not saved"
    app.text_input(key="job_search").set_value("Python").run()
    assert not app.exception
    assert app.metric[0].value == "1"

    job_url = "https://boards.example/jobs/123"
    status_key = next(
        box.key
        for box in app.selectbox
        if box.label == "Application status"
    )
    app.selectbox(key=status_key).select("applied").run()

    with StatusRepository(statuses_path) as repository:
        assert repository.get_statuses()[job_url] == "applied"


def test_dashboard_shows_and_sorts_reviewed_profile_scores(
    tmp_path, monkeypatch
) -> None:
    jobs_path = tmp_path / "jobs.sqlite3"
    statuses_path = tmp_path / "personal-status.sqlite3"
    personal_path = tmp_path / "personal-profile.sqlite3"
    monkeypatch.setenv("INTERNINDIA_DB_PATH", str(jobs_path))
    monkeypatch.setenv("INTERNINDIA_STATUS_DB_PATH", str(statuses_path))
    monkeypatch.setenv("INTERNINDIA_PERSONAL_DB_PATH", str(personal_path))
    monkeypatch.setenv("INTERNINDIA_RESUME_DIR", str(tmp_path / "resumes"))
    monkeypatch.setenv("INTERNINDIA_MATCH_MODEL", "")
    with JobRepository(jobs_path) as repository:
        repository.upsert_jobs(
            [
                sample_posting(
                    source_id="python",
                    company="Python Co",
                    role="Python Intern",
                    description="Python",
                    posted_at="2026-12-30T12:00:00+00:00",
                ),
                sample_posting(
                    source_id="java",
                    company="Java Co",
                    role="Java Intern",
                    apply_url="https://jobs.example/java",
                    description="Java",
                ),
                sample_posting(
                    source_id="review",
                    company="Review Co",
                    role="Operations Associate",
                    apply_url="https://jobs.example/review",
                    description="Coordinate operations.",
                ),
            ],
            now=datetime(2026, 12, 30, tzinfo=timezone.utc),
        )
    with PersonalRepository(personal_path) as repository:
        repository.save_profile(ResumeProfile(skills=("Python",)))

    app_path = Path(__file__).parents[1] / "streamlit_app.py"
    app = AppTest.from_file(str(app_path)).run()

    assert not app.exception
    assert app.metric[0].value == "2"
    assert app.metric[1].value == "2"
    app.selectbox(key="job_sort").select("Match score (high to low)").run()
    assert not app.exception
    assert app.text[0].value == "Python Intern — Python Co"
    assert any("Match: 100/100" in item.value for item in app.caption)
    assert any("Posted: 2026-12-30" in item.value for item in app.caption)
    assert app.link_button[0].value == "Apply"
    assert app.link_button[0].url == "https://boards.example/jobs/123"

    app.segmented_control(key="early_career_filter").set_value("Needs review").run()
    assert not app.exception
    assert app.metric[0].value == "1"
    assert app.metric[1].value == "1"
    assert app.text[0].value == "Operations Associate — Review Co"
