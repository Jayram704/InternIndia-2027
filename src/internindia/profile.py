"""Local resume extraction and reviewable candidate-profile parsing."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from internindia.skills import extract_skill_terms, parse_skill_lines

_EMAIL_RE = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
_INDIAN_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?91[\s.-]?)?[6-9]\d{4}[\s.-]?\d{5}(?!\d)"
)
_ADDRESS_RE = re.compile(
    r"(?i)\b(?:address|road|street|lane|apartment|flat|building|"
    r"pin\s*code|postal)\b|(?<!\d)[1-9]\d{5}(?!\d)"
)
_BATCH_PATTERNS = (
    re.compile(
        r"(?i)\b(?:batch|class of|graduating in|graduation in|"
        r"expected graduation|expected to graduate)\D{0,15}(20\d{2})\b"
    ),
    re.compile(r"(?i)\b(20\d{2})\s*(?:batch|graduates?|graduation|class)\b"),
)
_SECTION_RE = re.compile(
    r"(?i)^\s*(education|academic(?:\s+background)?|qualifications?|"
    r"projects?|technical\s+skills|skills)\s*:?\s*(.*?)\s*$"
)
_SECTION_NAMES = {
    "education": "education",
    "academic": "education",
    "academic background": "education",
    "qualification": "education",
    "qualifications": "education",
    "project": "projects",
    "projects": "projects",
    "technical skills": "skills",
    "skill": "skills",
    "skills": "skills",
}


@dataclass(frozen=True, slots=True)
class ResumeProfile:
    name_to_redact: str = ""
    skills: tuple[str, ...] = ()
    education: tuple[str, ...] = ()
    batch_year: int | None = None
    projects: tuple[str, ...] = ()
    redaction_terms: tuple[str, ...] = ()


class ResumeExtractionError(ValueError):
    """Raised when a local resume cannot be read as text."""


def extract_resume_text(path: str | Path) -> str:
    """Read text from a local PDF or DOCX resume; scanned PDFs need OCR."""
    resume_path = Path(path)
    if not resume_path.is_file():
        raise ResumeExtractionError(f"Resume file does not exist: {resume_path}")

    suffix = resume_path.suffix.casefold()
    if suffix == ".pdf":
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError

        try:
            text = "\n".join(
                page.extract_text() or "" for page in PdfReader(resume_path).pages
            )
        except (OSError, PdfReadError) as error:
            raise ResumeExtractionError(f"Could not read PDF resume: {error}") from error
    elif suffix == ".docx":
        from docx import Document
        from docx.opc.exceptions import PackageNotFoundError

        try:
            document = Document(resume_path)
        except (OSError, PackageNotFoundError) as error:
            raise ResumeExtractionError(
                f"Could not read DOCX resume: {error}"
            ) from error
        paragraphs = [paragraph.text for paragraph in document.paragraphs]
        table_cells = [
            cell.text
            for table in document.tables
            for row in table.rows
            for cell in row.cells
        ]
        text = "\n".join((*paragraphs, *table_cells))
    else:
        raise ResumeExtractionError("Resume must be a PDF or DOCX file.")

    if not text.strip():
        raise ResumeExtractionError(
            "No text could be extracted from this resume. Scanned PDFs need OCR, "
            "which is not enabled."
        )
    return text


def profile_from_text(text: str) -> ResumeProfile:
    """Create an editable first-pass profile without inferring experience."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise ResumeExtractionError("The resume contains no readable text.")

    first_line = lines[0].strip(" -|")
    name = (
        first_line
        if len(first_line) <= 80
        and len(first_line.split()) <= 6
        and not re.search(r"\d|@", first_line)
        and first_line.casefold() not in {"resume", "curriculum vitae", "cv"}
        else ""
    )

    sections: dict[str, list[str]] = {
        "education": [],
        "projects": [],
        "skills": [],
    }
    active_section = ""
    for line in lines:
        match = _SECTION_RE.match(line)
        if match:
            heading = re.sub(r"\s+", " ", match.group(1).casefold())
            active_section = _SECTION_NAMES[heading]
            if match.group(2):
                sections[active_section].append(match.group(2).strip())
            continue
        if active_section:
            sections[active_section].append(line.strip(" -•*"))

    batch_year = next(
        (
            int(match.group(1))
            for pattern in _BATCH_PATTERNS
            if (match := pattern.search(text))
        ),
        None,
    )
    skill_source = "\n".join(sections["skills"]) or text
    skills = extract_skill_terms(skill_source)
    if not skills:
        skills = extract_skill_terms(text)

    redaction_terms = _extract_redaction_terms(lines)
    if name:
        redaction_terms = tuple(dict.fromkeys((name, *redaction_terms)))

    return ResumeProfile(
        name_to_redact=name,
        skills=skills,
        education=_clean_lines(sections["education"]),
        batch_year=batch_year,
        projects=_clean_lines(sections["projects"]),
        redaction_terms=redaction_terms,
    )


def profile_from_reviewed_fields(
    *,
    name_to_redact: str,
    skills_text: str,
    education_text: str,
    batch_year_text: str,
    projects_text: str,
    redaction_terms: tuple[str, ...] = (),
) -> ResumeProfile:
    """Build the profile only from values the user reviewed and saved."""
    batch_text = batch_year_text.strip()
    batch_year: int | None = None
    if batch_text:
        if not batch_text.isdecimal() or not 1900 <= int(batch_text) <= 2100:
            raise ValueError("Batch year must be a four-digit year from 1900 to 2100.")
        batch_year = int(batch_text)

    name = name_to_redact.strip()
    terms = tuple(
        dict.fromkeys(
            term.strip()
            for term in (name, *redaction_terms)
            if term.strip()
        )
    )
    return ResumeProfile(
        name_to_redact=name,
        skills=parse_skill_lines(skills_text),
        education=_clean_lines(education_text.splitlines()),
        batch_year=batch_year,
        projects=_clean_lines(projects_text.splitlines()),
        redaction_terms=terms,
    )


def _clean_lines(lines: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    return tuple(
        clean
        for line in lines
        if (clean := line.strip().lstrip("-*• ").strip())
    )


def _extract_redaction_terms(lines: list[str]) -> tuple[str, ...]:
    terms: list[str] = []
    redact_address_lines = 0
    for line in lines:
        terms.extend(_EMAIL_RE.findall(line))
        terms.extend(_INDIAN_PHONE_RE.findall(line))
        if _ADDRESS_RE.search(line):
            terms.append(line)
            if re.search(r"(?i)\baddress\b", line):
                redact_address_lines = 2
            continue
        if redact_address_lines:
            terms.append(line)
            redact_address_lines -= 1
    return tuple(dict.fromkeys(term.strip() for term in terms if term.strip()))
