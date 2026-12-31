"""Conservative classification of early-career job listings."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Literal

from internindia.models import JobPosting

EligibilityStatus = Literal["eligible", "needs_review", "excluded"]
EarlyCareerView = Literal["eligible", "needs_review", "both"]

_EXCLUDED_TITLE_RE = re.compile(
    r"\b(?:senior|sr\.?|lead|manager)\b"
    r"|\b(?:level|lvl)\s*(?:2|3|ii|iii)\b"
    r"|\bl\s*(?:2|3)\b"
    r"|\b(?:engineer|developer|analyst|designer|scientist|consultant|"
    r"specialist|architect|sde|swe)\s*(?:2|3|ii|iii)\b"
    r"|\b(?:ii|iii)\s*$",
    re.IGNORECASE,
)
_EARLY_TITLE_RE = re.compile(
    r"\b(?:intern(?:ship)?|freshers?|junior|jr\.?|entry[- ]level|"
    r"early[- ]career|graduate|new grad|trainee|apprentice(?:ship)?)\b",
    re.IGNORECASE,
)
_NUMBER = r"\d+(?:\.\d+)?"
_YEARS = r"(?:years?|yrs?)(?:['’]s?)?"
_EXPERIENCE_NOUN = r"(?:experience|exp\.?)"
_EXPERIENCE_ADJECTIVE = (
    r"(?:(?:relevant|related|industry|professional|work)\s+)?"
)
_RANGE_RE = re.compile(
    rf"\b(?P<minimum>{_NUMBER})\s*(?:-|–|—|to)\s*(?P<maximum>{_NUMBER})"
    rf"\s*{_YEARS}\s*(?:of\s+)?{_EXPERIENCE_ADJECTIVE}"
    rf"{_EXPERIENCE_NOUN}\b",
    re.IGNORECASE,
)
_PLUS_RE = re.compile(
    rf"\b(?P<minimum>{_NUMBER})\s*\+\s*{_YEARS}"
    rf"\s*(?:of\s+)?{_EXPERIENCE_ADJECTIVE}{_EXPERIENCE_NOUN}\b",
    re.IGNORECASE,
)
_POINT_RE = re.compile(
    rf"\b(?P<years>{_NUMBER})\s*{_YEARS}"
    rf"\s*(?:of\s+)?{_EXPERIENCE_ADJECTIVE}{_EXPERIENCE_NOUN}\b",
    re.IGNORECASE,
)
_UP_TO_RE = re.compile(
    rf"\b(?:up to|less than|under)\s+(?P<maximum>{_NUMBER})\s*{_YEARS}"
    rf"\s*(?:of\s+)?{_EXPERIENCE_ADJECTIVE}{_EXPERIENCE_NOUN}\b",
    re.IGNORECASE,
)
_REQUIRED_RE = re.compile(
    r"\b(?:required|must have|minimum|at least|mandatory)\b", re.IGNORECASE
)
_PREFERRED_RE = re.compile(
    r"\b(?:preferred|nice[- ]to[- ]have|a plus|bonus|optional)\b",
    re.IGNORECASE,
)
_EXPERIENCE_MENTION_RE = re.compile(
    rf"\b(?:prior|previous|professional|work)\s+{_EXPERIENCE_NOUN}\b"
    r".{0,35}\b(?:required|must|minimum|mandatory)\b"
    r"|\b(?:required|must|minimum|mandatory)\b.{0,35}"
    rf"\b(?:prior|previous|professional|work)?\s*{_EXPERIENCE_NOUN}\b"
    rf"|\b{_NUMBER}\s*{_YEARS}\b.{{0,35}}\b{_EXPERIENCE_NOUN}\b"
    rf"|\b{_EXPERIENCE_NOUN}\b.{{0,35}}\b{_NUMBER}\s*{_YEARS}\b",
    re.IGNORECASE,
)
_NO_EXPERIENCE_REQUIRED_RE = re.compile(
    r"\b(?:no|zero|without)\s+(?:prior|previous|professional)?\s*"
    r"experience\s+(?:is\s+)?(?:required|needed)\b"
    r"|\bexperience\s+(?:is\s+)?not\s+(?:required|needed)\b",
    re.IGNORECASE,
)
_FRESHER_DESCRIPTION_RE = re.compile(
    r"\bfreshers?\b.{0,35}\b(?:welcome|eligible|can apply|may apply)\b"
    r"|\b(?:welcome|eligible)\b.{0,35}\bfreshers?\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class EligibilityAssessment:
    status: EligibilityStatus
    reason: str


def assess_job(job: JobPosting) -> EligibilityAssessment:
    """Keep obvious senior jobs out and route uncertain experience to review."""
    title = job.role.strip()
    if _EXCLUDED_TITLE_RE.search(title):
        return EligibilityAssessment(
            "excluded", "Title indicates a senior, lead, manager, or level 2/3 role."
        )

    description = job.description
    if _NO_EXPERIENCE_REQUIRED_RE.search(description):
        return EligibilityAssessment(
            "eligible", "The description explicitly says experience is not required."
        )
    experience = _experience_requirement(description)
    if experience is not None:
        minimum, maximum, required = experience
        if not required:
            return EligibilityAssessment(
                "needs_review", "Experience is described as preferred or optional."
            )
        if minimum > 1 or (maximum is not None and maximum > 1):
            return EligibilityAssessment(
                "excluded", "Required experience exceeds the 0-1 year range."
            )
        if maximum is None:
            return EligibilityAssessment(
                "needs_review", "Required experience has no stated upper limit."
            )
        return EligibilityAssessment(
            "eligible", "Explicit required experience is within 0-1 years."
        )

    if _EXPERIENCE_MENTION_RE.search(description):
        return EligibilityAssessment(
            "needs_review", "Required experience is mentioned but not quantified."
        )
    if _FRESHER_DESCRIPTION_RE.search(description):
        return EligibilityAssessment(
            "eligible", "The description explicitly welcomes freshers."
        )
    if _EARLY_TITLE_RE.search(title):
        return EligibilityAssessment(
            "eligible", "Title identifies an internship or early-career role."
        )
    return EligibilityAssessment(
        "needs_review",
        "Title and description do not clearly establish 0-1 year eligibility.",
    )


def filter_early_career(
    jobs: Iterable[JobPosting], view: EarlyCareerView = "eligible"
) -> list[JobPosting]:
    """Return eligible jobs by default, or the selected review view."""
    if view not in {"eligible", "needs_review", "both"}:
        raise ValueError(f"Unsupported early-career view: {view}")
    included: list[JobPosting] = []
    for job in jobs:
        status = assess_job(job).status
        if status == "eligible" and view in {"eligible", "both"}:
            included.append(job)
        elif status == "needs_review" and view in {"needs_review", "both"}:
            included.append(job)
    return included


def _experience_requirement(
    description: str,
) -> tuple[float, float | None, bool] | None:
    patterns = (
        (_RANGE_RE, "range"),
        (_PLUS_RE, "plus"),
        (_POINT_RE, "point"),
        (_UP_TO_RE, "up_to"),
    )
    for pattern, kind in patterns:
        match = pattern.search(description)
        if match is None:
            continue
        sentence_start = max(
            description.rfind(".", 0, match.start()),
            description.rfind("!", 0, match.start()),
            description.rfind("?", 0, match.start()),
            description.rfind(";", 0, match.start()),
        ) + 1
        sentence_end = min(
            (
                index
                for delimiter in ".!?;"
                if (index := description.find(delimiter, match.end())) >= 0
            ),
            default=len(description),
        )
        context = description[sentence_start:sentence_end]
        required = bool(_REQUIRED_RE.search(context)) or not bool(
            _PREFERRED_RE.search(context)
        )
        if kind == "range":
            return (
                float(match.group("minimum")),
                float(match.group("maximum")),
                required,
            )
        if kind == "up_to":
            maximum = float(match.group("maximum"))
            return 0.0, maximum, required
        minimum = float(match.group("minimum" if kind == "plus" else "years"))
        maximum = None if kind == "plus" else minimum
        return minimum, maximum, required
    return None
