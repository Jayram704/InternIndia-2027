"""Typed data structures shared by feed adapters and storage."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class JobPosting:
    source: str
    source_id: str
    company: str
    role: str
    city: str
    apply_url: str
    source_url: str
    stipend: str = ""
    batch_year: int | None = None
    skills: tuple[str, ...] = ()
    deadline: str = ""
    description: str = ""
    first_seen_at: str = ""
    posted_at: str = ""
