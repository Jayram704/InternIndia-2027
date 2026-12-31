"""Pure job filtering logic shared by the dashboard and tests."""

from __future__ import annotations

from datetime import date
from typing import Iterable

from internindia.dates import local_date
from internindia.models import JobPosting


def filter_jobs(
    jobs: Iterable[JobPosting],
    *,
    search: str = "",
    cities: Iterable[str] = (),
    roles: Iterable[str] = (),
    sources: Iterable[str] = (),
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[JobPosting]:
    query = search.casefold().strip()
    city_filter = set(cities)
    role_filter = set(roles)
    source_filter = {source.casefold() for source in sources}
    filtered: list[JobPosting] = []

    for job in jobs:
        if city_filter and job.city not in city_filter:
            continue
        if role_filter and job.role not in role_filter:
            continue
        if source_filter and job.source.casefold() not in source_filter:
            continue
        if query and query not in " ".join(
            (job.company, job.role, job.city, job.description, *job.skills)
        ).casefold():
            continue
        if date_from is not None or date_to is not None:
            seen = local_date(job.first_seen_at)
            if seen is None:
                continue
            if date_from is not None and seen < date_from:
                continue
            if date_to is not None and seen > date_to:
                continue
        filtered.append(job)

    return filtered
