"""Private local storage for reviewed profiles and LLM insight cache entries."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from internindia.profile import ResumeProfile


class PersonalRepository:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path)
        self._connection.row_factory = sqlite3.Row
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS candidate_profile (
                profile_id INTEGER PRIMARY KEY CHECK(profile_id = 1),
                content_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS match_insight_cache (
                cache_key TEXT PRIMARY KEY,
                focus_skills_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        self._connection.commit()

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> PersonalRepository:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def load_profile(self) -> ResumeProfile | None:
        row = self._connection.execute(
            "SELECT content_json FROM candidate_profile WHERE profile_id = 1"
        ).fetchone()
        if row is None:
            return None
        content = json.loads(row["content_json"])
        return ResumeProfile(
            name_to_redact=content["name_to_redact"],
            skills=tuple(content["skills"]),
            education=tuple(content["education"]),
            batch_year=content["batch_year"],
            projects=tuple(content["projects"]),
            redaction_terms=tuple(content["redaction_terms"]),
        )

    def save_profile(self, profile: ResumeProfile) -> None:
        content = {
            "name_to_redact": profile.name_to_redact,
            "skills": profile.skills,
            "education": profile.education,
            "batch_year": profile.batch_year,
            "projects": profile.projects,
            "redaction_terms": profile.redaction_terms,
        }
        timestamp = datetime.now(timezone.utc).isoformat()
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO candidate_profile (profile_id, content_json, updated_at)
                VALUES (1, ?, ?)
                ON CONFLICT(profile_id) DO UPDATE SET
                    content_json = excluded.content_json,
                    updated_at = excluded.updated_at
                """,
                (json.dumps(content, ensure_ascii=False), timestamp),
            )

    def get_cached_focus_skills(self, cache_key: str) -> tuple[str, ...] | None:
        row = self._connection.execute(
            "SELECT focus_skills_json FROM match_insight_cache WHERE cache_key = ?",
            (cache_key,),
        ).fetchone()
        if row is None:
            return None
        return tuple(json.loads(row["focus_skills_json"]))

    def cache_focus_skills(
        self, cache_key: str, focus_skills: tuple[str, ...]
    ) -> None:
        timestamp = datetime.now(timezone.utc).isoformat()
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO match_insight_cache (
                    cache_key, focus_skills_json, created_at
                ) VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    focus_skills_json = excluded.focus_skills_json,
                    created_at = excluded.created_at
                """,
                (cache_key, json.dumps(focus_skills, ensure_ascii=False), timestamp),
            )
