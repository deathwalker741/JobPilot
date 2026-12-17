"""CLI script to automatically apply to top-ranked / shortlisted jobs (`python scripts/apply.py`)."""

from __future__ import annotations

import argparse
import sys
from typing import List

from sqlmodel import select

from app.apply.form_assist import auto_apply_job
from app.config import settings
from app.db import get_session, init_db
from app.models import Application, ApplicationStatus, CoverNote, Job, JobScore, JobStatus, Resume
from app.resume.tailor import tailor_resume_and_cover_note


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Auto-apply to top ranked / shortlisted jobs")
    parser.add_argument("--limit", type=int, default=20, help="Max jobs to auto-apply in one run")
    parser.add_argument(
        "--job-ids",
        type=str,
        default="",
        help="Optional comma-separated list of Job IDs to apply to directly",
    )
    parser.add_argument(
        "--visible",
        action="store_true",
        help="Show visible browser window during form submission",
    )
    args = parser.parse_args()

    settings.ensure_dirs()
    init_db()

    with get_session() as session:
        target_job_ids: List[int] = []
        if args.job_ids.strip():
            target_job_ids = [int(x.strip()) for x in args.job_ids.split(",") if x.strip().isdigit()]
        else:
            already_applied = {
                a.job_id
                for a in session.exec(select(Application)).all()
                if a.status != ApplicationStatus.PREPARED
            }
            scores = list(
                session.exec(
                    select(JobScore).order_by(JobScore.final_score.desc()).limit(args.limit * 3)  # type: ignore[arg-type]
                ).all()
            )
            for sc in scores:
                if sc.job_id not in already_applied:
                    target_job_ids.append(sc.job_id)
                if len(target_job_ids) >= args.limit:
                    break

        applied_results = []
        total = len(target_job_ids)
        for idx, jid in enumerate(target_job_ids, 1):
            job = session.get(Job, jid)
            if not job or job.status == JobStatus.SKIPPED:
                continue

            resume = session.exec(
                select(Resume).where(Resume.job_id == job.id).order_by(Resume.version.desc())  # type: ignore[arg-type]
            ).first()
            cover = session.exec(
                select(CoverNote).where(CoverNote.job_id == job.id).order_by(CoverNote.id.desc())  # type: ignore[arg-type]
            ).first()
            if not resume or not cover:
                resume, cover = tailor_resume_and_cover_note(session, job, use_llm=False)

            resume.approved = True
            cover.approved = True
            job.status = JobStatus.SHORTLISTED
            session.add(resume)
            session.add(cover)
            session.add(job)
            session.commit()

            result = auto_apply_job(
                session,
                job=job,
                resume=resume,
                cover_note=cover,
                headless=not args.visible,
            )
            applied_results.append(result)
            print(
                f"[{idx}/{total}] Auto-Applied Job #{result['job_id']} [{result['company']} — {result['title']}] "
                f"| Fields Filled: {len(result.get('filled_fields', []))} "
                f"| Browser Submit: {result.get('browser_submitted')} "
                f"| Resume: {result['resume_used']} "
                f"| Proof: {result.get('proof_screenshot', '')}",
                flush=True,
            )

        print(f"\nTotal applications submitted in this run: {len(applied_results)}", flush=True)


if __name__ == "__main__":
    main()
