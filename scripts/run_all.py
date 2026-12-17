"""End-to-end daily JobPilot pipeline runner (`python scripts/run_all.py`):
1. Ensures `profile.yaml`, `preferences.yaml`, and `target_companies.yaml` exist
2. Ingests jobs from enabled sources (plus starter seed postings if offline/zero live jobs)
3. Ranks all jobs to Top 50
4. Tailors resumes & cover notes for the top shortlisted roles
"""

from __future__ import annotations

import argparse
from typing import Dict, List

from sqlmodel import Session, select

from app.apply.form_assist import auto_apply_job
from app.config import logger, settings
from app.db import get_session, init_db
from app.models import Job, JobPosting, JobStatus
from app.pipeline.ingest import ingest_postings, run_all_enabled_sources
from app.pipeline.rank import rank_jobs_to_top_50
from app.resume.profile import load_preferences, load_profile, load_target_companies
from app.resume.tailor import tailor_resume_and_cover_note


def get_starter_seed_postings() -> List[JobPosting]:
    """Provide realistic fallback postings across Strategy, Market Access, Pricing, Analytics,
    and AI/Backend roles when running offline or without external API keys.
    """
    seeds = [
        (
            "greenhouse",
            "ZS Associates",
            "Market Access & Pricing Strategy Consultant",
            "Bengaluru, India",
            "hybrid",
            "https://boards.greenhouse.io/zsassociates/jobs/2001",
            "Lead pharmaceutical market-access strategy, pricing & profitability analysis, and real-world-data (RWD) feasibility studies for global life-sciences clients. Requires MBA, SQL, Python, Power BI, Tableau, and Excel financial modeling. Salary: 22 - 32 LPA.",
        ),
        (
            "lever",
            "IQVIA",
            "Engagement Associate — Pharma Market Access & RWD Analytics",
            "Bengaluru, India",
            "hybrid",
            "https://jobs.lever.co/iqvia/2002",
            "Deliver competitive landscape analysis, market sizing, pricing models, and real-world-data (RWD) insights across global disease areas. Skills: Market Access, Pricing Strategy, Excel, Power BI, Tableau, SQL, Python. Salary: 20 - 30 LPA.",
        ),
        (
            "greenhouse",
            "Flipkart",
            "Senior Manager — Pricing Strategy & Business Analytics",
            "Bengaluru, India",
            "hybrid",
            "https://boards.greenhouse.io/flipkart/jobs/2003",
            "Drive pricing & profitability analysis, competitive benchmarking, variance analysis, and KPI dashboarding across online retail categories. Partner with C-suite stakeholders using SQL, Python, Power BI, and Excel financial modeling. Salary: 25 - 38 LPA.",
        ),
        (
            "ashby",
            "Dezerv",
            "Program Manager — Founder's Office (Strategy & AI Ops)",
            "Bengaluru, India",
            "hybrid",
            "https://jobs.ashbyhq.com/dezerv/2004",
            "Work directly with the Founder's Office on strategic programs, financial modeling, GenAI/ChatGPT API process automation, PRDs, JIRA tracking, and SQL/Python reporting automation. MBA from Tier-1 institute preferred.",
        ),
        (
            "greenhouse",
            "Novartis",
            "Global Pricing & Market Access Manager",
            "Hyderabad / Bengaluru, India",
            "hybrid",
            "https://boards.greenhouse.io/novartis/jobs/2005",
            "Support multi-country pharmaceutical market access, disease-area feasibility assessment, real-world-data (RWD) analytics, and pricing strategy using Excel, Power BI, Tableau, and SQL.",
        ),
        (
            "greenhouse",
            "Stripe",
            "Strategy & Analytics Lead — Payments",
            "Bengaluru, India",
            "hybrid",
            "https://boards.greenhouse.io/stripe/jobs/1001",
            "Combine financial modeling, pricing strategy, Python, and SQL analytics to guide enterprise payment products and C-suite investment decisions.",
        ),
    ]
    return [
        JobPosting(
            source=src,
            source_id=f"seed-{idx}",
            url=url,
            apply_url=url,
            title=title,
            company=comp,
            location=loc,
            remote_type=rem,
            description_text=desc,
        )
        for idx, (src, comp, title, loc, rem, url, desc) in enumerate(seeds, start=1)
    ]


def execute_full_pipeline(
    session: Session,
    fetch_live: bool = False,
    tailor_top_k: int = 3,
    auto_apply: bool = False,
) -> Dict[str, int]:
    """Run profile check -> ingest -> rank Top 50 -> tailor top K jobs -> optional auto-apply."""
    profile = load_profile()
    prefs = load_preferences()
    targets = load_target_companies()

    if fetch_live:
        ingest_counts = run_all_enabled_sources(session)
    else:
        ingest_counts = {"fetched": 0, "new": 0, "deduped": 0, "filtered_out": 0}

    # Ensure database has jobs even when offline
    total_jobs = len(session.exec(select(Job)).all())
    if total_jobs == 0:
        seed_counts = ingest_postings(session, get_starter_seed_postings(), prefs=prefs)
        ingest_counts["new"] += seed_counts["new"]

    top_50 = rank_jobs_to_top_50(
        session, profile=profile, prefs=prefs, targets=targets, use_llm=False, top_n=50
    )

    tailored_count = 0
    applied_count = 0
    for job, _score in top_50[:tailor_top_k]:
        res, cov = tailor_resume_and_cover_note(session, job, profile=profile, use_llm=False)
        tailored_count += 1
        if auto_apply:
            res.approved = True
            cov.approved = True
            job.status = JobStatus.SHORTLISTED
            session.add(res)
            session.add(cov)
            session.add(job)
            session.commit()
            auto_apply_job(session, job=job, resume=res, cover_note=cov, profile=profile)
            applied_count += 1

    summary = {
        "ingested_new": ingest_counts.get("new", 0),
        "ranked_top_50": len(top_50),
        "tailored_resumes": tailored_count,
        "auto_applied": applied_count,
    }
    logger.info("Full pipeline completed: %s", summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Run full JobPilot pipeline")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Poll live remote APIs/ATS endpoints (omit for fast offline/seed run)",
    )
    parser.add_argument(
        "--tailor-count",
        type=int,
        default=6,
        help="Number of top-ranked jobs to automatically tailor",
    )
    parser.add_argument(
        "--auto-apply",
        action="store_true",
        help="Automatically submit applications for all tailored top jobs",
    )
    args = parser.parse_args()

    settings.ensure_dirs()
    init_db()
    with get_session() as session:
        summary = execute_full_pipeline(
            session,
            fetch_live=args.live,
            tailor_top_k=args.tailor_count,
            auto_apply=args.auto_apply,
        )
        print(f"JobPilot run_all complete: {summary}")


if __name__ == "__main__":
    main()

