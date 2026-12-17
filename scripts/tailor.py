"""CLI script to generate guardrail-validated tailored resumes and cover notes for shortlisted/top jobs."""

from __future__ import annotations

import argparse
from sqlmodel import select

from app.config import settings
from app.db import get_session, init_db
from app.models import Job, JobScore, JobStatus
from app.resume.tailor import tailor_resume_and_cover_note


def main() -> None:
    parser = argparse.ArgumentParser(description="Tailor resumes for top/shortlisted jobs")
    parser.add_argument("--limit", type=int, default=5, help="Max jobs to tailor in one CLI run")
    args = parser.parse_args()

    settings.ensure_dirs()
    init_db()
    with get_session() as session:
        shortlisted = list(
            session.exec(select(Job).where(Job.status == JobStatus.SHORTLISTED)).all()
        )
        if not shortlisted:
            scores = list(
                session.exec(
                    select(JobScore).order_by(JobScore.final_score.desc()).limit(args.limit)  # type: ignore[arg-type]
                ).all()
            )
            shortlisted = [session.get(Job, s.job_id) for s in scores if session.get(Job, s.job_id)]  # type: ignore[misc]

        for job in shortlisted[: args.limit]:
            res, cov = tailor_resume_and_cover_note(session, job, use_llm=False)
            print(f"Tailored [{job.company} - {job.title}] -> {res.file_path_pdf} (ATS: {res.ats_score}%)")


if __name__ == "__main__":
    main()

