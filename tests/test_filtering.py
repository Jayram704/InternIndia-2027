from datetime import date

from internindia.filtering import filter_jobs
from test_cleaning import sample_posting


def test_filters_by_search_city_role_source_and_date() -> None:
    current = sample_posting(
        source="greenhouse",
        company="Acme",
        role="Backend Intern",
        city="Bengaluru",
        description="Python service",
        skills=("Python",),
        first_seen_at="2026-12-20T08:00:00+00:00",
    )
    older = sample_posting(
        source="lever",
        source_id="older",
        company="Other",
        role="Frontend Intern",
        city="Mumbai",
        apply_url="https://jobs.example/older",
        first_seen_at="2026-11-20T08:00:00+00:00",
    )

    result = filter_jobs(
        [current, older],
        search="python",
        cities=["Bengaluru"],
        roles=["Backend Intern"],
        sources=["GREENHOUSE"],
        date_from=date(2026, 12, 1),
        date_to=date(2026, 12, 31),
    )

    assert result == [current]


def test_unknown_dates_are_excluded_only_when_date_filter_is_active() -> None:
    undated = sample_posting(first_seen_at="")

    assert filter_jobs([undated]) == [undated]
    assert filter_jobs([undated], date_from=date(2026, 1, 1)) == []


def test_text_search_uses_title_company_and_skills_only() -> None:
    company_match = sample_posting(
        company="Python Labs",
        role="Operations Associate",
        city="Delhi",
        description="A role mentioning unrelated Kubernetes text.",
    )
    skill_match = sample_posting(
        source_id="skills",
        company="Acme",
        role="Operations Associate",
        city="Pune",
        apply_url="https://jobs.example/skills",
        skills=("Python",),
        description="Unrelated text",
    )

    assert filter_jobs([company_match, skill_match], search="Python") == [
        company_match,
        skill_match,
    ]
    assert filter_jobs([company_match], search="Kubernetes") == []
    assert filter_jobs([company_match], search="Delhi") == []
