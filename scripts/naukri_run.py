"""Naukri.com Autonomous Direct Apply & Recruiter Chatbot Runner:
1. Opens persistent Chrome profile (`data/chrome_profile`).
2. Ensures session is signed in (or opens visible Chrome window if `--wait-for-login` is passed).
3. Boosts profile search ranking (Resdex) by uploading the latest tailored single-page PDF resume to `#attachCV`.
4. Scrapes Naukri Recommended Jobs + target Strategy, Consulting, and Founder's Office queries across Bengaluru, Hyderabad, Mumbai, and India.
5. Tailors exact-format PDF resumes and applies via:
   - 1-Click Direct Apply
   - Automated Recruiter Chatbot Q&A Solver (Current CTC 19 LPA, Expected CTC 25 LPA, Notice Period: Immediate / Dec 20, MBA Your University)
   - Direct Recruiter Email Outreach via Gmail Web (if JD specifies HR email)
6. Captures proof screenshots and extracts 'Similar Jobs' from `/myapply/saveApply` confirmation pages.
7. Logs all applications to SQLite and displays live on http://127.0.0.1:8050/ in Indian Standard Time (IST).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from sqlmodel import select

from app.apply.naukri_bot import apply_naukri_job, upload_resume_to_naukri_profile
from app.config import logger, settings
from app.db import get_session, init_db
from app.inbox.watcher import sync_gmail_web_replies
from app.models import Application, ApplicationStatus, Job, JobStatus, Resume, now_ist
from app.pipeline.ingest import ingest_postings
from app.pipeline.rank import rank_jobs_to_top_50
from app.resume.profile import load_profile
from app.resume.tailor import tailor_resume_and_cover_note
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir
from app.sources.naukri import ensure_naukri_logged_in, scrape_naukri_jobs_with_page


def main() -> None:
    parser = argparse.ArgumentParser(description="Naukri.com Autonomous Runner")
    parser.add_argument("--headless", action="store_true", default=False, help="Run headless")
    parser.add_argument("--wait-for-login", action="store_true", default=False, help="Open visible browser to sign in")
    parser.add_argument("--max-jobs", type=int, default=50, help="Maximum jobs to process")
    parser.add_argument("--target-total", type=int, default=50, help="Target successful applications for this session")
    parser.add_argument("--use-ai", action="store_true", default=False, help="Enable Gemini Flash-Lite AI tailoring")
    parser.add_argument("--no-profile-boost", action="store_true", default=False, help="Skip daily profile resume refresh")
    parser.add_argument("--no-similar-jobs", action="store_true", default=False, help="Skip confirmation similar jobs")
    args = parser.parse_args()

    init_db()
    profile = load_profile()
    profile_dir = get_chrome_profile_dir()
    free_chrome_profile_locks(profile_dir)

    print("=" * 72, flush=True)
    print("  JobPilot: Naukri.com Autonomous Direct Apply & Chatbot Solver", flush=True)
    print(f"  Target: {args.target_total} applications | Mode: {'AI-Powered' if args.use_ai else 'Non-AI Rule Engine'}", flush=True)
    print(f"  Candidate: {profile.contact.name} ({profile.contact.email} | CTC: 19L -> 25L)", flush=True)
    print(f"  Current Time: {now_ist().strftime('%Y-%m-%d %H:%M:%S IST')}", flush=True)
    print("=" * 72, flush=True)

    with sync_playwright() as p:
        cdp_browser = None
        try:
            cdp_browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222", timeout=15000)
        except Exception as cdp_err:
            print(f"  CDP 9222 connect skipped ({cdp_err}); using local Chrome profile.", flush=True)
            cdp_browser = None

        if cdp_browser and cdp_browser.contexts:
            context = cdp_browser.contexts[0]
            page = context.new_page()
            print("  Connected to active logged-in Chrome CDP (9222).", flush=True)
        else:
            context = p.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                channel="chrome",
                headless=args.headless and not args.wait_for_login,
                no_viewport=True,
                ignore_default_args=["--enable-automation"],
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--start-maximized",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                ],
            )
            page = context.pages[0] if context.pages else context.new_page()
            page.add_init_script("Object.defineProperty(navigator, 'webdriver', { get: () => undefined });")

        # ----------------------------------------------------------------------
        # Step 1: Login Verification
        # ----------------------------------------------------------------------
        if args.wait_for_login:
            print("\n[Step 1/5] Opening Naukri.com in interactive browser for login...", flush=True)
            page.goto("https://www.naukri.com/nlogin/login", wait_until="domcontentloaded", timeout=30000)
            print("  Please log into Naukri in the open Chrome window if not already logged in.", flush=True)
            print("  Press ENTER here in console when you see your Naukri homepage/profile...", flush=True)
            input("  Waiting for login... Press ENTER to continue: ")
        else:
            print("\n[Step 1/5] Checking Naukri session credentials...", flush=True)
            is_in = ensure_naukri_logged_in(context, page)
            if not is_in:
                print("  Naukri session not logged in. Re-run with --wait-for-login to sign in once.", flush=True)

        # ----------------------------------------------------------------------
        # Step 2: Daily Profile Resume Boost (Resdex Algorithm)
        # ----------------------------------------------------------------------
        if not args.no_profile_boost:
            print("\n[Step 2/5] Boosting Profile Search Ranking (Resdex) via Daily Resume Timestamp Refresh...", flush=True)
            default_pdf = Path("data/master/Your_Resume.pdf")
            if default_pdf.exists():
                boosted = upload_resume_to_naukri_profile(page, str(default_pdf))
                if boosted:
                    print(f"  Successfully refreshed resume timestamp on Naukri profile ({default_pdf.name}).", flush=True)
                else:
                    print("  Notice: Could not automatically update profile resume timestamp. Continuing...", flush=True)
        else:
            print("\n[Step 2/5] Profile Resume Boost skipped by flag.", flush=True)

        # ----------------------------------------------------------------------
        # Step 3: Scrape Recommended Jobs & Target Search Queries
        # ----------------------------------------------------------------------
        print(f"\n[Step 3/5] Scraping Naukri Recommended Jobs & Strategy/Consulting Openings...", flush=True)
        scraped_postings = scrape_naukri_jobs_with_page(page, max_per_query=15)
        print(f"  Found {len(scraped_postings)} actionable Naukri job listings.", flush=True)

        with get_session() as session:
            if scraped_postings:
                counts = ingest_postings(session, scraped_postings)
                print(f"  Ingested Naukri postings into SQLite DB: {counts}", flush=True)
                rank_jobs_to_top_50(session, profile=profile, use_llm=False)

            already_applied = {
                a.job_id
                for a in session.exec(select(Application)).all()
                if a.status != ApplicationStatus.PREPARED
            }
            session_applied_count = 0

            # ------------------------------------------------------------------
            # Step 4: Apply to Naukri Jobs (1-Click & Chatbot Solver)
            # ------------------------------------------------------------------
            use_ai_mode = args.use_ai or settings.is_ai_enabled()
            print(f"\n[Step 4/5] Applying to Naukri Openings (Mode: {'AI' if use_ai_mode else 'Non-AI'})...", flush=True)
            naukri_jobs = [
                j
                for j in session.exec(select(Job).where(Job.source == "naukri")).all()
                if j.id not in already_applied and j.status != JobStatus.SKIPPED
            ]
            print(f"  Found {len(naukri_jobs)} unapplied Naukri openings in DB.", flush=True)

            similar_queue = []
            for idx, job in enumerate(naukri_jobs[: args.max_jobs], 1):
                if session_applied_count >= args.target_total:
                    print(f"  Reached target total of {args.target_total} session applications!", flush=True)
                    break

                res, cov = tailor_resume_and_cover_note(session, job, profile=profile, use_llm=use_ai_mode)
                res.approved = True
                cov.approved = True
                job.status = JobStatus.SHORTLISTED
                session.add(res)
                session.add(cov)
                session.add(job)
                session.commit()

                out = apply_naukri_job(page, session, job=job, resume=res)
                if out.get("browser_submitted"):
                    already_applied.add(job.id)
                    session_applied_count += 1
                    if not args.no_similar_jobs and out.get("similar_postings"):
                        similar_queue.extend(out["similar_postings"])

                print(
                    f"  [Naukri Job {idx}/{len(naukri_jobs[:args.max_jobs])} | Session Apps: {session_applied_count} | Total DB: {len(already_applied)}] "
                    f"Apply [{out.get('company')} — {out.get('title')}] "
                    f"| Submitted: {out.get('browser_submitted')} | Chatbot Fields: {len(out.get('filled_fields', []))} "
                    f"| Proof: {out.get('proof_screenshot', '')}",
                    flush=True,
                )

            # ------------------------------------------------------------------
            # Step 5: Process Similar Jobs from Confirmation Screen
            # ------------------------------------------------------------------
            if not args.no_similar_jobs and similar_queue and session_applied_count < args.target_total:
                print(f"\n[Step 5/5] Processing {len(similar_queue)} 'Similar Jobs' from confirmation pages...", flush=True)
                sim_counts = ingest_postings(session, similar_queue)
                sim_ids = {sp.source_id for sp in similar_queue}
                sim_jobs = [
                    j
                    for j in session.exec(select(Job).where(Job.source == "naukri")).all()
                    if j.source_id in sim_ids and j.id not in already_applied and j.status != JobStatus.SKIPPED
                ]
                for s_idx, s_job in enumerate(sim_jobs, 1):
                    if session_applied_count >= args.target_total:
                        break
                    res, cov = tailor_resume_and_cover_note(session, s_job, profile=profile, use_llm=use_ai_mode)
                    res.approved = True
                    cov.approved = True
                    s_job.status = JobStatus.SHORTLISTED
                    session.add(res)
                    session.add(cov)
                    session.add(s_job)
                    session.commit()

                    s_out = apply_naukri_job(page, session, job=s_job, resume=res)
                    if s_out.get("browser_submitted"):
                        already_applied.add(s_job.id)
                        session_applied_count += 1
                    print(
                        f"  [Similar Job {s_idx}/{len(sim_jobs)} | Session Apps: {session_applied_count}] "
                        f"Apply [{s_out.get('company')} — {s_out.get('title')}] | Submitted: {s_out.get('browser_submitted')}",
                        flush=True,
                    )

            final_total = sum(
                1 for a in session.exec(select(Application)).all() if a.status != ApplicationStatus.PREPARED
            )
            print("=" * 72, flush=True)
            print(f"  Naukri Session Complete! New Applications Submitted This Session: {session_applied_count}", flush=True)
            print(f"  Total Applications Across All Channels in DB: {final_total}", flush=True)
            print(f"  View real-time dashboard proof at http://127.0.0.1:8050/ (IST)", flush=True)
            print("=" * 72, flush=True)

        if cdp_browser:
            try:
                page.close()
            except Exception:
                pass
        else:
            context.close()


if __name__ == "__main__":
    main()

