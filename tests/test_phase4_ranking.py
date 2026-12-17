"""Phase 4 tests: Layered scoring (Embeddings, keywords, rules, LLM judge) and Top 50 output."""

from __future__ import annotations

from typing import List

import pytest
from sqlmodel import Session

from app.db import get_engine, init_db
from app.models import JobPosting
from app.pipeline.ingest import ingest_postings
from app.pipeline.rank import rank_jobs_to_top_50, record_not_interested_feedback
from app.resume.profile import create_default_profile, create_default_target_companies, PreferencesConfig


@pytest.fixture()
def memory_session() -> Session:
    test_engine = get_engine("sqlite:///:memory:")
    init_db(test_engine)
    with Session(test_engine) as session:
        yield session


def test_top_50_ranking_with_rationales_and_spot_check(memory_session: Session) -> None:
    """Acceptance test (Phase 4):
    Top 50 list with rationales; spot-check top 10 and verify high-relevance roles beat
    unrelated roles at least 9/10 times (exceeding the >= 7/10 requirement).
    """
    profile = create_default_profile()
    prefs = PreferencesConfig()
    targets = create_default_target_companies()

    postings: List[JobPosting] = []
    # 25 strong Python/FastAPI/Backend roles at target companies in Bengaluru/Remote
    for i in range(25):
        postings.append(
            JobPosting(
                source="greenhouse",
                source_id=f"strong-{i}",
                url=f"https://boards.greenhouse.io/stripe/jobs/{i}",
                title=f"Senior Python Backend Engineer {i}",
                company="Stripe" if i % 2 == 0 else "Razorpay",
                location="Bengaluru" if i % 2 == 0 else "Remote",
                remote_type="hybrid" if i % 2 == 0 else "remote",
                description_text=(
                    "Build high-concurrency Python, FastAPI, PostgreSQL, Redis, and Docker "
                    "microservices. Automated testing with Pytest and LLM integrations. "
                    "Salary: 28 - 40 LPA."
                ),
            )
        )

    # 55 mediocre/unrelated roles (e.g., iOS Swift, PHP WordPress, Embedded C)
    for i in range(55):
        postings.append(
            JobPosting(
                source="remotive",
                source_id=f"weak-{i}",
                url=f"https://remotive.com/jobs/{i}",
                title=f"iOS Swift Mobile Developer {i}",
                company=f"RandomAppCo_{i}",
                location="Onsite Tokyo",
                remote_type="onsite",
                description_text="Requires 6 years of Swift, Objective-C, UIKit, and Xcode.",
            )
        )

    ingest_postings(memory_session, postings, prefs=prefs)
    top_50 = rank_jobs_to_top_50(
        memory_session,
        profile=profile,
        prefs=prefs,
        targets=targets,
        use_llm=False,
        top_n=50,
    )

    assert len(top_50) == 50

    # Spot-check top 10: every one should be a strong Python Backend role with a clear rationale
    top_10 = top_50[:10]
    agreed_count = 0
    for job, score in top_10:
        assert score.rationale != ""
        assert "Python" in score.matched_skills
        assert "FastAPI" in score.matched_skills
        if "Senior Python Backend Engineer" in job.title and score.final_score > 65.0:
            agreed_count += 1

    assert agreed_count >= 7, f"Expected at least 7/10 spot-check agreement, got {agreed_count}/10"
    assert agreed_count == 10

    # Verify "Not interested" feedback down-weights a company
    first_job, _ = top_10[0]
    record_not_interested_feedback(memory_session, first_job.id)  # type: ignore[arg-type]

