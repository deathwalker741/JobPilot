"""Phase 8 tests: Gmail inbox watcher, classifier, automatic application status updates,
notifications, and polite follow-up draft generation.
"""

from __future__ import annotations

from typing import Any, Dict, List

import pytest
from sqlmodel import Session

from app.db import get_engine, init_db
from app.inbox.watcher import (
    generate_followup_draft_for_application,
    process_incoming_emails,
)
from app.models import Application, ApplicationMethod, ApplicationStatus, Job


@pytest.fixture()
def memory_session() -> Session:
    test_engine = get_engine("sqlite:///:memory:")
    init_db(test_engine)
    with Session(test_engine) as session:
        yield session


def test_acceptance_test_emails_update_right_application_and_notify(
    memory_session: Session,
) -> None:
    """Acceptance test (Phase 8):
    Test emails update the right application status and notify the user.
    """
    job_stripe = Job(
        source="greenhouse",
        source_id="gh-1",
        url="https://stripe.com/jobs/1",
        title="Backend Engineer",
        company="Stripe",
        location="Bengaluru",
        hash="hash-inbox-stripe",
    )
    job_razorpay = Job(
        source="greenhouse",
        source_id="gh-2",
        url="https://razorpay.com/jobs/2",
        title="Platform Engineer",
        company="Razorpay",
        location="Bengaluru",
        hash="hash-inbox-razorpay",
    )
    memory_session.add(job_stripe)
    memory_session.add(job_razorpay)
    memory_session.commit()
    memory_session.refresh(job_stripe)
    memory_session.refresh(job_razorpay)

    app_stripe = Application(
        job_id=job_stripe.id,  # type: ignore[arg-type]
        method=ApplicationMethod.PORTAL,
        status=ApplicationStatus.APPLIED,
    )
    app_razorpay = Application(
        job_id=job_razorpay.id,  # type: ignore[arg-type]
        method=ApplicationMethod.PORTAL,
        status=ApplicationStatus.APPLIED,
    )
    memory_session.add(app_stripe)
    memory_session.add(app_razorpay)
    memory_session.commit()
    memory_session.refresh(app_stripe)
    memory_session.refresh(app_razorpay)

    notifications: List[Dict[str, Any]] = []

    test_emails = [
        {
            "id": "gmail-001",
            "from": "recruiting@stripe.com",
            "subject": "Interview invitation - Stripe Backend Engineer",
            "snippet": (
                "Hi Aarav, we would love to schedule a technical interview with Stripe on "
                "2026-11-10 15:00 IST. Book here: https://calendly.com/stripe/interview"
            ),
        },
        {
            "id": "gmail-002",
            "from": "careers@razorpay.com",
            "subject": "Update on your Razorpay application",
            "snippet": (
                "Thank you for applying to Razorpay. Unfortunately, we are not moving forward "
                "at this time."
            ),
        },
    ]

    results = process_incoming_emails(
        memory_session,
        test_emails,
        use_llm=False,
        notifier=lambda payload: notifications.append(payload),
    )

    assert len(results) == 2
    assert len(notifications) == 2

    memory_session.refresh(app_stripe)
    memory_session.refresh(app_razorpay)

    # Stripe application updated to INTERVIEW with extracted date and Calendly link
    assert app_stripe.status == ApplicationStatus.INTERVIEW
    assert notifications[0]["classification"] == "interview_request"
    assert "2026-11-10 15:00 IST" in notifications[0]["proposed_dates"]
    assert "https://calendly.com/stripe/interview" in notifications[0]["links"]

    # Razorpay application updated to REJECTED
    assert app_razorpay.status == ApplicationStatus.REJECTED
    assert notifications[1]["classification"] == "rejection"

    # Follow-up draft generator works
    followup = generate_followup_draft_for_application(
        memory_session, app_stripe.id, use_llm=False  # type: ignore[arg-type]
    )
    assert "Stripe" in followup.body
    assert "Backend Engineer" in followup.subject

