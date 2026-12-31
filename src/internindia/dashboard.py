"""Streamlit dashboard for searching jobs and tracking local statuses."""

from __future__ import annotations

import hashlib
import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
import streamlit as st

from internindia.dates import local_date
from internindia.eligibility import assess_job, filter_early_career
from internindia.filtering import filter_jobs
from internindia.matching import (
    CrewAIInsightProvider,
    MatchResult,
    MatchingError,
    match_jobs,
)
from internindia.models import JobPosting
from internindia.personal_storage import PersonalRepository
from internindia.profile import (
    ResumeExtractionError,
    ResumeProfile,
    extract_resume_text,
    profile_from_reviewed_fields,
    profile_from_text,
)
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


def _posted_date(job: JobPosting) -> str:
    parsed = local_date(job.posted_at)
    return parsed.isoformat() if parsed is not None else "Not disclosed"


def _profile_text(items: tuple[str, ...]) -> str:
    return "\n".join(items)


def _set_profile_form(profile: ResumeProfile) -> None:
    st.session_state["profile_name_to_redact"] = profile.name_to_redact
    st.session_state["profile_skills"] = ", ".join(profile.skills)
    st.session_state["profile_education"] = _profile_text(profile.education)
    st.session_state["profile_batch_year"] = (
        str(profile.batch_year) if profile.batch_year is not None else ""
    )
    st.session_state["profile_projects"] = _profile_text(profile.projects)
    st.session_state["profile_redaction_terms"] = profile.redaction_terms


def _top_k_default() -> int:
    raw_value = os.getenv("INTERNINDIA_LLM_TOP_MATCHES", "10")
    try:
        value = int(raw_value)
    except ValueError:
        st.error("INTERNINDIA_LLM_TOP_MATCHES must be an integer from 0 to 50.")
        return 0
    if not 0 <= value <= 50:
        st.error("INTERNINDIA_LLM_TOP_MATCHES must be between 0 and 50.")
        return 0
    return value


def render_resume_matching(jobs: list[JobPosting]) -> dict[str, MatchResult]:
    st.header("Resume matching")
    st.caption(
        "Resume parsing stays local. Review and save the extracted profile before "
        "scores are shown; experience is never inferred."
    )

    personal_database = os.getenv(
        "INTERNINDIA_PERSONAL_DB_PATH", "data/personal-profile.sqlite3"
    )
    with PersonalRepository(personal_database) as repository:
        saved_profile = repository.load_profile()

    resume_directory = Path(os.getenv("INTERNINDIA_RESUME_DIR", "resumes"))
    try:
        resume_files = sorted(
            (
                path
                for path in resume_directory.iterdir()
                if path.is_file() and path.suffix.casefold() in {".pdf", ".docx"}
            ),
            key=lambda path: path.name.casefold(),
        )
    except FileNotFoundError:
        resume_files = []
    except OSError as error:
        st.error(f"Could not read the local resume folder: {error}")
        resume_files = []

    if resume_files:
        selected_resume = st.selectbox(
            "Local resume file",
            resume_files,
            format_func=lambda path: path.name,
            key="selected_resume_file",
        )
        if st.button("Extract profile for review", key="extract_resume_profile"):
            try:
                extracted = profile_from_text(extract_resume_text(selected_resume))
            except ResumeExtractionError as error:
                st.error(str(error))
            else:
                _set_profile_form(extracted)
                st.rerun()
    else:
        st.caption(
            f"Place a PDF or DOCX resume in `{resume_directory}` "
            "to extract a profile."
        )

    if saved_profile is not None:
        defaults = saved_profile
    else:
        defaults = ResumeProfile()
    form_defaults = {
        "profile_name_to_redact": defaults.name_to_redact,
        "profile_skills": ", ".join(defaults.skills),
        "profile_education": _profile_text(defaults.education),
        "profile_batch_year": (
            str(defaults.batch_year) if defaults.batch_year is not None else ""
        ),
        "profile_projects": _profile_text(defaults.projects),
        "profile_redaction_terms": defaults.redaction_terms,
    }
    for key, value in form_defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    with st.form("review_resume_profile"):
        st.text_input(
            "Name to redact before any LLM call",
            key="profile_name_to_redact",
        )
        st.text_area(
            "Skills (comma- or newline-separated)",
            key="profile_skills",
        )
        st.text_area("Education", key="profile_education")
        st.text_input("Batch year", key="profile_batch_year")
        st.text_area("Projects", key="profile_projects")
        save_profile = st.form_submit_button("Save reviewed profile locally")

    if save_profile:
        try:
            reviewed_profile = profile_from_reviewed_fields(
                name_to_redact=st.session_state["profile_name_to_redact"],
                skills_text=st.session_state["profile_skills"],
                education_text=st.session_state["profile_education"],
                batch_year_text=st.session_state["profile_batch_year"],
                projects_text=st.session_state["profile_projects"],
                redaction_terms=tuple(
                    st.session_state["profile_redaction_terms"]
                ),
            )
        except ValueError as error:
            st.error(str(error))
        else:
            with PersonalRepository(personal_database) as repository:
                repository.save_profile(reviewed_profile)
            saved_profile = reviewed_profile
            st.session_state.pop("match_ai_results", None)
            st.session_state.pop("match_ai_run_key", None)
            st.success("Reviewed profile saved to the local personal database.")

    if saved_profile is None:
        st.info("Save a reviewed profile to enable job scores.")
        return {}

    st.caption(
        "The rule-based score compares explicit skill terms and batch-year "
        "eligibility only. It does not claim experience or guarantee eligibility."
    )
    default_model = os.getenv("INTERNINDIA_MATCH_MODEL", "")
    if "match_model" not in st.session_state:
        st.session_state["match_model"] = default_model
    if "match_top_k" not in st.session_state:
        st.session_state["match_top_k"] = _top_k_default()
    model = st.text_input("CrewAI model (optional)", key="match_model").strip()
    top_k = int(
        st.number_input(
            "Maximum top matches sent to CrewAI",
            min_value=0,
            max_value=50,
            step=1,
            key="match_top_k",
        )
    )
    if not model:
        st.caption(
            "CrewAI is disabled until a model is configured. Rule-based scores "
            "remain available without an API key."
        )
    run_key = f"{saved_profile!r}|{model}|{top_k}"
    if st.button(
        "Run CrewAI on top matches",
        disabled=not model or top_k == 0,
        key="run_resume_matcher",
    ):
        try:
            with PersonalRepository(personal_database) as repository:
                enriched = match_jobs(
                    saved_profile,
                    jobs,
                    provider=CrewAIInsightProvider(model),
                    cache=repository,
                    model=model,
                    top_k=top_k,
                )
        except MatchingError as error:
            st.error(f"CrewAI matching failed: {error}")
        else:
            st.session_state["match_ai_results"] = {
                result.job.apply_url: result.ai_focus_skills
                for result in enriched
                if result.ai_focus_skills
            }
            st.session_state["match_ai_run_key"] = run_key
            st.success("CrewAI reviewed only the configured top matches.")

    results = match_jobs(saved_profile, jobs)
    if st.session_state.get("match_ai_run_key") == run_key:
        ai_results = st.session_state.get("match_ai_results", {})
        results = [
            MatchResult(
                job=result.job,
                score=result.score,
                matched_skills=result.matched_skills,
                missing_skills=result.missing_skills,
                eligibility_concerns=result.eligibility_concerns,
                explanation=result.explanation,
                ai_focus_skills=tuple(ai_results.get(result.job.apply_url, ())),
            )
            for result in results
        ]
    return {result.job.apply_url: result for result in results}


def render_dashboard() -> None:
    st.set_page_config(page_title="InternIndia 2027", page_icon=":material/work:")
    st.title("InternIndia 2027")
    st.caption(
        "Public job listings and your local application statuses. Posted dates "
        "come from the source when available; otherwise they are not disclosed."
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
        early_career_label = st.segmented_control(
            "Early-career listings",
            ["Eligible", "Needs review", "Both"],
            default="Eligible",
            key="early_career_filter",
        )
        early_career_view = {
            "Eligible": "eligible",
            "Needs review": "needs_review",
            "Both": "both",
        }.get(early_career_label or "Eligible", "eligible")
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

    assessments = {job.apply_url: assess_job(job) for job in jobs}
    eligible_count = sum(
        assessment.status == "eligible" for assessment in assessments.values()
    )
    review_count = sum(
        assessment.status == "needs_review" for assessment in assessments.values()
    )
    early_career_jobs = filter_early_career(jobs, early_career_view)
    filtered = filter_jobs(
        early_career_jobs,
        search=query,
        cities=selected_cities,
        roles=selected_roles,
        sources=selected_sources,
        date_from=selected_range[0],
        date_to=selected_range[1],
    )
    st.caption(
        f"{eligible_count} eligible · {review_count} need review. "
        "Senior, lead, manager, and level 2/3 titles are excluded."
    )
    match_candidates = filter_early_career(jobs, "both")
    match_results = render_resume_matching(match_candidates)
    sort_options = ["Newest"]
    if match_results:
        sort_options.extend(
            ["Match score (high to low)", "Match score (low to high)"]
        )
    sort_by = st.selectbox("Sort jobs by", sort_options, key="job_sort")
    if sort_by == "Match score (high to low)":
        filtered.sort(
            key=lambda job: match_results[job.apply_url].score,
            reverse=True,
        )
    elif sort_by == "Match score (low to high)":
        filtered.sort(key=lambda job: match_results[job.apply_url].score)

    companies_remaining = len({job.company.casefold() for job in filtered})
    with st.container(horizontal=True):
        st.metric("Jobs remaining", len(filtered), border=True)
        st.metric("Companies remaining", companies_remaining, border=True)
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
            st.caption(details)
            match = match_results.get(job.apply_url)
            widget_key = _status_key(job.apply_url)
            with st.container(horizontal=True, vertical_alignment="center"):
                st.caption(
                    f"Match: {match.score}/100" if match else "Match: not scored"
                )
                st.caption(f"Posted: {_posted_date(job)}")
                st.link_button("Apply", job.apply_url)
                st.selectbox(
                    "Application status",
                    JOB_STATUSES,
                    index=JOB_STATUSES.index(
                        stored_statuses.get(job.apply_url, "not saved")
                    ),
                    key=widget_key,
                    on_change=save_status,
                    args=(job.apply_url, widget_key),
                    label_visibility="collapsed",
                )
            if match is not None:
                details = (
                    f"{match.explanation} Matched: "
                    f"{', '.join(match.matched_skills) or 'none'}; missing: "
                    f"{', '.join(match.missing_skills) or 'none'}."
                )
                if match.eligibility_concerns:
                    details += " " + " ".join(match.eligibility_concerns)
                if match.ai_focus_skills:
                    details += (
                        " CrewAI focus: " + ", ".join(match.ai_focus_skills) + "."
                    )
                st.caption(details)


def main() -> None:
    render_dashboard()


if __name__ == "__main__":
    main()
