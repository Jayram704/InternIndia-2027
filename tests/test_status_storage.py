import sqlite3

import pytest

from internindia.status_storage import JOB_STATUSES, StatusRepository


def test_status_is_saved_in_a_separate_status_table(tmp_path) -> None:
    database = tmp_path / "personal-status.sqlite3"
    with StatusRepository(database) as repository:
        repository.set_status("https://jobs.example/1", "applied")
        statuses = repository.get_statuses()

    assert statuses == {"https://jobs.example/1": "applied"}
    assert JOB_STATUSES == ("not saved", "applied", "interview", "rejected")


def test_new_status_can_be_stored_as_not_saved(tmp_path) -> None:
    with StatusRepository(tmp_path / "personal-status.sqlite3") as repository:
        repository.set_status("https://jobs.example/1", "not saved")

        assert repository.get_statuses() == {
            "https://jobs.example/1": "not saved"
        }


def test_migrates_existing_saved_status_without_losing_other_statuses(
    tmp_path,
) -> None:
    database = tmp_path / "personal-status.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute(
            """
            CREATE TABLE job_status (
                apply_url TEXT PRIMARY KEY,
                status TEXT NOT NULL
                    CHECK(status IN ('saved', 'applied', 'interview', 'rejected')),
                updated_at TEXT NOT NULL
            )
            """
        )
        connection.executemany(
            "INSERT INTO job_status VALUES (?, ?, ?)",
            [
                ("https://jobs.example/1", "saved", "2026-01-01T00:00:00+00:00"),
                ("https://jobs.example/2", "applied", "2026-01-02T00:00:00+00:00"),
            ],
        )

    with StatusRepository(database) as repository:
        statuses = repository.get_statuses()

    assert statuses == {
        "https://jobs.example/1": "not saved",
        "https://jobs.example/2": "applied",
    }


def test_status_rejects_unknown_values(tmp_path) -> None:
    with StatusRepository(tmp_path / "personal-status.sqlite3") as repository:
        with pytest.raises(ValueError, match="Unsupported job status"):
            repository.set_status("https://jobs.example/1", "offered")


def test_status_rejects_missing_job_key(tmp_path) -> None:
    with StatusRepository(tmp_path / "personal-status.sqlite3") as repository:
        with pytest.raises(ValueError, match="apply URL"):
            repository.set_status(" ", "not saved")
