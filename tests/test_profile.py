from pathlib import Path

from docx import Document

import pypdf

from internindia.profile import (
    ResumeExtractionError,
    extract_resume_text,
    profile_from_reviewed_fields,
    profile_from_text,
)


def test_extracts_reviewable_resume_fields_and_private_redaction_terms() -> None:
    profile = profile_from_text(
        "Asha Rao\n"
        "asha.rao@example.com\n"
        "+91 98765 43210\n"
        "12 MG Road, Bengaluru 560001\n"
        "EDUCATION\n"
        "B.Tech Computer Science, 2027 batch\n"
        "SKILLS\n"
        "Python, SQL, React\n"
        "PROJECTS\n"
        "Built an inventory app with Python\n"
    )

    assert profile.name_to_redact == "Asha Rao"
    assert profile.skills == ("Python", "SQL", "React")
    assert profile.education == ("B.Tech Computer Science, 2027 batch",)
    assert profile.batch_year == 2027
    assert profile.projects == ("Built an inventory app with Python",)
    assert "asha.rao@example.com" in profile.redaction_terms
    assert "+91 98765 43210" in profile.redaction_terms
    assert "12 MG Road, Bengaluru 560001" in profile.redaction_terms


def test_reads_docx_paragraphs_and_tables(tmp_path: Path) -> None:
    resume_path = tmp_path / "candidate.docx"
    document = Document()
    document.add_paragraph("Python developer")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "Project: SQL inventory"
    document.save(resume_path)

    extracted = extract_resume_text(resume_path)

    assert "Python developer" in extracted
    assert "Project: SQL inventory" in extracted


def test_reads_pdf_text_without_running_ocr(
    tmp_path: Path, monkeypatch
) -> None:
    class Page:
        def extract_text(self) -> str:
            return "Python resume"

    class Reader:
        def __init__(self, path: Path) -> None:
            assert path.is_file()
            self.pages = [Page()]

    resume_path = tmp_path / "candidate.pdf"
    resume_path.write_bytes(b"fixture")
    monkeypatch.setattr(pypdf, "PdfReader", Reader)

    assert extract_resume_text(resume_path) == "Python resume"


def test_rejects_scanned_pdf_with_explicit_ocr_limitation(
    tmp_path: Path, monkeypatch
) -> None:
    class Page:
        def extract_text(self) -> str:
            return ""

    class Reader:
        def __init__(self, path: Path) -> None:
            assert path.is_file()
            self.pages = [Page()]

    resume_path = tmp_path / "scanned.pdf"
    resume_path.write_bytes(b"fixture")
    monkeypatch.setattr(pypdf, "PdfReader", Reader)

    try:
        extract_resume_text(resume_path)
    except ResumeExtractionError as error:
        assert "Scanned PDFs need OCR" in str(error)
    else:
        raise AssertionError("Expected scanned-PDF extraction to fail explicitly")


def test_reviewed_profile_validates_batch_year() -> None:
    profile = profile_from_reviewed_fields(
        name_to_redact="",
        skills_text="Python, SQL\nPython",
        education_text="B.Tech",
        batch_year_text="2027",
        projects_text="Inventory app",
    )
    assert profile.skills == ("Python", "SQL")
    assert profile.batch_year == 2027

    try:
        profile_from_reviewed_fields(
            name_to_redact="",
            skills_text="",
            education_text="",
            batch_year_text="next year",
            projects_text="",
        )
    except ValueError as error:
        assert "four-digit year" in str(error)
    else:
        raise AssertionError("Expected invalid batch year to be rejected")
