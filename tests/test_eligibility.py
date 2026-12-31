from internindia.eligibility import assess_job, filter_early_career
from test_cleaning import sample_posting


def test_internship_title_is_eligible_when_no_experience_requirement_is_listed() -> None:
    job = sample_posting(role="Backend Intern", description="Build Python services.")

    assessment = assess_job(job)

    assert assessment.status == "eligible"


def test_explicit_zero_to_one_year_role_is_eligible() -> None:
    job = sample_posting(
        role="Software Engineer",
        description="Required: 0-1 years of experience.",
    )

    assert assess_job(job).status == "eligible"


def test_description_fresher_and_no_experience_phrases_are_eligible() -> None:
    no_experience = sample_posting(
        role="Associate",
        description="No prior experience required.",
    )
    fresher_welcome = sample_posting(
        role="Associate",
        description="Freshers are welcome to apply.",
    )

    assert assess_job(no_experience).status == "eligible"
    assert assess_job(fresher_welcome).status == "eligible"


def test_required_experience_over_one_year_is_excluded() -> None:
    job = sample_posting(
        role="Software Engineering Intern",
        description="Applicants need 2+ years of experience.",
    )

    assessment = assess_job(job)

    assert assessment.status == "excluded"
    assert "exceeds" in assessment.reason


def test_industry_experience_and_over_one_year_upper_bound_are_excluded() -> None:
    jobs = (
        sample_posting(
            role="Engineering Intern",
            description="2 years of industry experience required.",
        ),
        sample_posting(
            role="Graduate Engineer",
            description="Up to 2 years of professional experience.",
        ),
    )

    assert all(assess_job(job).status == "excluded" for job in jobs)


def test_senior_lead_manager_and_level_two_three_titles_are_excluded() -> None:
    titles = (
        "Senior Software Engineer",
        "Engineering Lead",
        "Product Manager",
        "Software Engineer Level 2",
        "Developer III",
    )

    assert all(
        assess_job(sample_posting(role=title)).status == "excluded"
        for title in titles
    )


def test_unclear_and_preferred_experience_are_routed_to_needs_review() -> None:
    unclear = sample_posting(role="Software Engineer", description="Build products.")
    preferred = sample_posting(
        role="Engineering Intern",
        description="1 year of experience preferred.",
    )

    assert assess_job(unclear).status == "needs_review"
    assert assess_job(preferred).status == "needs_review"


def test_default_filter_is_eligible_and_needs_review_is_separate() -> None:
    eligible = sample_posting(role="Data Intern")
    review = sample_posting(
        source_id="review",
        role="Software Engineer",
        apply_url="https://jobs.example/review",
    )
    excluded = sample_posting(
        source_id="excluded",
        role="Senior Engineer",
        apply_url="https://jobs.example/excluded",
    )
    jobs = [eligible, review, excluded]

    assert filter_early_career(jobs) == [eligible]
    assert filter_early_career(jobs, "needs_review") == [review]
    assert filter_early_career(jobs, "both") == [eligible, review]
