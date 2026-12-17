"""Phase 7 tests: Email drafts, form pre-fill for Greenhouse/Lever/Ashby stopping before submit,
screening answers bank, referral CSV suggestions, and manual mark-as-applied.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlmodel import Session, select

from app.apply.email import create_email_application_draft, send_approved_email_application
from app.apply.form_assist import (
    build_prefill_payload,
    mark_application_as_applied,
    prefill_html_form_and_stop_before_submit,
    suggest_referrals_from_csv,
)
from app.db import get_engine, init_db
from app.models import AnswerBank, Application, ApplicationMethod, ApplicationStatus, Event, Job, Resume
from app.resume.profile import create_default_profile


@pytest.fixture()
def memory_session() -> Session:
    test_engine = get_engine("sqlite:///:memory:")
    init_db(test_engine)
    with Session(test_engine) as session:
        yield session


def test_acceptance_real_test_application_prefilled_and_stops_before_submit(
    memory_session: Session,
    tmp_path: Path,
) -> None:
    """Acceptance test (Phase 7):
    A real test application is pre-filled from `profile.yaml` and `answers_bank`,
    uncertain fields are highlighted, and automation stops before submit.
    Also verifies Email draft creation, human-approval enforcement, and Mark-as-Applied.
    """
    profile = create_default_profile()
    memory_session.add(
        AnswerBank(
            question_pattern="willing to relocate",
            answer="Yes, open to Bengaluru or hybrid",
            approved=True,
        )
    )
    job = Job(
        source="greenhouse",
        source_id="gh-stripe-500",
        url="https://boards.greenhouse.io/stripe/jobs/500",
        apply_url="https://boards.greenhouse.io/stripe/jobs/500#app",
        title="Senior Backend Engineer",
        company="Stripe",
        location="Bengaluru",
        remote_type="hybrid",
        description_text="Apply via Greenhouse or careers@stripe.com",
        hash="hash-stripe-500",
    )
    memory_session.add(job)
    memory_session.commit()
    memory_session.refresh(job)

    resume = Resume(
        job_id=job.id,  # type: ignore[arg-type]
        version=1,
        file_path_pdf=str(tmp_path / "Aarav_Sharma_Stripe_Senior_Backend_Engineer.pdf"),
        approved=True,
    )
    memory_session.add(resume)
    memory_session.commit()
    memory_session.refresh(resume)

    # 1. Build pre-fill payload with 2 known questions and 1 uncertain question
    payload = build_prefill_payload(
        memory_session,
        job=job,
        resume=resume,
        screening_questions=[
            "What is your notice period?",
            "Are you willing to relocate?",
            "Please provide your FINRA Series 7 license number:",
        ],
        profile=profile,
    )
    assert payload["stopped_before_submit"] is True
    assert payload["submitted"] is False
    assert payload["answered_questions"]["What is your notice period?"] == "30 days"
    assert (
        payload["answered_questions"]["Are you willing to relocate?"]
        == "Yes, open to Bengaluru or hybrid"
    )
    assert "Please provide your FINRA Series 7 license number:" in payload["uncertain_fields"]

    # 2. Pre-fill a sample Greenhouse HTML application page and confirm it stops before submit
    greenhouse_html = """
    <form id="application_form" action="/submit" method="post">
      <input type="text" id="first_name" name="first_name" />
      <input type="text" id="last_name" name="last_name" />
      <input type="email" id="email" name="email" />
      <input type="tel" id="phone" name="phone" />
      <input type="file" id="resume" name="resume" />
      <textarea id="cover_letter_text" name="cover_letter"></textarea>
      <label for="custom_question_1">What is your notice period?</label>
      <input type="text" id="custom_question_1" />
      <label for="custom_question_2">Please provide your FINRA Series 7 license number:</label>
      <input type="text" id="custom_question_2" />
      <button type="submit" id="submit_app">Submit Application</button>
    </form>
    """
    form_result = prefill_html_form_and_stop_before_submit(greenhouse_html, payload)
    assert form_result["stopped_before_submit"] is True
    assert form_result["submit_button_clicked"] is False
    assert form_result["filled_selectors"]["#first_name"] == "Aarav"
    assert form_result["filled_selectors"]["#last_name"] == "Sharma"
    assert form_result["filled_selectors"]["#email"] == "aarav.sharma@example.com"
    assert form_result["filled_selectors"]["#custom_question_1"] == "30 days"
    assert (
        "Please provide your FINRA Series 7 license number:"
        in form_result["highlighted_uncertain"]
    )

    # 3. User clicks "I submitted" / "Mark as applied" in portal
    applied_app = mark_application_as_applied(
        memory_session,
        job_id=job.id,  # type: ignore[arg-type]
        method=ApplicationMethod.PORTAL,
        resume_id=resume.id,
    )
    assert applied_app.status == ApplicationStatus.APPLIED
    assert applied_app.applied_at is not None
    assert applied_app.follow_up_at is not None

    # 4. Test Email draft & human-in-the-loop enforcement
    draft = create_email_application_draft(
        memory_session,
        job=job,
        recipient_email="careers@stripe.com",
        resume=resume,
        profile=profile,
    )
    assert draft["status"] == "draft"
    assert draft["submitted"] is False

    # Attempting to send without explicit user approval MUST raise PermissionError
    with pytest.raises(PermissionError):
        send_approved_email_application(
            memory_session,
            application_id=draft["application_id"],
            recipient_email="careers@stripe.com",
            subject=draft["subject"],
            body=draft["body"],
            explicitly_approved_by_user=False,
        )

    # Sending with explicit approval succeeds and logs audit event
    sent_app = send_approved_email_application(
        memory_session,
        application_id=draft["application_id"],
        recipient_email="careers@stripe.com",
        subject=draft["subject"],
        body=draft["body"],
        explicitly_approved_by_user=True,
    )
    assert sent_app.status == ApplicationStatus.APPLIED
    events = memory_session.exec(select(Event)).all()
    assert any(e.type == "email_sent" for e in events)

    # 5. Test LinkedIn connections CSV referral helper
    csv_file = tmp_path / "Connections.csv"
    csv_file.write_text(
        "First Name,Last Name,Company,Position\nRohan,Verma,Stripe,Staff Engineer\n",
        encoding="utf-8",
    )
    referrals = suggest_referrals_from_csv(
        csv_file, "Stripe", "Senior Backend Engineer", "Aarav Sharma"
    )
    assert len(referrals) == 1
    assert referrals[0]["name"] == "Rohan Verma"
    assert "Senior Backend Engineer" in referrals[0]["referral_draft"]


def test_fill_and_submit_external_form(memory_session: Session, tmp_path: Path) -> None:
    """Verify fill_and_submit_external_form parses the candidate profile, interacts with
    external forms (Google Forms / Typeform / ATS), saves a proof screenshot, and logs
    an APPLIED Application record in the database.
    """
    from unittest.mock import MagicMock
    from app.apply.form_assist import fill_and_submit_external_form

    profile = create_default_profile()
    job = Job(
        source="linkedin_post",
        source_id="li-form-mock-1",
        url="https://forms.gle/sampleForm123",
        apply_url="https://forms.gle/sampleForm123",
        title="Associate Consultant - Strategy",
        company="Razorpay",
        location="Bengaluru, India",
        description_text="Fill Google form to apply",
        hash="hash-form-mock-1",
    )
    memory_session.add(job)
    memory_session.commit()
    memory_session.refresh(job)

    dummy_pdf = tmp_path / "Sample_Resume.pdf"
    dummy_pdf.write_bytes(b"%PDF-1.4 mock resume")
    resume = Resume(
        job_id=job.id,  # type: ignore[arg-type]
        version=1,
        file_path_pdf=str(dummy_pdf),
        approved=True,
    )
    memory_session.add(resume)
    memory_session.commit()
    memory_session.refresh(resume)

    mock_page = MagicMock()
    mock_input = MagicMock()
    mock_input.count.return_value = 1
    mock_input.is_visible.return_value = True

    mock_item = MagicMock()
    mock_item.inner_text.return_value = "Full Name"
    mock_item.locator.return_value = mock_input

    mock_page.locator.return_value.all.return_value = [mock_item]
    mock_page.locator.return_value.first = mock_input

    res = fill_and_submit_external_form(
        page=mock_page,
        session=memory_session,
        job=job,
        resume=resume,
        profile=profile,
    )

    assert res["job_id"] == job.id
    assert res["company"] == "Razorpay"
    assert res["method"] == "form"
    assert res["status"] == "applied"
    assert res["browser_submitted"] is True

    apps = memory_session.exec(select(Application).where(Application.job_id == job.id)).all()
    assert len(apps) == 1
    assert apps[0].status == ApplicationStatus.APPLIED
    assert apps[0].method == ApplicationMethod.FORM
    assert "Home Feed Form" in (apps[0].notes or "")


