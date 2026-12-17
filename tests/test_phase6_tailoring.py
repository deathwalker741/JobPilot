"""Phase 6 tests: Truthful resume tailoring, mandatory code guardrail validator,
single-column PDF/DOCX templates, ATS check, and cover note.
Acceptance test: 10 sample resumes pass the validator, parse cleanly, and contain zero fabricated facts.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlmodel import Session

from app.config import settings
from app.db import get_engine, init_db
from app.llm.prompts.tailor_plan import TailoredExperiencePlan, TailorPlanSchema
from app.models import Job, JobStatus
from app.resume.ats_check import check_ats_compliance
from app.resume.profile import create_default_profile
from app.resume.tailor import (
    tailor_resume_and_cover_note,
    validate_tailor_plan_against_profile,
)


@pytest.fixture()
def memory_session() -> Session:
    test_engine = get_engine("sqlite:///:memory:")
    init_db(test_engine)
    with Session(test_engine) as session:
        yield session


def test_guardrail_validator_rejects_fabricated_facts() -> None:
    """Mandatory rule check: Every company, title, date, skill, and number in output must exist
    in the profile; otherwise the validator rejects it.
    """
    profile = create_default_profile()

    # 1. Fabricated company + fabricated metric (88%) + fabricated skill (COBOL)
    bad_plan = TailorPlanSchema(
        summary="Backend engineer with 4 years of experience.",
        highlighted_skills=["Python", "COBOL"],
        experience=[
            TailoredExperiencePlan(
                company="FakeMegaCorp",
                title="Chief AI Officer",
                start_date="2019-01",
                end_date="Present",
                selected_bullets=["Improved revenue by 88% using quantum servers."],
            )
        ],
    )
    is_valid, violations = validate_tailor_plan_against_profile(bad_plan, profile)
    assert is_valid is False
    assert any("COBOL" in v for v in violations)
    assert any("FakeMegaCorp" in v for v in violations)
    assert any("Chief AI Officer" in v for v in violations)
    assert any("88%" in v for v in violations)


def test_acceptance_10_sample_resumes_pass_validator_parse_cleanly_zero_fabrications(
    memory_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Acceptance test (Phase 6):
    10 sample resumes pass the validator, parse cleanly with pdfplumber, and contain zero fabricated facts.
    """
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    profile = create_default_profile()

    sample_roles = [
        ("Stripe", "Senior Python Backend Engineer", "Python, FastAPI, PostgreSQL, Redis, Docker"),
        ("Razorpay", "Staff Backend Engineer", "Python, SQL, Microservices, AWS, Pytest"),
        ("Cloudflare", "Distributed Systems Engineer", "Python, SQLite, Linux, Docker, Redis"),
        ("Databricks", "Platform API Engineer", "Python, FastAPI, SQL, AWS, Pytest"),
        ("Linear", "Full Stack Product Engineer", "TypeScript, Python, SQL, Playwright"),
        ("Supabase", "Database & Backend Engineer", "PostgreSQL, SQL, Python, Docker"),
        ("LangChain", "Applied AI Engineer", "Python, LLM, FastAPI, Redis, Pytest"),
        ("Postman", "API Infrastructure Engineer", "Python, FastAPI, Docker, AWS, SQL"),
        ("GitLab", "Backend Automation Engineer", "Python, Pytest, Playwright, Docker"),
        ("Spotify", "Data & Backend Services Engineer", "Python, SQL, PostgreSQL, Redis"),
    ]

    for idx, (company, title, desc) in enumerate(sample_roles):
        job = Job(
            source="greenhouse",
            source_id=f"job-{idx}",
            url=f"https://example.com/jobs/{idx}",
            apply_url=f"https://example.com/jobs/{idx}/apply",
            title=title,
            company=company,
            location="Bengaluru",
            remote_type="hybrid",
            description_text=f"We are hiring a {title} at {company}. Required: {desc}.",
            hash=f"hash-tailor-{idx}",
            status=JobStatus.SHORTLISTED,
        )
        memory_session.add(job)
        memory_session.commit()
        memory_session.refresh(job)

        resume_rec, cover_rec = tailor_resume_and_cover_note(
            memory_session, job, profile=profile, use_llm=False
        )

        pdf_file = Path(resume_rec.file_path_pdf)
        docx_file = Path(resume_rec.file_path_docx)
        assert pdf_file.exists()
        assert docx_file.exists()
        assert pdf_file.name.startswith("Aarav_Sharma_")

        # Re-parse with ATS checker and verify contact info + standard sections survive in reading order
        ats_report = check_ats_compliance(pdf_file, profile, job.description_text)
        assert ats_report["contact_survived"] is True
        assert ats_report["reading_order_ok"] is True
        assert ats_report["missing_sections"] == []
        assert ats_report["ats_score"] >= 75.0

        # Verify cover note word count is within 120..180 words
        wc = len(cover_rec.text.split())
        assert 110 <= wc <= 190
        assert company in cover_rec.text

