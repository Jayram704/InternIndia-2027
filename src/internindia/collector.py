"""Configured public-feed collection and dry-run orchestration."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv

from internindia.models import JobPosting
from internindia.sources import (
    JsonFetcher,
    adzuna_jobs,
    ashby_jobs,
    greenhouse_jobs,
    lever_jobs,
)
from internindia.storage import JobRepository

logger = logging.getLogger(__name__)

_DEFAULT_GREENHOUSE_BOARDS = "enterpret=Enterpret,instawork=Instawork"
_DEFAULT_LEVER_SITES = "Wayground=Wayground"
_DEFAULT_ASHBY_BOARDS = "sarvam=Sarvam,span=SPAN"


class ConfigurationError(ValueError):
    """Invalid or incomplete source configuration."""


@dataclass(frozen=True, slots=True)
class CollectionConfig:
    database_path: str
    greenhouse_boards: tuple[tuple[str, str], ...]
    lever_sites: tuple[tuple[str, str], ...]
    ashby_boards: tuple[tuple[str, str], ...]
    adzuna_app_id: str
    adzuna_app_key: str
    adzuna_search_terms: tuple[str, ...]
    dry_run: bool


def _parse_boards(value: str, field: str) -> tuple[tuple[str, str], ...]:
    entries: list[tuple[str, str]] = []
    for entry in value.split(","):
        if not entry.strip():
            continue
        identifier, separator, company = entry.partition("=")
        identifier, company = identifier.strip(), company.strip()
        if not separator or not identifier or not company:
            raise ConfigurationError(
                f"{field} entries must use board-id=Company Name format"
            )
        entries.append((identifier, company))
    return tuple(entries)


def load_config() -> CollectionConfig:
    load_dotenv()
    app_id = os.getenv("ADZUNA_APP_ID", "").strip()
    app_key = os.getenv("ADZUNA_APP_KEY", "").strip()
    if bool(app_id) != bool(app_key):
        raise ConfigurationError(
            "Set both ADZUNA_APP_ID and ADZUNA_APP_KEY, or leave both blank"
        )
    terms = tuple(
        term.strip()
        for term in os.getenv(
            "ADZUNA_SEARCH_TERMS", "intern,fresher,graduate,entry level"
        ).split(",")
        if term.strip()
    )
    return CollectionConfig(
        database_path=os.getenv(
            "INTERNINDIA_DB_PATH", "data/internindia.sqlite3"
        ).strip(),
        greenhouse_boards=_parse_boards(
            os.getenv("GREENHOUSE_BOARDS", _DEFAULT_GREENHOUSE_BOARDS),
            "GREENHOUSE_BOARDS",
        ),
        lever_sites=_parse_boards(
            os.getenv("LEVER_SITES", _DEFAULT_LEVER_SITES), "LEVER_SITES"
        ),
        ashby_boards=_parse_boards(
            os.getenv("ASHBY_BOARDS", _DEFAULT_ASHBY_BOARDS), "ASHBY_BOARDS"
        ),
        adzuna_app_id=app_id,
        adzuna_app_key=app_key,
        adzuna_search_terms=terms,
        dry_run=os.getenv("INTERNINDIA_DRY_RUN", "true").strip().lower()
        not in {"0", "false", "no", "off"},
    )


def collect_postings(
    config: CollectionConfig, *, fetch: JsonFetcher
) -> list[JobPosting]:
    if bool(config.adzuna_app_id) != bool(config.adzuna_app_key):
        raise ConfigurationError(
            "Set both ADZUNA_APP_ID and ADZUNA_APP_KEY, or leave both blank"
        )
    postings: list[JobPosting] = []
    for board_id, company in config.greenhouse_boards:
        postings.extend(greenhouse_jobs(board_id, company, fetch=fetch))
    for site, company in config.lever_sites:
        postings.extend(lever_jobs(site, company, fetch=fetch))
    for board_id, company in config.ashby_boards:
        postings.extend(ashby_jobs(board_id, company, fetch=fetch))
    if config.adzuna_app_id and config.adzuna_app_key:
        for term in config.adzuna_search_terms:
            postings.extend(
                adzuna_jobs(
                    config.adzuna_app_id,
                    config.adzuna_app_key,
                    term,
                    fetch=fetch,
                )
            )
    return postings


def run_collection(
    config: CollectionConfig,
    *,
    dry_run: bool | None = None,
    fetch: JsonFetcher,
    repository_factory: Callable[[str | Path], JobRepository] = JobRepository,
) -> dict[str, int]:
    postings = collect_postings(config, fetch=fetch)
    should_dry_run = config.dry_run if dry_run is None else dry_run
    if should_dry_run:
        logger.info("Dry run: found %d postings; database was not changed", len(postings))
        return {
            "fetched": len(postings),
            "inserted": 0,
            "updated": 0,
            "filtered": 0,
            "duplicate": 0,
        }

    with repository_factory(config.database_path) as repository:
        counts = repository.upsert_jobs(postings)
    return {"fetched": len(postings), **counts}
