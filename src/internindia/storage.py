"""SQLite persistence for normalized, eligible job postings."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from internindia.cleaning import clean_posting, is_expired
from internindia.models import JobPosting


class JobRepository:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY,
                source TEXT NOT NULL,
                source_id TEXT NOT NULL,
                company TEXT NOT NULL,
                role TEXT NOT NULL,
                city TEXT NOT NULL DEFAULT '',
                stipend TEXT NOT NULL DEFAULT '',
                batch_year INTEGER,
                skills_json TEXT NOT NULL DEFAULT '[]',
                deadline TEXT NOT NULL DEFAULT '',
                apply_url TEXT NOT NULL UNIQUE,
                source_url TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                posted_at TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(source, source_id)
            );
            CREATE INDEX IF NOT EXISTS idx_jobs_company_role
                ON jobs(company, role);
            CREATE INDEX IF NOT EXISTS idx_jobs_deadline ON jobs(deadline);
            """
        )
        columns = {
            row["name"]
            for row in self._connection.execute("PRAGMA table_info(jobs)").fetchall()
        }
        if "posted_at" not in columns:
            self._connection.execute(
                "ALTER TABLE jobs ADD COLUMN posted_at TEXT NOT NULL DEFAULT ''"
            )
        self._connection.commit()

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> JobRepository:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def remove_expired(self, *, now: datetime | None = None) -> int:
        rows = self._connection.execute(
            "SELECT id, deadline FROM jobs WHERE deadline != ''"
        ).fetchall()
        expired_ids = [
            row["id"] for row in rows if is_expired(row["deadline"], now=now)
        ]
        if not expired_ids:
            return 0
        placeholders = ",".join("?" for _ in expired_ids)
        with self._connection:
            self._connection.execute(
                f"DELETE FROM jobs WHERE id IN ({placeholders})", expired_ids
            )
        return len(expired_ids)

    def upsert_jobs(
        self, postings: Iterable[JobPosting], *, now: datetime | None = None
    ) -> dict[str, int]:
        self.remove_expired(now=now)
        counts = {"inserted": 0, "updated": 0, "filtered": 0, "duplicate": 0}
        seen_ids: set[tuple[str, str]] = set()
        seen_urls: set[str] = set()
        timestamp = (now or datetime.now(timezone.utc)).astimezone(
            timezone.utc
        ).isoformat()

        with self._connection:
            for candidate in postings:
                posting = clean_posting(candidate, now=now)
                if posting is None:
                    counts["filtered"] += 1
                    continue
                source_key = (posting.source, posting.source_id)
                if source_key in seen_ids or posting.apply_url in seen_urls:
                    counts["duplicate"] += 1
                    continue
                seen_ids.add(source_key)
                seen_urls.add(posting.apply_url)

                existing = self._connection.execute(
                    """
                    SELECT * FROM jobs
                    WHERE (source = ? AND source_id = ?) OR apply_url = ?
                    LIMIT 1
                    """,
                    (posting.source, posting.source_id, posting.apply_url),
                ).fetchone()
                values = (
                    posting.source,
                    posting.source_id,
                    posting.company,
                    posting.role,
                    posting.city,
                    posting.stipend,
                    posting.batch_year,
                    json.dumps(posting.skills, ensure_ascii=False),
                    posting.deadline,
                    posting.apply_url,
                    posting.source_url,
                    posting.description,
                    posting.posted_at,
                    timestamp,
                )
                if existing:
                    stored_values = tuple(
                        existing[column]
                        for column in (
                            "source",
                            "source_id",
                            "company",
                            "role",
                            "city",
                            "stipend",
                            "batch_year",
                            "skills_json",
                            "deadline",
                            "apply_url",
                            "source_url",
                            "description",
                            "posted_at",
                        )
                    )
                    if stored_values == values[:13]:
                        continue
                    self._connection.execute(
                        """
                        UPDATE jobs SET
                            source = ?, source_id = ?, company = ?, role = ?,
                            city = ?, stipend = ?, batch_year = ?, skills_json = ?,
                            deadline = ?, apply_url = ?, source_url = ?,
                            description = ?, posted_at = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (*values, existing["id"]),
                    )
                    counts["updated"] += 1
                else:
                    self._connection.execute(
                        """
                        INSERT INTO jobs (
                            source, source_id, company, role, city, stipend,
                            batch_year, skills_json, deadline, apply_url,
                            source_url, description, posted_at, created_at,
                            updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (*values[:-1], timestamp, timestamp),
                    )
                    counts["inserted"] += 1
        return counts

    def list_jobs(self, *, now: datetime | None = None) -> list[JobPosting]:
        self.remove_expired(now=now)
        rows = self._connection.execute(
            """
            SELECT source, source_id, company, role, city, stipend, batch_year,
                   skills_json, deadline, apply_url, source_url, description,
                   posted_at,
                   created_at
            FROM jobs
            ORDER BY created_at DESC, id DESC
            """
        ).fetchall()
        return [
            JobPosting(
                source=row["source"],
                source_id=row["source_id"],
                company=row["company"],
                role=row["role"],
                city=row["city"],
                stipend=row["stipend"],
                batch_year=row["batch_year"],
                skills=tuple(json.loads(row["skills_json"])),
                deadline=row["deadline"],
                apply_url=row["apply_url"],
                source_url=row["source_url"],
                description=row["description"],
                first_seen_at=row["created_at"],
                posted_at=row["posted_at"],
            )
            for row in rows
        ]
