"""Read-only adapters for documented public job feeds."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

from internindia.cleaning import plain_text
from internindia.models import JobPosting

JsonFetcher = Callable[[str], object]
_MAX_RESPONSE_BYTES = 10 * 1024 * 1024


class FeedError(RuntimeError):
    """A public job feed could not be fetched or parsed."""


def fetch_json(url: str) -> object:
    parts = urlsplit(url)
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "InternIndia2027/0.1 (+https://github.com/)",
        },
    )
    try:
        with urlopen(request, timeout=20) as response:
            body = response.read(_MAX_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        raise FeedError(
            f"HTTP {exc.code} from {parts.hostname}{parts.path}"
        ) from exc
    except URLError as exc:
        raise FeedError(f"Could not reach {parts.hostname}{parts.path}: {exc.reason}") from exc
    if len(body) > _MAX_RESPONSE_BYTES:
        raise FeedError(f"Response from {parts.hostname}{parts.path} exceeded 10 MiB")
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise FeedError(f"Invalid JSON from {parts.hostname}{parts.path}") from exc


def _dict(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _posted_at(value: object) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)) and value > 0:
        return datetime.fromtimestamp(value / 1000, timezone.utc).isoformat()
    return ""


def _nonempty_dicts(value: object) -> Iterable[dict[str, object]]:
    if isinstance(value, list):
        return (_dict(item) for item in value)
    return ()


def greenhouse_jobs(
    board_id: str,
    company: str,
    *,
    fetch: JsonFetcher = fetch_json,
) -> list[JobPosting]:
    board_path = quote(board_id, safe="")
    url = (
        f"https://boards-api.greenhouse.io/v1/boards/{board_path}/jobs"
        "?content=true"
    )
    payload = _dict(fetch(url))
    result: list[JobPosting] = []
    for item in _nonempty_dicts(payload.get("jobs")):
        location = _dict(item.get("location"))
        result.append(
            JobPosting(
                source="greenhouse",
                source_id=str(item.get("id", "")),
                company=company,
                role=_text(item.get("title")),
                city=_text(location.get("name")),
                apply_url=_text(item.get("absolute_url")),
                source_url=f"https://boards.greenhouse.io/{board_path}",
                posted_at=_text(item.get("first_published")),
                deadline=_text(item.get("application_deadline")),
                description=plain_text(_text(item.get("content"))),
            )
        )
    return result


def lever_jobs(
    site: str,
    company: str,
    *,
    fetch: JsonFetcher = fetch_json,
) -> list[JobPosting]:
    site_path = quote(site, safe="")
    url = f"https://api.lever.co/v0/postings/{site_path}?mode=json"
    payload = fetch(url)
    result: list[JobPosting] = []
    for item in _nonempty_dicts(payload):
        categories = _dict(item.get("categories"))
        description = _text(item.get("descriptionPlain")) or plain_text(
            _text(item.get("description"))
        )
        result.append(
            JobPosting(
                source="lever",
                source_id=_text(item.get("id")),
                company=company,
                role=_text(item.get("text")),
                city=_text(categories.get("location")),
                apply_url=_text(item.get("hostedUrl")) or _text(item.get("applyUrl")),
                source_url=f"https://jobs.lever.co/{site_path}",
                posted_at=_posted_at(item.get("createdAt")),
                deadline=_text(item.get("deadline")),
                description=description,
            )
        )
    return result


def ashby_jobs(
    board_id: str,
    company: str,
    *,
    fetch: JsonFetcher = fetch_json,
) -> list[JobPosting]:
    url = (
        "https://api.ashbyhq.com/posting-api/job-board/"
        f"{quote(board_id, safe='')}?includeCompensation=true"
    )
    payload = _dict(fetch(url))
    result: list[JobPosting] = []
    for item in _nonempty_dicts(payload.get("jobs")):
        if item.get("isListed") is False:
            continue
        job_url = _text(item.get("jobUrl")) or _text(item.get("applyUrl"))
        compensation = _dict(item.get("compensation"))
        stipend = _text(compensation.get("scrapeableCompensationSalarySummary"))
        if not stipend:
            stipend = _text(compensation.get("compensationTierSummary"))
        result.append(
            JobPosting(
                source="ashby",
                source_id=job_url,
                company=company,
                role=_text(item.get("title")),
                city=_text(item.get("location")),
                apply_url=_text(item.get("applyUrl")) or job_url,
                source_url=f"https://jobs.ashbyhq.com/{quote(board_id, safe='')}",
                stipend=stipend,
                posted_at=_text(item.get("publishedAt")),
                deadline=_text(item.get("applicationDeadline")),
                description=_text(item.get("descriptionPlain"))
                or plain_text(_text(item.get("descriptionHtml"))),
            )
        )
    return result


def adzuna_jobs(
    app_id: str,
    app_key: str,
    search_term: str,
    *,
    fetch: JsonFetcher = fetch_json,
) -> list[JobPosting]:
    params = urlencode(
        {
            "app_id": app_id,
            "app_key": app_key,
            "results_per_page": 50,
            "what": search_term,
            "content-type": "application/json",
        }
    )
    url = f"https://api.adzuna.com/v1/api/jobs/in/search/1?{params}"
    payload = _dict(fetch(url))
    result: list[JobPosting] = []
    for item in _nonempty_dicts(payload.get("results")):
        company = _dict(item.get("company"))
        location = _dict(item.get("location"))
        salary_min = item.get("salary_min")
        salary_max = item.get("salary_max")
        if isinstance(salary_min, (int, float)) and isinstance(salary_max, (int, float)):
            stipend = f"₹{salary_min:,.0f}–₹{salary_max:,.0f}"
        elif isinstance(salary_min, (int, float)):
            stipend = f"From ₹{salary_min:,.0f}"
        elif isinstance(salary_max, (int, float)):
            stipend = f"Up to ₹{salary_max:,.0f}"
        else:
            stipend = ""
        result.append(
            JobPosting(
                source="adzuna",
                source_id=str(item.get("id", "")),
                company=_text(company.get("display_name")),
                role=_text(item.get("title")),
                city=_text(location.get("display_name")),
                apply_url=_text(item.get("redirect_url")),
                source_url="https://developer.adzuna.com/docs/search",
                stipend=stipend,
                posted_at=_text(item.get("created")),
                description=_text(item.get("description")),
            )
        )
    return result
