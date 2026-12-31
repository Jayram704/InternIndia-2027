"""Deterministic validation and eligibility checks for untrusted feed data."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date, datetime, time, timezone
from html import unescape
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

from internindia.models import JobPosting
from internindia.skills import extract_skill_terms

_INDIA_TZ = ZoneInfo("Asia/Kolkata")
_FEE_PATTERNS = (
    re.compile(
        r"\b(?:application|registration|training|placement|interview)\s+fee\b"
        r".{0,50}(?:₹\s*\d|rs\.?\s*\d|inr\s*\d|"
        r"\b(?:required|pay|paid|must\s+pay)\b)",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bpay\s+(?:₹|rs\.?|inr)?\s*\d[\d,]*\s+"
        r"(?:to|for)\s+(?:apply|register|interview|training)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:refundable\s+)?security\s+deposit\b.{0,50}"
        r"(?:₹\s*\d|rs\.?\s*\d|inr\s*\d|\b(?:required|pay|paid|must\s+pay)\b)",
        re.IGNORECASE,
    ),
)
_TRACKING_PARAMETERS = {"fbclid", "gclid"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def plain_text(value: str) -> str:
    """Convert provider HTML to text without interpreting its contents."""
    extractor = _TextExtractor()
    decoded = value
    for _ in range(2):
        decoded = unescape(decoded)
    extractor.feed(decoded)
    extractor.close()
    return " ".join(" ".join(extractor.parts).split())


def canonicalize_url(value: str) -> str:
    candidate = value.strip()
    parts = urlsplit(candidate)
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        return ""
    if parts.username or parts.password:
        return ""
    hostname = parts.hostname.lower()
    if parts.port:
        hostname = f"{hostname}:{parts.port}"
    path = parts.path.rstrip("/") or "/"
    query = [
        (key, item)
        for key, item in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
        and key.lower() not in _TRACKING_PARAMETERS
    ]
    return urlunsplit((parts.scheme.lower(), hostname, path, urlencode(sorted(query)), ""))


def _deadline_datetime(value: str) -> datetime | None:
    candidate = value.strip()
    if not candidate:
        return None
    try:
        parsed_date = date.fromisoformat(candidate)
    except ValueError:
        parsed_date = None
    if parsed_date is not None:
        return datetime.combine(parsed_date, time.max, tzinfo=_INDIA_TZ)
    try:
        parsed = datetime.fromisoformat(candidate.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=_INDIA_TZ)
    return parsed


def is_expired(
    deadline: str, *, now: datetime | None = None
) -> bool:
    parsed = _deadline_datetime(deadline)
    if parsed is None:
        return False
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return parsed <= current


def is_fee_charging(description: str) -> bool:
    return any(pattern.search(description) for pattern in _FEE_PATTERNS)


def clean_posting(
    posting: JobPosting, *, now: datetime | None = None
) -> JobPosting | None:
    """Normalize required text and reject unsafe, expired, or fee-charging jobs."""
    company = " ".join(posting.company.split())
    role = " ".join(posting.role.split())
    city = " ".join(posting.city.split())
    source_id = posting.source_id.strip()
    apply_url = canonicalize_url(posting.apply_url)
    description = " ".join(posting.description.split())

    if not all((posting.source.strip(), source_id, company, role, apply_url)):
        return None
    if is_expired(posting.deadline, now=now):
        return None
    if is_fee_charging(f"{role}\n{description}"):
        return None

    skills = tuple(
        dict.fromkeys(
            (
                *(
                    " ".join(skill.split())
                    for skill in posting.skills
                    if skill.strip()
                ),
                *extract_skill_terms(f"{role}\n{description}"),
            )
        )
    )
    return replace(
        posting,
        source=posting.source.strip().lower(),
        source_id=source_id,
        company=company,
        role=role,
        city=city,
        apply_url=apply_url,
        source_url=posting.source_url.strip(),
        stipend=" ".join(posting.stipend.split()),
        deadline=posting.deadline.strip(),
        description=description,
        posted_at=posting.posted_at.strip(),
        skills=skills,
    )
