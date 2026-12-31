"""Local-only application status storage, separate from public job data."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Final

JOB_STATUSES: Final[tuple[str, ...]] = (
    "not saved",
    "applied",
    "interview",
    "rejected",
)


class StatusRepository:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path)
        self._connection.row_factory = sqlite3.Row
        schema = self._connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'job_status'"
        ).fetchone()
        if schema is None:
            self._create_status_table()
        elif "'not saved'" not in schema["sql"]:
            with self._connection:
                self._connection.execute(
                    "ALTER TABLE job_status RENAME TO job_status_legacy"
                )
                self._create_status_table()
                self._connection.execute(
                    """
                    INSERT INTO job_status (apply_url, status, updated_at)
                    SELECT apply_url,
                           CASE WHEN status = 'saved' THEN 'not saved' ELSE status END,
                           updated_at
                    FROM job_status_legacy
                    """
                )
                self._connection.execute("DROP TABLE job_status_legacy")
        self._connection.commit()

    def _create_status_table(self) -> None:
        self._connection.execute(
            """
            CREATE TABLE job_status (
                apply_url TEXT PRIMARY KEY,
                status TEXT NOT NULL
                    CHECK(status IN ('not saved', 'applied', 'interview', 'rejected')),
                updated_at TEXT NOT NULL
            )
            """
        )

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> StatusRepository:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def get_statuses(self) -> dict[str, str]:
        rows = self._connection.execute(
            "SELECT apply_url, status FROM job_status"
        ).fetchall()
        return {row["apply_url"]: row["status"] for row in rows}

    def set_status(self, apply_url: str, status: str) -> None:
        if status not in JOB_STATUSES:
            raise ValueError(f"Unsupported job status: {status}")
        if not apply_url.strip():
            raise ValueError("An apply URL is required to store a status")
        timestamp = datetime.now(timezone.utc).isoformat()
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO job_status (apply_url, status, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(apply_url) DO UPDATE SET
                    status = excluded.status,
                    updated_at = excluded.updated_at
                """,
                (apply_url, status, timestamp),
            )
