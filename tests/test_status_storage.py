import pytest

from internindia.status_storage import JOB_STATUSES, StatusRepository


def test_status_is_saved_in_a_separate_status_table(tmp_path) -> None:
    database = tmp_path / "personal-status.sqlite3"
    with StatusRepository(database) as repository:
        repository.set_status("https://jobs.example/1", "applied")
        statuses = repository.get_statuses()

    assert statuses == {"https://jobs.example/1": "applied"}
    assert JOB_STATUSES == ("saved", "applied", "interview", "rejected")


def test_status_rejects_unknown_values(tmp_path) -> None:
    with StatusRepository(tmp_path / "personal-status.sqlite3") as repository:
        with pytest.raises(ValueError, match="Unsupported job status"):
            repository.set_status("https://jobs.example/1", "offered")


def test_status_rejects_missing_job_key(tmp_path) -> None:
    with StatusRepository(tmp_path / "personal-status.sqlite3") as repository:
        with pytest.raises(ValueError, match="apply URL"):
            repository.set_status(" ", "saved")
