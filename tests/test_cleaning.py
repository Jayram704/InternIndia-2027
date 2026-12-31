from datetime import datetime, timezone

from internindia.cleaning import clean_posting, is_expired, is_fee_charging, plain_text
from internindia.models import JobPosting


def sample_posting(**overrides: object) -> JobPosting:
    values: dict[str, object] = {
        "source": "greenhouse",
        "source_id": "123",
        "company": " Example   Company ",
        "role": " Software Intern ",
        "city": " Bengaluru ",
        "apply_url": "https://boards.example/jobs/123/?utm_source=feed",
        "source_url": "https://boards.example",
        "description": "Build software",
    }
    values.update(overrides)
    return JobPosting(**values)  # type: ignore[arg-type]


def test_cleaning_normalizes_text_and_tracking_url() -> None:
    cleaned = clean_posting(sample_posting())

    assert cleaned is not None
    assert cleaned.company == "Example Company"
    assert cleaned.role == "Software Intern"
    assert cleaned.apply_url == "https://boards.example/jobs/123"


def test_rejects_non_web_url_and_fee_charging_post() -> None:
    assert clean_posting(sample_posting(apply_url="javascript:alert(1)")) is None
    assert clean_posting(
        sample_posting(description="Pay ₹500 to apply for this role.")
    ) is None
    assert not is_fee_charging("There is no application fee.")


def test_deadline_date_remains_valid_through_end_of_day_in_india() -> None:
    before_deadline = datetime(2026, 12, 31, 17, 59, tzinfo=timezone.utc)
    after_deadline = datetime(2026, 12, 31, 18, 31, tzinfo=timezone.utc)

    assert not is_expired("2026-12-31", now=before_deadline)
    assert is_expired("2026-12-31", now=after_deadline)
    assert clean_posting(
        sample_posting(deadline="2026-12-30"),
        now=datetime(2026, 12, 31, tzinfo=timezone.utc),
    ) is None


def test_html_is_stored_as_text() -> None:
    assert plain_text("<p>Apply <strong>today</strong></p>") == "Apply today"
    assert plain_text("&amp;lt;p&amp;gt;Deadline&amp;lt;/p&amp;gt;") == "Deadline"
