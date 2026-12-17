"""Phase 2 tests: Resume parser (PDF/DOCX) and profile.yaml + preferences.yaml + review CLI."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import docx
import pytest

from app.resume.parser import (
    extract_text_from_file,
    fallback_regex_parse_resume,
    parse_resume_file_to_yaml,
)
from app.resume.profile import (
    MasterProfile,
    load_preferences,
    load_profile,
    load_target_companies,
    save_profile,
)


def _create_sample_docx(path: Path) -> Path:
    doc = docx.Document()
    doc.add_paragraph("Aarav Sharma | aarav.sharma@example.com | +91-9876543210 | Bengaluru")
    doc.add_paragraph(
        "Summary: Senior Backend Engineer with 4 years of Python, FastAPI, and PostgreSQL experience."
    )
    doc.add_paragraph(
        "Experience: Senior Software Engineer at Acme Corp (2022-01 to Present)"
    )
    doc.add_paragraph("- Reduced API latency by 35% using FastAPI and Redis.")
    doc.add_paragraph("- Built 5 microservices in Python and PostgreSQL with Docker.")
    doc.add_paragraph("Education: B.Tech in Computer Science, IIT Delhi (2017 - 2021)")
    doc.save(str(path))
    return path


def test_docx_extraction_and_deterministic_parse(tmp_path: Path) -> None:
    """Verify DOCX resume text extraction and deterministic fallback parsing into profile.yaml."""
    docx_file = _create_sample_docx(tmp_path / "master_resume.docx")
    text = extract_text_from_file(docx_file)
    assert "Aarav Sharma" in text
    assert "Reduced API latency by 35%" in text

    output_yaml = tmp_path / "profile.yaml"
    profile = parse_resume_file_to_yaml(docx_file, output_yaml=output_yaml, use_llm=False)

    assert output_yaml.exists()
    assert profile.contact.name == "Aarav Sharma"
    assert profile.contact.email == "aarav.sharma@example.com"
    skill_names = {s.name for s in profile.skills}
    assert {"Python", "FastAPI", "PostgreSQL", "Redis", "Docker"}.issubset(skill_names)
    assert len(profile.experience) == 1
    assert profile.experience[0].company == "Acme Corp"
    assert profile.experience[0].title == "Senior Software Engineer"
    assert any("35%" in b for b in profile.experience[0].bullets)


def test_pdf_extraction_via_pdfplumber(tmp_path: Path) -> None:
    """Verify PDF text extraction via pdfplumber."""
    fake_pdf = tmp_path / "resume.pdf"
    fake_pdf.write_bytes(b"%PDF-1.4 fake")

    mock_page = MagicMock()
    mock_page.extract_text.return_value = (
        "Priya Nair | priya@example.org\n"
        "Summary: Data Engineer skilled in Python and SQL.\n"
        "Data Engineer at DataWorks (2021-06 to 2024-05)\n"
        "- Built 12 ETL pipelines in Python and SQL."
    )
    mock_pdf_ctx = MagicMock()
    mock_pdf_ctx.__enter__.return_value.pages = [mock_page]

    with patch("app.resume.parser.pdfplumber.open", return_value=mock_pdf_ctx):
        text = extract_text_from_file(fake_pdf)
        assert "Priya Nair" in text
        extracted = fallback_regex_parse_resume(text)
        assert extracted.contact.email == "priya@example.org"
        assert extracted.experience[0].company == "DataWorks"


def test_llm_resume_parse_and_yaml_roundtrip(tmp_path: Path) -> None:
    """Acceptance test: Resume yields a complete structured profile.yaml and round-trips cleanly."""
    docx_file = _create_sample_docx(tmp_path / "resume.docx")
    output_yaml = tmp_path / "profile.yaml"

    llm_payload = {
        "contact": {
            "name": "Aarav Sharma",
            "email": "aarav.sharma@example.com",
            "phone": "+91-9876543210",
            "location": "Bengaluru",
            "linkedin": "https://linkedin.com/in/aaravsharma",
            "github": "https://github.com/aaravsharma",
            "portfolio": "",
        },
        "summary": "Senior Backend Engineer with 4 years of Python, FastAPI, and PostgreSQL experience.",
        "skills": [
            {"name": "Python", "years": 4.0, "category": "language"},
            {"name": "FastAPI", "years": 3.0, "category": "framework"},
            {"name": "PostgreSQL", "years": 4.0, "category": "database"},
            {"name": "Redis", "years": 3.0, "category": "database"},
        ],
        "experience": [
            {
                "company": "Acme Corp",
                "title": "Senior Software Engineer",
                "start_date": "2022-01",
                "end_date": "Present",
                "location": "Bengaluru",
                "bullets": [
                    "Reduced API latency by 35% using FastAPI and Redis.",
                    "Built 5 microservices in Python and PostgreSQL with Docker.",
                ],
            }
        ],
        "projects": [],
        "education": [
            {
                "institution": "IIT Delhi",
                "degree": "B.Tech in Computer Science",
                "start_date": "2017",
                "end_date": "2021",
                "gpa_or_score": "8.7/10",
            }
        ],
        "certifications": [],
        "links": [],
    }

    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {"response": json.dumps(llm_payload)}

    with patch("app.llm.client.httpx.Client.post", return_value=mock_resp):
        profile = parse_resume_file_to_yaml(docx_file, output_yaml=output_yaml, use_llm=True)

    # Add optional fields (bullet bank, target titles, notice period) and re-save
    profile.bullet_bank.append("Implemented Pytest suite with 90% coverage.")
    profile.target_titles = ["Senior Software Engineer", "Backend Engineer"]
    save_profile(profile, output_yaml)

    reloaded: MasterProfile = load_profile(output_yaml)
    assert reloaded.contact.name == "Aarav Sharma"
    assert len(reloaded.bullet_bank) == 1
    assert "Senior Software Engineer" in reloaded.target_titles

    # Also test preferences.yaml and target_companies.yaml initialization
    prefs = load_preferences(tmp_path / "preferences.yaml")
    assert "remote" in prefs.hard_filters.allowed_remote_types
    targets = load_target_companies(tmp_path / "target_companies.yaml")
    assert len(targets.companies) >= 10

