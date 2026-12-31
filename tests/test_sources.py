from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest

import internindia.sources as sources
from internindia.sources import (
    FeedError,
    adzuna_jobs,
    ashby_jobs,
    fetch_json,
    greenhouse_jobs,
    lever_jobs,
)


def test_greenhouse_maps_public_board_data() -> None:
    postings = greenhouse_jobs(
        "acme",
        "Acme",
        fetch=lambda _: {
            "jobs": [
                {
                    "id": 42,
                    "title": "Intern",
                    "location": {"name": "Pune"},
                    "absolute_url": "https://boards.greenhouse.io/acme/jobs/42",
                    "first_published": "2026-12-30T12:00:00Z",
                    "content": "<p>Build things</p>",
                }
            ]
        },
    )

    assert postings[0].source_id == "42"
    assert postings[0].city == "Pune"
    assert postings[0].description == "Build things"
    assert postings[0].posted_at == "2026-12-30T12:00:00Z"


def test_lever_maps_public_postings() -> None:
    postings = lever_jobs(
        "acme",
        "Acme",
        fetch=lambda _: [
            {
                "id": "l-42",
                "text": "Graduate Engineer",
                "categories": {"location": "Hyderabad"},
                "hostedUrl": "https://jobs.lever.co/acme/l-42",
                "createdAt": 1700000000000,
                "descriptionPlain": "Develop products",
            }
        ],
    )

    assert postings[0].role == "Graduate Engineer"
    assert postings[0].city == "Hyderabad"
    assert postings[0].apply_url.endswith("l-42")
    assert postings[0].posted_at == "2023-11-14T22:13:20+00:00"


def test_ashby_omits_unlisted_roles_and_maps_compensation() -> None:
    postings = ashby_jobs(
        "acme",
        "Acme",
        fetch=lambda _: {
            "jobs": [
                {
                    "title": "Listed intern",
                    "location": "Remote, India",
                    "isListed": True,
                    "jobUrl": "https://jobs.ashbyhq.com/acme/1",
                    "applyUrl": "https://jobs.ashbyhq.com/acme/1/application",
                    "publishedAt": "2026-12-30T12:00:00+00:00",
                    "compensation": {
                        "scrapeableCompensationSalarySummary": "₹4,00,000",
                    },
                },
                {
                    "title": "Unlisted",
                    "isListed": False,
                    "jobUrl": "https://jobs.ashbyhq.com/acme/2",
                },
            ]
        },
    )

    assert len(postings) == 1
    assert postings[0].stipend == "₹4,00,000"
    assert postings[0].posted_at == "2026-12-30T12:00:00+00:00"


def test_adzuna_uses_india_endpoint_and_does_not_store_credentials() -> None:
    requested: list[str] = []

    def fake_fetch(url: str) -> object:
        requested.append(url)
        return {
            "results": [
                {
                    "id": "a-42",
                    "title": "Intern",
                    "company": {"display_name": "Acme"},
                    "location": {"display_name": "Delhi"},
                    "salary_min": 200000,
                    "salary_max": 300000,
                    "created": "2026-12-30T12:00:00Z",
                    "redirect_url": "https://adzuna.example/job/42",
                }
            ]
        }

    postings = adzuna_jobs("private-id", "private-key", "intern", fetch=fake_fetch)

    assert urlsplit(requested[0]).path == "/v1/api/jobs/in/search/1"
    assert parse_qs(urlsplit(requested[0]).query)["what"] == ["intern"]
    assert postings[0].stipend == "₹200,000–₹300,000"
    assert "private" not in postings[0].source_url
    assert postings[0].posted_at == "2026-12-30T12:00:00Z"


def test_feed_errors_do_not_expose_request_query_credentials(monkeypatch) -> None:
    def fail_request(*_args, **_kwargs):
        raise HTTPError(
            "https://api.example/jobs?app_key=private-key",
            429,
            "rate limited",
            None,
            None,
        )

    monkeypatch.setattr(sources, "urlopen", fail_request)
    with pytest.raises(FeedError) as error:
        fetch_json("https://api.example/jobs?app_key=private-key")

    assert "private-key" not in str(error.value)
    assert "api.example/jobs" in str(error.value)
