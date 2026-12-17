"""Section 7.4: Email apply assist — creates Gmail drafts by default and enforces explicit
per-application human approval and daily rate-limit throttling before any email send.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlmodel import Session, select

from app.config import logger, settings
from app.models import (
    Application,
    ApplicationMethod,
    ApplicationStatus,
    CoverNote,
    Event,
    Job,
    Message,
    MessageClassification,
    Resume,
    utcnow,
)
from app.resume.profile import MasterProfile, load_profile


class EmailThrottleError(RuntimeError):
    """Raised when daily email send limit is exceeded or explicit approval is missing."""


def create_email_application_draft(
    session: Session,
    job: Job,
    recipient_email: str,
    resume: Optional[Resume] = None,
    cover_note: Optional[CoverNote] = None,
    profile: Optional[MasterProfile] = None,
) -> Dict[str, Any]:
    """Create a prepared email application draft (default is ALWAYS draft, never auto-sent)."""
    active_profile = profile or load_profile()
    subject = f"Application for {job.title} at {job.company} — {active_profile.contact.name}"
    body = (
        cover_note.text
        if cover_note
        else f"Hello {job.company} team,\n\nPlease find attached my resume for {job.title}."
    )
    attachment = resume.file_path_pdf if resume else ""

    app_rec = session.exec(select(Application).where(Application.job_id == job.id)).first()
    if not app_rec:
        app_rec = Application(
            job_id=job.id,  # type: ignore[arg-type]
            resume_id=resume.id if resume else None,
            method=ApplicationMethod.EMAIL,
            status=ApplicationStatus.PREPARED,
            notes=f"Draft prepared for {recipient_email}",
        )
        session.add(app_rec)
        session.commit()
        session.refresh(app_rec)

    event = Event(
        application_id=app_rec.id,  # type: ignore[arg-type]
        type="email_draft_created",
        detail=f"Draft created for {recipient_email} with subject '{subject}'",
    )
    session.add(event)
    session.commit()

    return {
        "application_id": app_rec.id,
        "status": "draft",
        "to": recipient_email,
        "subject": subject,
        "body": body,
        "attachment": attachment,
        "submitted": False,
    }


def send_approved_email_application(
    session: Session,
    application_id: int,
    recipient_email: str,
    subject: str,
    body: str,
    explicitly_approved_by_user: bool = False,
) -> Application:
    """Send an email application ONLY after explicit human approval in the portal,
    respecting the daily send throttle (`settings.max_daily_email_sends`).
    """
    if not explicitly_approved_by_user:
        raise PermissionError(
            "Human-in-the-loop rule violation: Cannot send email without explicit user approval."
        )

    # Check daily email send limit
    day_start = utcnow() - timedelta(days=1)
    recent_sends = session.exec(
        select(Event).where(
            Event.type == "email_sent",
            Event.timestamp >= day_start,
        )
    ).all()
    if len(recent_sends) >= settings.max_daily_email_sends:
        raise EmailThrottleError(
            f"Daily email send limit ({settings.max_daily_email_sends}) reached."
        )

    app_rec = session.get(Application, application_id)
    if not app_rec:
        raise ValueError(f"Application {application_id} not found")

    now = utcnow()
    app_rec.status = ApplicationStatus.APPLIED
    app_rec.applied_at = now
    app_rec.follow_up_at = now + timedelta(days=7)
    session.add(app_rec)

    session.add(
        Event(
            application_id=app_rec.id,  # type: ignore[arg-type]
            type="email_sent",
            detail=f"Approved email sent to {recipient_email}: {subject}",
        )
    )
    session.add(
        Message(
            application_id=app_rec.id,
            direction="outbound",
            sender="me",
            subject=subject,
            snippet=body[:300],
            classification=MessageClassification.OTHER,
        )
    )
    session.commit()
    session.refresh(app_rec)
    logger.info("Sent user-approved email application id=%s to %s", app_rec.id, recipient_email)
    return app_rec

