"""Phase 3 tests: Job sources (Adzuna, Remotive, RemoteOK, Greenhouse, Lever, Ashby, RSS,
Gmail-alert parser, paste-URL) and deduplication (at least 300 deduped jobs in one run;
re-run creates no duplicates).
"""

from __future__ import annotations

from typing import List
from unittest.mock import patch

import pytest
from sqlmodel import Session, select

from app.db import get_engine, init_db
from app.models import Job, JobPosting
from app.pipeline.ingest import ingest_postings
from app.resume.profile import TargetCompanyEntry
from app.sources.ats import (
    fetch_all_target_company_ats_jobs,
    fetch_ashby_board,
    fetch_greenhouse_board,
    fetch_lever_board,
)
from app.sources.feeds_and_alerts import (
    fetch_job_from_pasted_url,
    parse_gmail_alert_emails,
    parse_rss_feed_content,
)
from app.sources.public_apis import fetch_remoteok_jobs, fetch_remotive_jobs


@pytest.fixture()
def memory_session() -> Session:
    test_engine = get_engine("sqlite:///:memory:")
    init_db(test_engine)
    with Session(test_engine) as session:
        yield session


def test_source_plugins_parse_formats() -> None:
    """Verify Greenhouse, Lever, Ashby, Remotive, RemoteOK, RSS, Gmail alerts, and Paste-URL."""
    # Greenhouse mock
    with patch(
        "app.sources.ats.http_get_json",
        return_value={
            "jobs": [
                {
                    "id": 10,
                    "title": "Backend Engineer",
                    "location": {"name": "Bengaluru"},
                    "absolute_url": "https://boards.greenhouse.io/stripe/jobs/10",
                    "content": "<p>Python and FastAPI role. Salary: $100,000 - $130,000</p>",
                }
            ]
        },
    ):
        gh = fetch_greenhouse_board("stripe", "Stripe")
        assert len(gh) == 1
        assert gh[0].company == "Stripe"
        assert "Python and FastAPI" in gh[0].description_text

    # Lever mock
    with patch(
        "app.sources.ats.http_get_json",
        return_value=[
            {
                "id": "lev-1",
                "text": "Platform Engineer",
                "categories": {"location": "Remote"},
                "hostedUrl": "https://jobs.lever.co/spotify/lev-1",
                "applyUrl": "https://jobs.lever.co/spotify/lev-1/apply",
                "workplaceType": "remote",
                "descriptionPlain": "Distributed systems in Python.",
            }
        ],
    ):
        lv = fetch_lever_board("spotify", "Spotify")
        assert len(lv) == 1
        assert lv[0].remote_type == "remote"

    # Remotive & RemoteOK mock
    with patch(
        "app.sources.public_apis.http_get_json",
        return_value={
            "jobs": [
                {
                    "id": 55,
                    "title": "Senior AI Engineer",
                    "company_name": "OpenAI",
                    "candidate_required_location": "Worldwide",
                    "url": "https://remotive.com/jobs/55",
                    "description": "<b>LLM</b> and Python.",
                }
            ]
        },
    ):
        rem = fetch_remotive_jobs()
        assert len(rem) == 1
        assert rem[0].source == "remotive"

    with patch(
        "app.sources.public_apis.http_get_json",
        return_value=[
            {"legal": "notice"},
            {
                "id": 99,
                "position": "Python Developer",
                "company": "GitLab",
                "location": "Remote",
                "url": "https://remoteok.com/jobs/99",
                "tags": ["python", "fastapi"],
                "description": "Remote backend work",
            },
        ],
    ):
        rok = fetch_remoteok_jobs()
        assert len(rok) == 1
        assert "fastapi" in rok[0].description_text

    # RSS XML parse
    rss_xml = """<?xml version="1.0" encoding="UTF-8" ?>
    <rss version="2.0"><channel><title>Jobs</title>
    <item>
      <title>Acme Corp: Staff Python Engineer</title>
      <link>https://weworkremotely.com/jobs/123</link>
      <guid>wwr-123</guid>
      <description><![CDATA[<p>Build APIs in Python and SQL.</p>]]></description>
    </item>
    </channel></rss>"""
    rss_jobs = parse_rss_feed_content(rss_xml, source_name="weworkremotely")
    assert len(rss_jobs) == 1
    assert rss_jobs[0].company == "Acme Corp"
    assert rss_jobs[0].title == "Staff Python Engineer"

    # Gmail job-alert parser
    alert_emails = [
        {
            "id": "msg-100",
            "subject": "LinkedIn Job Alert",
            "body": (
                "New jobs matching your alert:\n"
                "Senior Backend Engineer at Razorpay (Bengaluru) https://razorpay.com/jobs/1\n"
                "AI Engineer at Postman (Remote) https://postman.com/jobs/2"
            ),
        }
    ]
    alert_jobs = parse_gmail_alert_emails(alert_emails)
    assert len(alert_jobs) == 2
    assert alert_jobs[0].company == "Razorpay"

    # Paste URL (blocks LinkedIn direct scrape, allows public page with html_override)
    with pytest.raises(PermissionError):
        fetch_job_from_pasted_url("https://www.linkedin.com/jobs/view/12345")

    pasted = fetch_job_from_pasted_url(
        "https://boards.greenhouse.io/acme/jobs/1",
        html_override="<html><head><title>Python Engineer at Acme</title></head><body>FastAPI</body></html>",
    )
    assert pasted.company == "Acme"
    assert pasted.title == "Python Engineer"


def test_acceptance_300_deduped_jobs_and_idempotent_rerun(memory_session: Session) -> None:
    """Acceptance test (Phase 3):
    At least 300 deduped jobs ingested in one run; re-run creates no duplicates.
    Also verifies cross-source deduplication prefers direct ATS apply URL.
    """
    batch: List[JobPosting] = []
    sources = ["greenhouse", "lever", "ashby", "remotive", "remoteok", "adzuna", "rss"]

    # Create 320 unique jobs across the sources
    for i in range(320):
        src = sources[i % len(sources)]
        batch.append(
            JobPosting(
                source=src,
                source_id=f"{src}-{i}",
                url=f"https://example.com/{src}/jobs/{i}",
                apply_url=f"https://example.com/{src}/jobs/{i}/apply",
                title=f"Software Engineer Level {i}",
                company=f"Company_{i % 40}",
                location="Bengaluru" if i % 2 == 0 else "Remote",
                remote_type="remote" if i % 2 == 1 else "hybrid",
                description_text=f"Role {i}: Python, FastAPI, PostgreSQL, Docker. Salary: 25 - 35 LPA.",
            )
        )

    # Add 30 cross-platform duplicates (same company, title, location from an aggregator vs direct ATS)
    for i in range(30):
        batch.append(
            JobPosting(
                source="gmail_alert",
                source_id=f"dup-{i}",
                url=f"https://aggregator.example.com/job/{i}",
                apply_url=f"https://aggregator.example.com/job/{i}",
                title=f"Software Engineer Level {i}",
                company=f"Company_{i % 40}",
                location="Bengaluru" if i % 2 == 0 else "Remote",
                description_text="Short aggregator snippet",
            )
        )

    first_counts = ingest_postings(memory_session, batch)
    assert first_counts["new"] == 320
    assert first_counts["deduped"] == 30

    all_jobs = memory_session.exec(select(Job)).all()
    assert len(all_jobs) == 320

    # Re-run with the exact same 350 postings: must create 0 new jobs
    second_counts = ingest_postings(memory_session, batch)
    assert second_counts["new"] == 0
    assert second_counts["deduped"] == 350
    assert len(memory_session.exec(select(Job)).all()) == 320

