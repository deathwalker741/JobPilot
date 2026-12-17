"""Phase 5 & Phase 9 tests: Web Portal (Dashboard, Jobs table, Job drawer, Resume Studio,
Kanban tracker, Inbox, Settings, Analytics, CSV Export, DB Backup), Scheduler (daily 7 AM),
and full pipeline run (`scripts/run_all.py`).
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from starlette.requests import Request
from sqlmodel import Session, select

from app.config import settings
from app.db import get_engine, init_db
from app.models import Job, JobStatus, Resume
from app.scheduler import create_scheduler
from app.web.routes import (
    analytics_page,
    approve_resume_action,
    create_database_backup,
    dashboard_page,
    export_applications_csv,
    inbox_page,
    job_detail_drawer,
    jobs_page,
    kanban_page,
    mark_applied_action,
    settings_page,
    shortlist_job_action,
    skip_job_action,
    studio_job_page,
    tailor_job_action,
)
from scripts.run_all import execute_full_pipeline


@pytest.fixture()
def memory_session() -> Session:
    test_engine = get_engine("sqlite:///:memory:")
    init_db(test_engine)
    with Session(test_engine) as session:
        yield session


def _fake_request(path: str = "/") -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": path,
        "headers": [],
        "query_string": b"",
    }
    return Request(scope)


def test_acceptance_portal_v1_and_phase9_polish_end_to_end(
    memory_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Acceptance test (Phase 5 & Phase 9):
    1. Full run via `execute_full_pipeline` (`scripts/run_all.py`)
    2. Portal pages (Dashboard, Jobs table, Job drawer, Studio, Kanban, Inbox, Analytics, Settings)
       render cleanly with filters and actions working
    3. CSV Export, SQLite Backup, and Daily 7 AM Scheduler work
    """
    monkeypatch.setattr(settings, "data_dir", tmp_path)

    # 1. Execute full pipeline (`scripts/run_all.py` logic)
    summary = execute_full_pipeline(memory_session, fetch_live=False, tailor_top_k=2)
    assert summary["ingested_new"] == 6
    assert summary["ranked_top_50"] == 6
    assert summary["tailored_resumes"] == 2

    jobs = list(memory_session.exec(select(Job)).all())
    first_job = jobs[0]
    assert first_job.id is not None

    # 2. Dashboard page renders
    dash_resp = dashboard_page(_fake_request("/"), session=memory_session)
    assert dash_resp.status_code == 200
    assert b"Dashboard" in dash_resp.body
    assert b"ZS Associates" in dash_resp.body or b"Stripe" in dash_resp.body

    # 3. Jobs table & filters work
    jobs_resp = jobs_page(
        _fake_request("/jobs"),
        status=None,
        remote_type="hybrid",
        q="ZS Associates",
        session=memory_session,
    )
    assert jobs_resp.status_code == 200
    assert b"ZS Associates" in jobs_resp.body

    # 4. Job detail drawer works
    drawer_resp = job_detail_drawer(
        _fake_request(f"/jobs/{first_job.id}/drawer"),
        job_id=first_job.id,
        session=memory_session,
    )
    assert drawer_resp.status_code == 200
    assert first_job.company.encode("utf-8") in drawer_resp.body

    # 5. Shortlist, Tailor, Studio, Approve, and Mark-Applied actions work
    short_resp = shortlist_job_action(first_job.id, session=memory_session)
    assert b"shortlisted" in short_resp.body

    tailor_redirect = tailor_job_action(
        first_job.id, instructions="Emphasize Python and FastAPI", session=memory_session
    )
    assert tailor_redirect.status_code == 303

    studio_resp = studio_job_page(
        _fake_request(f"/studio/{first_job.id}"),
        job_id=first_job.id,
        session=memory_session,
    )
    assert studio_resp.status_code == 200
    assert b"Resume Studio" in studio_resp.body

    latest_resume = memory_session.exec(
        select(Resume).where(Resume.job_id == first_job.id)
    ).first()
    assert latest_resume is not None
    approve_resume_action(latest_resume.id, session=memory_session)  # type: ignore[arg-type]
    memory_session.refresh(latest_resume)
    assert latest_resume.approved is True

    # Mark applied and verify Kanban, Analytics, Inbox, Settings
    mark_applied_action(first_job.id, method="portal", notes="Submitted", session=memory_session)

    kanban_resp = kanban_page(_fake_request("/kanban"), session=memory_session)
    assert kanban_resp.status_code == 200
    assert b"Application Tracker (Kanban)" in kanban_resp.body

    inbox_resp = inbox_page(_fake_request("/inbox"), session=memory_session)
    assert inbox_resp.status_code == 200

    analytics_resp = analytics_page(_fake_request("/analytics"), session=memory_session)
    assert analytics_resp.status_code == 200
    assert b"greenhouse" in analytics_resp.body

    settings_resp = settings_page(_fake_request("/settings"))
    assert settings_resp.status_code == 200
    assert b"Settings" in settings_resp.body

    # Skip action down-weights a job
    second_job = jobs[1]
    skip_resp = skip_job_action(second_job.id, session=memory_session)  # type: ignore[arg-type]
    assert b"skipped" in skip_resp.body
    memory_session.refresh(second_job)
    assert second_job.status == JobStatus.SKIPPED

    # 6. CSV export and database backup work
    csv_resp = export_applications_csv(session=memory_session)
    assert csv_resp.media_type == "text/csv"

    backup_info = create_database_backup()
    assert backup_info["status"] == "ok"
    assert Path(backup_info["backup_path"]).exists()

    # 7. Scheduler registers daily 7 AM job and 15-min inbox watcher
    sched = create_scheduler(daily_pipeline_fn=MagicMock(), inbox_poll_fn=MagicMock())
    job_ids = {j.id for j in sched.get_jobs()}
    assert "daily_7am_pipeline" in job_ids
    assert "inbox_15m_watcher" in job_ids

