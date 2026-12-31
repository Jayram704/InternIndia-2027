"""Streamlit dashboard for searching jobs and tracking local statuses."""

from __future__ import annotations

import hashlib
import os
from datetime import date

from dotenv import load_dotenv
import streamlit as st

from internindia.dates import local_date
from internindia.filtering import filter_jobs
from internindia.models import JobPosting
from internindia.status_storage import JOB_STATUSES, StatusRepository
from internindia.storage import JobRepository

load_dotenv()


def _status_key(apply_url: str) -> str:
    digest = hashlib.sha256(apply_url.encode("utf-8")).hexdigest()[:16]
    return f"job_status_{digest}"


def save_status(apply_url: str, widget_key: str) -> None:
    database_path = os.getenv(
        "INTERNINDIA_STATUS_DB_PATH", "data/personal-status.sqlite3"
    )
    with StatusRepository(database_path) as repository:
        repository.set_status(apply_url, str(st.session_state[widget_key]))


def _date_bounds(jobs: list[JobPosting]) -> tuple[date, date] | None:
    dates = [
        parsed
        for job in jobs
        if (parsed := local_date(job.first_seen_at)) is not None
    ]
    if not dates:
        return None
    return min(dates), max(max(dates), date.today())


def render_dashboard() -> None:
    st.set_page_config(page_title="InternIndia 2027", page_icon=":material/work:")
    st.title("InternIndia 2027")
    st.caption(
        "Public job listings and your local application statuses. "
        "Age is time since this tracker first collected the job."
    )

    jobs_database = os.getenv("INTERNINDIA_DB_PATH", "data/internindia.sqlite3")
    status_database = os.getenv(
        "INTERNINDIA_STATUS_DB_PATH", "data/personal-status.sqlite3"
    )
    with JobRepository(jobs_database) as repository:
        jobs = repository.list_jobs()
    with StatusRepository(status_database) as repository:
        stored_statuses = repository.get_statuses()

    cities = sorted({job.city for job in jobs if job.city}, key=str.casefold)
    roles = sorted({job.role for job in jobs if job.role}, key=str.casefold)
    sources = sorted({job.source for job in jobs if job.source}, key=str.casefold)

    with st.sidebar:
        st.header("Find jobs")
        query = st.text_input("Search jobs", type="search", key="job_search")
        selected_cities = st.multiselect("City", cities, key="job_cities")
        selected_roles = st.multiselect("Role", roles, key="job_roles")
        selected_sources = st.multiselect("Source", sources, key="job_sources")
        bounds = _date_bounds(jobs)
        selected_range: tuple[date | None, date | None] = (None, None)
        if bounds:
            selected = st.date_input(
                "Date added",
                value=bounds,
                min_value=bounds[0],
                max_value=bounds[1],
                key="job_date_range",
            )
            if isinstance(selected, tuple):
                selected_range = (
                    selected[0] if selected else None,
                    selected[1] if len(selected) > 1 else None,
                )

    filtered = filter_jobs(
        jobs,
        search=query,
        cities=selected_cities,
        roles=selected_roles,
        sources=selected_sources,
        date_from=selected_range[0],
        date_to=selected_range[1],
    )
    st.metric("Matching jobs", len(filtered), border=True)
    if not filtered:
        st.info(
            "No matching jobs yet. Configure public sources, then run "
            "`uv run python -m internindia collect --write`."
        )
        return

    for job in filtered:
        with st.container(border=True):
            st.text(f"{job.role} — {job.company}")
            details = " · ".join(
                value
                for value in (job.city, job.stipend or "Not disclosed", job.source)
                if value
            )
            st.text(details)
            widget_key = _status_key(job.apply_url)
            st.selectbox(
                "Status",
                JOB_STATUSES,
                index=JOB_STATUSES.index(
                    stored_statuses.get(job.apply_url, "saved")
                ),
                key=widget_key,
                on_change=save_status,
                args=(job.apply_url, widget_key),
            )
            st.link_button("Open application", job.apply_url)


def main() -> None:
    render_dashboard()


if __name__ == "__main__":
    main()
