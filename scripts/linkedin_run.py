"""Zero-AI Daily Autonomous Runner:
1. Opens the persistent Chrome profile (`data/chrome_profile`).
2. If `--wait-for-login` is passed (or if LinkedIn isn't logged in yet), opens LinkedIn + Gmail Web
   in a visible Chrome window so the user can sign in once.
3. Scrapes LinkedIn 'Hiring Now' Feed & Content Search posts (`@` emails), tailors exact-format PDF resumes,
   and sends personalized 'Why I'm Best for the Role' emails with the PDF attached via Gmail Web.
4. Scrapes LinkedIn Jobs across Hyderabad, Bengaluru, PreferredCity2 (PreferredCity2), and India, tailors exact-format
   PDF resumes, and submits LinkedIn Easy Apply applications (with 19 LPA Current CTC, 25 LPA Expected CTC,
   Immediate joiner / Dec 20 joining date).
5. Logs every application + proof screenshot to SQLite so it appears immediately on `http://127.0.0.1:8050/`.
"""

from __future__ import annotations

import argparse
import random
import sys
import time
from sqlmodel import select

from app.apply.form_assist import fill_and_submit_external_form
from app.apply.linkedin_bot import (
    apply_linkedin_easy_apply,
    apply_via_gmail_web,
    apply_via_linkedin_connect_and_message,
)
from app.config import logger, settings
from app.db import get_session, init_db
from app.inbox.watcher import (
    scrape_similar_jobs_from_linkedin_applied_emails,
    sync_gmail_web_replies,
)
from app.models import Application, ApplicationStatus, CoverNote, Job, JobScore, JobStatus, Resume, now_ist
from app.pipeline.ingest import ingest_postings
from app.pipeline.rank import rank_jobs_to_top_50
from app.resume.profile import load_profile
from app.resume.tailor import tailor_resume_and_cover_note
from app.sources.linkedin import (
    DEFAULT_LINKEDIN_ROLE_QUERIES,
    free_chrome_profile_locks,
    get_chrome_profile_dir,
    scrape_linkedin_hiring_posts_with_page,
    scrape_linkedin_jobs_with_page,
)


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="Zero-AI LinkedIn Jobs + Hiring Feed Posts Auto-Applier")
    parser.add_argument(
        "--wait-for-login",
        action="store_true",
        help="Wait up to 5 minutes in visible Chrome for one-time LinkedIn & Gmail Web sign-in",
    )
    parser.add_argument("--max-posts", type=int, default=150, help="Max LinkedIn 'Hiring Now' email/form posts to apply per run")
    parser.add_argument("--feed-passes", type=int, default=25, help="Scroll passes on LinkedIn Home Feed per run")
    parser.add_argument("--max-jobs", type=int, default=10, help="Max LinkedIn Jobs to Easy-Apply per run (capped for account safety)")
    parser.add_argument("--min-easy-apply-score", type=float, default=70.0, help="Minimum JobScore.final_score required for LinkedIn Easy Apply")
    parser.add_argument("--target-total", type=int, default=150, help="Target total submitted applications across LinkedIn + Gmail")
    parser.add_argument("--skip-scrape", action="store_true", help="Apply to already-scraped LinkedIn posts/jobs in DB")
    parser.add_argument("--headless", action="store_true", help="Run Chrome headless (after initial login is saved)")
    parser.add_argument("--use-ai", action="store_true", help="Explicitly opt into Gemini AI tailoring (defaults to Non-AI 0-credit mode)")
    parser.add_argument("--no-easy-apply", action="store_true", help="Disable LinkedIn Easy Apply")
    parser.add_argument("--no-home-posts", action="store_true", help="Disable scraping & autofilling LinkedIn Home Feed posts")
    parser.add_argument("--no-mail-outreach", action="store_true", help="Disable Gmail Web outreach to 'Hiring Now' posts")
    parser.add_argument("--no-similar-jobs", action="store_true", help="Disable scraping Similar Jobs from Gmail confirmation emails")
    parser.add_argument("--no-supervision", action="store_true", help="Disable parallel supervisor and self-trainer")
    args = parser.parse_args()

    print("[JobPilot Worker] Process started. Initializing database and profile...", flush=True)
    settings.ensure_dirs()
    if not args.use_ai:
        settings.set_ai_enabled(False)
    init_db()
    profile = load_profile()
    profile_dir = get_chrome_profile_dir()
    print(f"[JobPilot Worker] Candidate: {profile.contact.name} ({profile.contact.email})", flush=True)
    print(f"[JobPilot Worker] Initializing Chrome browser profile ({'headless' if args.headless else 'visible'})...", flush=True)
    free_chrome_profile_locks(profile_dir)

    from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]

    with sync_playwright() as p:
        cdp_browser = None
        try:
            cdp_browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222", timeout=15000)
        except Exception as cdp_err:
            print(f"[JobPilot Worker] CDP 9222 connect skipped ({cdp_err}); using local Chrome profile.", flush=True)
            cdp_browser = None

        if cdp_browser and cdp_browser.contexts:
            context = cdp_browser.contexts[0]
            page = context.new_page()
            print("[JobPilot Worker] Connected to active logged-in Chrome CDP (9222).", flush=True)
        else:
            context = p.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                channel="chrome",
                headless=args.headless and not args.wait_for_login,
                no_viewport=True,
                ignore_default_args=["--enable-automation"],
                args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
            )
            page = context.pages[0] if context.pages else context.new_page()

        if args.wait_for_login:
            gmail_page = context.new_page()
            try:
                gmail_page.goto("https://mail.google.com/", wait_until="domcontentloaded", timeout=30000)
            except Exception:
                pass
            page.bring_to_front()
            page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded", timeout=30000)
            try:
                u_el = page.locator("#username").first
                if u_el.count() > 0:
                    u_el.fill("your.email@example.com")
                page.evaluate(
                    """() => {
                        const b = document.createElement('div');
                        b.innerText = '🚀 JobPilot Automation Browser — Please sign in to LinkedIn (Tab 1) and Gmail (Tab 2) inside THIS window!';
                        b.style.cssText = 'background:#4F46E5;color:#fff;padding:12px;text-align:center;font-weight:bold;font-size:15px;position:fixed;top:0;left:0;right:0;z-index:999999;';
                        document.body.prepend(b);
                    }"""
                )
            except Exception:
                pass
            print(
                "\n======================================================================\n"
                "NEW MAXIMIZED CHROME WINDOW OPENED (JobPilot Profile)!\n"
                "1. Please sign in to LinkedIn in Tab 1 of this new Chrome window.\n"
                "2. Please sign in to Gmail Web (your.email@example.com) in Tab 2.\n"
                "Waiting automatically until LinkedIn reaches your Home Feed (/feed)...\n"
                "======================================================================",
                flush=True,
            )
            # Poll up to 5 minutes across all tabs for the user to complete login
            for _ in range(150):
                page.wait_for_timeout(2000)
                all_urls = [pg.url.lower() for pg in context.pages]
                li_logged_in = any("/feed" in u or "/jobs" in u or "/mynetwork" in u for u in all_urls)
                if li_logged_in:
                    print("LinkedIn login detected in JobPilot Chrome profile! Starting autonomous scrape & apply...", flush=True)
                    page.wait_for_timeout(3000)
                    break

        post_postings = []
        job_postings = []
        if not args.skip_scrape:
            # ------------------------------------------------------------------
            # STEP 1: Scrape LinkedIn Home Feed & 'Hiring Now' Posts (Emails & Forms)
            # ------------------------------------------------------------------
            if not args.no_home_posts or not args.no_mail_outreach:
                passes = max(args.feed_passes, 15)
                print(f"\n[Step 1/5] Deep-scanning LinkedIn Home Feed ({passes} passes) & Hiring Posts for daily openings (emails & forms)...", flush=True)
                post_postings = scrape_linkedin_hiring_posts_with_page(page, scroll_feed_passes=passes)
                print(f"Found {len(post_postings)} actionable LinkedIn hiring posts & external forms from feed.", flush=True)
            else:
                print("\n[Step 1/5] Home Feed & Hiring Posts scan skipped (unchecked).", flush=True)

            # ------------------------------------------------------------------
            # STEP 2: Scrape LinkedIn Jobs (rotated small query subset to avoid rate limits)
            # ------------------------------------------------------------------
            if not args.no_easy_apply:
                hour_bucket = int(time.time() // 3600)
                q_count = len(DEFAULT_LINKEDIN_ROLE_QUERIES)
                rotated_queries = [
                    DEFAULT_LINKEDIN_ROLE_QUERIES[(hour_bucket + i) % q_count]
                    for i in range(min(4, q_count))
                ]
                print(f"\n[Step 2/5] Searching LinkedIn Easy Apply Jobs (rotated {len(rotated_queries)} queries, max 5/query)...", flush=True)
                job_postings = scrape_linkedin_jobs_with_page(page, queries=rotated_queries, max_per_query=5)
                print(f"Found {len(job_postings)} LinkedIn Easy Apply Job listings.", flush=True)
            else:
                print("\n[Step 2/5] Easy Apply Jobs scan skipped (Easy Apply unchecked).", flush=True)

        with get_session() as session:
            all_scraped = post_postings + job_postings
            if all_scraped:
                counts = ingest_postings(session, all_scraped)
                print(f"Ingested LinkedIn items into DB: {counts}", flush=True)
                rank_jobs_to_top_50(session, profile=profile, use_llm=False)

            already_applied = {
                a.job_id
                for a in session.exec(select(Application)).all()
                if a.status != ApplicationStatus.PREPARED
                and ("Sent: True" in (a.notes or "") or "Submitted: True" in (a.notes or "") or "Browser submit clicked: True" in (a.notes or ""))
            }
            already_applied_all = {
                a.job_id
                for a in session.exec(select(Application)).all()
                if a.status != ApplicationStatus.PREPARED
            }
            session_applied_count = 0

            # ------------------------------------------------------------------
            # STEP 3: Apply to LinkedIn Home Feed Posts & 'Hiring Now' Openings
            # Direct Email via Gmail Web or External Form Autofill
            # ------------------------------------------------------------------
            use_ai_mode = settings.is_ai_enabled()
            if not args.no_home_posts or not args.no_mail_outreach:
                print(f"\n[Step 3/5] Tailoring exact-format resumes & applying to Home Feed openings (Mode: {'AI' if use_ai_mode else 'Non-AI'})...", flush=True)
                li_posts = sorted(
                    [
                        j
                        for j in session.exec(select(Job).where(Job.source == "linkedin_post")).all()
                        if j.id not in already_applied and j.status != JobStatus.SKIPPED
                    ],
                    key=lambda j: (
                        "[LINKEDIN HOME FEED POST]" in (j.description_text or ""),
                        j.id or 0,
                    ),
                    reverse=True,
                )
                if not li_posts:
                    print("  Notice: All previously saved LinkedIn hiring posts/forms in DB have already been processed.", flush=True)
                    print("  No new unapplied recruiter posts found in this scan cycle.", flush=True)
                else:
                    print(f"  Found {len(li_posts)} unapplied hiring posts/forms to process.", flush=True)
                for idx, job in enumerate(li_posts[: args.max_posts], 1):
                    if session_applied_count >= args.target_total:
                        break

                    target_url = (job.apply_url or job.url or "").strip()
                    is_email_target = target_url.startswith("mailto:") or ("@" in target_url and not target_url.startswith("http"))
                    is_connect_dm_target = "linkedin.com/in/" in target_url.lower()

                    if is_email_target and args.no_mail_outreach:
                        continue
                    if not is_email_target and args.no_home_posts:
                        continue

                    res, cov = tailor_resume_and_cover_note(session, job, profile=profile, use_llm=use_ai_mode)
                    res.approved = True
                    cov.approved = True
                    job.status = JobStatus.SHORTLISTED
                    session.add(res)
                    session.add(cov)
                    session.add(job)
                    session.commit()

                    if is_email_target:
                        out = apply_via_gmail_web(page, session, job=job, resume=res, profile=profile, use_llm=use_ai_mode)
                        action_type = "Emailed"
                        target_disp = out.get("recipient_email", target_url)
                    elif is_connect_dm_target:
                        out = apply_via_linkedin_connect_and_message(page, session, job=job, resume=res, profile=profile)
                        action_type = "LinkedIn Connect/DM"
                        target_disp = out.get("profile_url", target_url)
                    else:
                        out = fill_and_submit_external_form(page, session, job=job, resume=res, profile=profile)
                        action_type = "Form Autofilled & Submitted"
                        target_disp = out.get("apply_url", target_url)

                    if out.get("browser_submitted") or out.get("status") == "applied":
                        already_applied.add(job.id)
                        already_applied_all.add(job.id)
                        session_applied_count += 1
                    print(
                        f"  [Feed Post {idx}/{len(li_posts[:args.max_posts])} | Session Apps: {session_applied_count} | Total DB: {len(already_applied_all)}] {action_type} {target_disp} "
                        f"({out['company']} — {out['title']}) | Submitted: {out['browser_submitted']} "
                        f"| Resume: {out['resume_used']} | Proof: {out['proof_screenshot']}",
                        flush=True,
                    )
            else:
                print("\n[Step 3/5] Home Feed Posts & Gmail Outreach skipped (unchecked by user).", flush=True)

            # ------------------------------------------------------------------
            # STEP 4A: Apply to LinkedIn Jobs via Easy Apply Bot (ONLY very relevant + capped)
            # ------------------------------------------------------------------
            li_daily_cap_hit = False
            li_restricted = False
            if not args.no_easy_apply and args.max_jobs > 0:
                score_rows = session.exec(select(JobScore)).all()
                score_map = {
                    sr.job_id: float(sr.final_score or 0.0)
                    for sr in score_rows
                    if sr.worth_applying
                }
                print(
                    f"\n[Step 4A/6] Filtering LinkedIn Easy Apply to very relevant jobs "
                    f"(score >= {args.min_easy_apply_score:.1f}, max {args.max_jobs} per 5h window; Mode: {'AI' if use_ai_mode else 'Non-AI'})...",
                    flush=True,
                )
                li_jobs = sorted(
                    [
                        j
                        for j in session.exec(select(Job).where(Job.source == "linkedin")).all()
                        if j.id not in already_applied
                        and j.status != JobStatus.SKIPPED
                        and score_map.get(j.id, 0.0) >= args.min_easy_apply_score
                    ],
                    key=lambda j: score_map.get(j.id, 0.0),
                    reverse=True,
                )
                print(f"  Selected {len(li_jobs[:args.max_jobs])} high-relevance Easy Apply jobs out of {len(li_jobs)} eligible.", flush=True)
                for idx, job in enumerate(li_jobs[: args.max_jobs], 1):
                    if session_applied_count >= args.target_total:
                        break
                    res, cov = tailor_resume_and_cover_note(session, job, profile=profile, use_llm=use_ai_mode)
                    res.approved = True
                    cov.approved = True
                    job.status = JobStatus.SHORTLISTED
                    session.add(res)
                    session.add(cov)
                    session.add(job)
                    session.commit()

                    out = apply_linkedin_easy_apply(page, session, job=job, resume=res)
                    if out.get("browser_submitted") or out.get("status") == "applied":
                        already_applied.add(job.id)
                        already_applied_all.add(job.id)
                        session_applied_count += 1
                    print(
                        f"  [Job {idx}/{len(li_jobs[:args.max_jobs])} | Score: {score_map.get(job.id, 0.0):.1f} | Session Apps: {session_applied_count} | Total DB: {len(already_applied_all)}] LinkedIn Apply [{out['company']} — {out['title']}] "
                        f"| Fields: {len(out.get('filled_fields', []))} | Submitted: {out.get('browser_submitted')} "
                        f"| Resume: {out.get('resume_used', '')} | Proof: {out.get('proof_screenshot', '')}",
                        flush=True,
                    )
                    err_txt = f"{out.get('error', '')} {out.get('note', '')}".lower()
                    if any(k in err_txt for k in ("restricted", "unusual activity", "security verification", "checkpoint")):
                        print("  [Supervisor Notice] LinkedIn restriction/verification detected — stopping Easy Apply immediately.", flush=True)
                        li_restricted = True
                        break
                    if out.get("daily_limit_reached") and not out.get("browser_submitted"):
                        print(
                            "  [Supervisor Notice] LinkedIn's 24-hour Easy Apply submission cap reached. "
                            "Job saved on LinkedIn and queued as SHORTLISTED for next cycle.",
                            flush=True,
                        )
                        li_daily_cap_hit = True
                        break
                    if idx < len(li_jobs[: args.max_jobs]):
                        time.sleep(random.uniform(12.0, 25.0))
                    if idx % 25 == 0:
                        try:
                            sync_gmail_web_replies(session, page=page)
                        except Exception:
                            pass
            else:
                print("\n[Step 4A/6] LinkedIn Easy Apply skipped (unchecked by user).", flush=True)

            # ------------------------------------------------------------------
            # STEP 4B: Scrape & Apply to 'Similar Jobs' from LinkedIn 'Application Sent' Emails in Gmail
            # ------------------------------------------------------------------
            if not args.no_similar_jobs:
                print(
                    f"\n[Step 4B/6] Scanning Gmail 'Your application was sent' confirmation emails for Similar Jobs "
                    f"(Mode: {'AI' if use_ai_mode else 'Non-AI + Supervisor'})...",
                    flush=True,
                )
                similar_postings = scrape_similar_jobs_from_linkedin_applied_emails(page, session=session, max_emails=20)
                print(f"Found {len(similar_postings)} supervised 'Similar Jobs' inside Gmail confirmation emails.", flush=True)
                if similar_postings:
                    sim_counts = ingest_postings(session, similar_postings)
                    print(f"Ingested Gmail Similar Jobs into DB: {sim_counts}", flush=True)
                    rank_jobs_to_top_50(session, profile=profile, use_llm=False)

                    sim_ext_ids = {sp.source_id for sp in similar_postings}
                    sim_jobs = [
                        j
                        for j in session.exec(select(Job).where(Job.source == "linkedin")).all()
                        if j.source_id in sim_ext_ids and j.id not in already_applied and j.status != JobStatus.SKIPPED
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

                        if not li_daily_cap_hit and not args.no_easy_apply:
                            s_out = apply_linkedin_easy_apply(page, session, job=s_job, resume=res)
                            if s_out.get("browser_submitted"):
                                already_applied.add(s_job.id)
                                already_applied_all.add(s_job.id)
                                session_applied_count += 1
                            print(
                                f"  [Similar Job {s_idx}/{len(sim_jobs)} | Session Apps: {session_applied_count} | Total DB: {len(already_applied_all)}] "
                                f"LinkedIn Apply [{s_out['company']} — {s_out['title']}] "
                                f"| Submitted: {s_out['browser_submitted']} | Resume: {s_out['resume_used']}",
                                flush=True,
                            )
                            if s_out.get("daily_limit_reached") and not s_out.get("browser_submitted"):
                                li_daily_cap_hit = True
                        else:
                            print(
                                f"  [Similar Job {s_idx}/{len(sim_jobs)}] Tailored & Shortlisted [{s_job.company} — {s_job.title}] "
                                f"(Resume: {res.file_path_pdf}) — Ready for Easy Apply once LinkedIn 24h cap resets.",
                                flush=True,
                            )
            else:
                print("\n[Step 4B/6] Gmail Similar Jobs extraction skipped (unchecked by user).", flush=True)

            # ------------------------------------------------------------------
            # STEP 5: Sync Gmail Web Inbox for HR & Recruiter Replies
            # ------------------------------------------------------------------
            print("\n[Step 5/5] Scanning Gmail Web Inbox for HR & Recruiter Replies...", flush=True)
            synced_replies = sync_gmail_web_replies(session, page=page)
            final_total = sum(
                1 for a in session.exec(select(Application)).all() if a.status != ApplicationStatus.PREPARED
            )
            print(
                f"Synced {len(synced_replies)} new HR/recruiter replies into Dashboard & Kanban. "
                f"Total Submitted Applications on Dashboard: {final_total}.",
                flush=True,
            )

        if cdp_browser:
            try:
                page.close()
            except Exception:
                pass
        else:
            context.close()

        if li_restricted:
            sys.exit(42)


if __name__ == "__main__":
    main()

