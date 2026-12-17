"""Section 8: FastAPI + Jinja2 + HTMX + Tailwind Web Portal routes.
Includes all 8 views:
1. Dashboard (`/`)
2. Jobs Top 50 (`/jobs` + detail drawer `/jobs/{job_id}/drawer` + Shortlist/Skip/Tailor/Apply/Paste-URL)
3. Resume Studio (`/studio` + `/studio/{job_id}` + regenerate with instructions + approve + download PDF/DOCX)
4. Application Tracker Kanban (`/kanban` + status updates)
5. Inbox (`/inbox` + follow-up draft generator)
6. Settings (`/settings`)
7. Analytics (`/analytics`)
8. Export & Backup (`/export/applications.csv` + `/export/backup.db`)
"""

from __future__ import annotations

import csv
from datetime import timedelta
import io
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select

from app.apply.form_assist import (
    build_prefill_payload,
    launch_browser_and_prefill,
    mark_application_as_applied,
)
from app.apply.linkedin_bot import apply_linkedin_easy_apply, apply_via_gmail_web
from app.sources.linkedin import get_chrome_profile_dir
from app.config import settings
from app.db import get_db_session
from app.inbox.watcher import generate_followup_draft_for_application, sync_gmail_web_replies
from app.models import (
    Application,
    ApplicationMethod,
    ApplicationStatus,
    CoverNote,
    Job,
    JobScore,
    JobStatus,
    Message,
    Resume,
    RunLog,
    format_ist,
    now_ist,
    to_ist,
    utcnow,
    IST_TIMEZONE,
)
from app.pipeline.ingest import ingest_postings
from app.pipeline.rank import rank_jobs_to_top_50, record_not_interested_feedback
from app.resume.profile import load_preferences, load_profile, load_target_companies
from app.resume.tailor import tailor_resume_and_cover_note
from app.sources.feeds_and_alerts import fetch_job_from_pasted_url
from app.web.automation_manager import automation_runner

router = APIRouter()
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
templates.env.globals["is_ai_enabled"] = settings.is_ai_enabled
templates.env.globals["now_ist"] = now_ist
templates.env.filters["to_ist"] = to_ist
templates.env.filters["format_ist"] = format_ist


def _render_ai_toggle_button(ai_on: bool) -> str:
    if ai_on:
        return (
            '<button hx-post="/api/toggle-ai-mode" hx-target="#ai-mode-toggle-wrap" hx-swap="innerHTML" '
            'class="px-3 py-1.5 rounded font-semibold text-xs bg-indigo-600 text-white hover:bg-indigo-500 '
            'border border-indigo-400 shadow-sm flex items-center gap-1.5 cursor-pointer" '
            'title="Click to switch to Non-AI (Zero-AI Deterministic) Mode">'
            '<span class="inline-block w-2 h-2 rounded-full bg-emerald-300 animate-pulse"></span>'
            'Mode: AI (Gemini Flash-Lite)</button>'
        )
    return (
        '<button hx-post="/api/toggle-ai-mode" hx-target="#ai-mode-toggle-wrap" hx-swap="innerHTML" '
        'class="px-3 py-1.5 rounded font-semibold text-xs bg-amber-600 text-white hover:bg-amber-500 '
        'border border-amber-400 shadow-sm flex items-center gap-1.5 cursor-pointer" '
        'title="Click to switch to AI (Gemini Flash-Lite) Mode">'
        '<span class="inline-block w-2 h-2 rounded-full bg-amber-200"></span>'
        'Mode: Non-AI (Rule Engine)</button>'
    )


@router.post("/api/toggle-ai-mode", response_class=HTMLResponse)
def toggle_ai_mode_endpoint(
    enabled: Optional[bool] = Query(default=None),
) -> HTMLResponse:
    """Toggle between AI Mode (Gemini Flash-Lite) and Non-AI Mode (Rule Engine)."""
    current = settings.is_ai_enabled()
    target_state = (not current) if enabled is None else bool(enabled)
    new_state = settings.set_ai_enabled(target_state)
    return HTMLResponse(_render_ai_toggle_button(new_state))


@router.get("/api/automation/status", response_class=HTMLResponse)
def get_automation_status_endpoint(request: Request) -> HTMLResponse:
    """HTMX polling endpoint for automation live status and stream logs."""
    is_running = automation_runner.is_running()
    return templates.TemplateResponse(
        request,
        "partials/automation_panel.html",
        {
            "is_running": is_running,
            "recent_logs": automation_runner.get_recent_logs(),
            "params": automation_runner.get_params(),
        },
    )


@router.post("/api/automation/start", response_class=HTMLResponse)
def start_automation_endpoint(
    request: Request,
    ai_mode: str = Form(default="without_ai"),
    supervision: Optional[str] = Form(default=None),
    direct_portals: Optional[str] = Form(default=None),
    ats_boards: Optional[str] = Form(default=None),
    amazon_jobs: Optional[str] = Form(default=None),
    iimjobs: Optional[str] = Form(default=None),
    wellfound: Optional[str] = Form(default=None),
    remote_jobs: Optional[str] = Form(default=None),
    easy_apply: Optional[str] = Form(default=None),
    home_posts: Optional[str] = Form(default=None),
    mail_outreach: Optional[str] = Form(default=None),
    similar_jobs: Optional[str] = Form(default=None),
    naukri_apply: Optional[str] = Form(default=None),
    scrape_first: Optional[str] = Form(default=None),
    max_jobs: int = Form(default=50),
) -> HTMLResponse:
    """Start background multi-portal automation with selected channels."""
    automation_runner.start(
        ai_mode=ai_mode,
        supervision=bool(supervision),
        direct_portals=bool(direct_portals),
        ats_boards=bool(ats_boards),
        amazon_jobs=bool(amazon_jobs),
        iimjobs=bool(iimjobs),
        wellfound=bool(wellfound),
        remote_jobs=bool(remote_jobs),
        easy_apply=bool(easy_apply),
        home_posts=bool(home_posts),
        mail_outreach=bool(mail_outreach or home_posts),
        similar_jobs=bool(similar_jobs),
        naukri_apply=bool(naukri_apply),
        scrape_first=bool(scrape_first),
        max_jobs=max(1, min(max_jobs, 300)),
    )
    return templates.TemplateResponse(
        request,
        "partials/automation_panel.html",
        {
            "is_running": True,
            "recent_logs": automation_runner.get_recent_logs(),
            "params": automation_runner.get_params(),
        },
    )


@router.post("/api/automation/stop", response_class=HTMLResponse)
def stop_automation_endpoint(request: Request) -> HTMLResponse:
    """Stop active background LinkedIn + Mail automation."""
    automation_runner.stop()
    return templates.TemplateResponse(
        request,
        "partials/automation_panel.html",
        {
            "is_running": False,
            "recent_logs": automation_runner.get_recent_logs(),
            "params": automation_runner.get_params(),
        },
    )


def _enrich_application_item(
    app_rec: Application,
    job: Optional[Job],
    resume: Optional[Resume],
    session: Optional[Session] = None,
    latest_msg_override: Optional[Message] = None,
    generated_files: Optional[set] = None,
) -> Dict[str, Any]:
    """Attach browser-servable `/generated/...` URLs for the tailored PDF resume, proof screenshot, and latest HR reply."""
    pdf_url = ""
    if resume and resume.file_path_pdf:
        pdf_name = Path(resume.file_path_pdf).name
        if generated_files is not None:
            if pdf_name in generated_files:
                pdf_url = f"/generated/{pdf_name}"
        elif (settings.generated_dir / pdf_name).exists():
            pdf_url = f"/generated/{pdf_name}"

    proof_url = ""
    if job and job.id:
        comp_slug = re.sub(r"[^a-z0-9]+", "_", job.company.lower()).strip("_")
        proof_name = f"proof_job_{job.id}_{comp_slug}.png"
        form_proof_name = f"proof_form_{job.id}_{comp_slug}.png"
        if generated_files is not None:
            if proof_name in generated_files:
                proof_url = f"/generated/{proof_name}"
            elif form_proof_name in generated_files:
                proof_url = f"/generated/{form_proof_name}"
        elif (settings.generated_dir / proof_name).exists():
            proof_url = f"/generated/{proof_name}"
        elif (settings.generated_dir / form_proof_name).exists():
            proof_url = f"/generated/{form_proof_name}"

    latest_msg: Optional[Message] = latest_msg_override
    if latest_msg is None and session is not None and app_rec.id:
        latest_msg = session.exec(
            select(Message)
            .where(Message.application_id == app_rec.id)
            .order_by(Message.received_at.desc())  # type: ignore[arg-type]
        ).first()

    notes_low = (app_rec.notes or "").lower()
    desc_low = (job.description_text or "").lower() if job else ""
    apply_url_low = (job.apply_url or "").lower() if job else ""
    if "similar" in notes_low or "similar" in desc_low:
        channel_type = "similar_jobs"
        channel_label = "Similar Job"
    elif "form" in notes_low or "form" in apply_url_low or "forms.gle" in apply_url_low or "typeform" in apply_url_low or "airtable" in apply_url_low:
        channel_type = "form"
        channel_label = "Home Feed Form"
    elif job and job.source == "linkedin_post":
        channel_type = "mail_outreach"
        channel_label = "Gmail Outreach"
    else:
        channel_type = "easy_apply"
        channel_label = "LinkedIn Easy Apply"

    applied_ist = to_ist(app_rec.applied_at)
    applied_date_str = applied_ist.strftime("%Y-%m-%d") if applied_ist else ""

    now_ist_dt = now_ist()
    today_str = now_ist_dt.strftime("%Y-%m-%d")
    yesterday_str = (now_ist_dt - timedelta(days=1)).strftime("%Y-%m-%d")

    if applied_ist:
        if applied_date_str == today_str:
            applied_time_formatted = f"Today, {applied_ist.strftime('%I:%M %p IST')}"
        elif applied_date_str == yesterday_str:
            applied_time_formatted = f"Yesterday, {applied_ist.strftime('%I:%M %p IST')}"
        else:
            applied_time_formatted = applied_ist.strftime("%d %b %Y, %I:%M %p IST")
    else:
        applied_time_formatted = ""

    return {
        "app": app_rec,
        "job": job,
        "resume": resume,
        "pdf_url": pdf_url,
        "proof_url": proof_url,
        "latest_msg": latest_msg,
        "channel_type": channel_type,
        "channel_label": channel_label,
        "applied_date_str": applied_date_str,
        "applied_time_formatted": applied_time_formatted,
    }


@router.get("/", response_class=HTMLResponse)
def dashboard_page(
    request: Request,
    session_filter: str = Query(default="all"),
    channel_filter: str = Query(default="all"),
    status_filter: str = Query(default="all"),
    q: str = Query(default=""),
    page_num: int = Query(default=1, ge=1),
    session: Session = Depends(get_db_session),
) -> HTMLResponse:
    """1. Fast, paginated Overview Dashboard: KPIs, recent HR replies, automation controls, and searchable applications."""
    all_jobs = list(session.exec(select(Job)).all())
    jobs_map = {j.id: j for j in all_jobs if j.id is not None}
    all_apps = list(session.exec(select(Application)).all())
    all_resumes = list(session.exec(select(Resume)).all())
    resumes_map = {r.id: r for r in all_resumes if r.id is not None}
    all_messages = list(
        session.exec(select(Message).order_by(Message.received_at.desc())).all()  # type: ignore[arg-type]
    )
    latest_msg_by_app: Dict[int, Message] = {}
    for m in all_messages:
        if m.application_id and m.application_id not in latest_msg_by_app:
            latest_msg_by_app[m.application_id] = m

    generated_files = {p.name for p in settings.generated_dir.iterdir()} if settings.generated_dir.exists() else set()

    easy_apply_count = 0
    mail_outreach_count = 0
    form_count = 0
    similar_jobs_count = 0
    for a in all_apps:
        j = jobs_map.get(a.job_id)
        if not j:
            continue
        notes_low = (a.notes or "").lower()
        apply_url_low = (j.apply_url or "").lower()
        if "similar" in notes_low:
            similar_jobs_count += 1
        elif "form" in notes_low or "forms.gle" in apply_url_low or "airtable" in apply_url_low or "typeform" in apply_url_low:
            form_count += 1
        elif j.source == "linkedin":
            easy_apply_count += 1
        elif j.source == "linkedin_post":
            mail_outreach_count += 1

    total_submitted = len(all_apps)
    hr_responses_count = len(all_messages)
    responded_apps = sum(
        1
        for a in all_apps
        if a.status
        in (
            ApplicationStatus.ACKNOWLEDGED,
            ApplicationStatus.SCREENING,
            ApplicationStatus.INTERVIEW,
            ApplicationStatus.OFFER,
            ApplicationStatus.REJECTED,
        )
    )
    response_rate = round((responded_apps / total_submitted) * 100.0, 1) if total_submitted else 0.0

    now = now_ist()
    today_str = now.strftime("%Y-%m-%d")
    yesterday_str = (now - timedelta(days=1)).strftime("%Y-%m-%d")

    submitted_apps: List[Dict[str, Any]] = []
    status_priority = {
        ApplicationStatus.OFFER: 5,
        ApplicationStatus.INTERVIEW: 4,
        ApplicationStatus.SCREENING: 3,
        ApplicationStatus.ACKNOWLEDGED: 2,
        ApplicationStatus.APPLIED: 1,
        ApplicationStatus.REJECTED: 0,
    }
    for a in sorted(
        all_apps,
        key=lambda x: (status_priority.get(x.status, 0), (to_ist(x.applied_at) or now)),
        reverse=True,
    ):
        j = jobs_map.get(a.job_id)
        res = resumes_map.get(a.resume_id) if a.resume_id else None
        if j and a.status != ApplicationStatus.PREPARED:
            submitted_apps.append(
                _enrich_application_item(
                    a,
                    j,
                    res,
                    session=None,
                    latest_msg_override=latest_msg_by_app.get(a.id) if a.id else None,
                    generated_files=generated_files,
                )
            )

    # Collect available distinct sessions (dates)
    date_counts: Dict[str, int] = {}
    for item in submitted_apps:
        d_str = item["applied_date_str"]
        if d_str:
            date_counts[d_str] = date_counts.get(d_str, 0) + 1

    sorted_dates = sorted(date_counts.keys(), reverse=True)
    available_sessions = [("all", f"All Dates ({total_submitted})")]
    if today_str in date_counts:
        available_sessions.append(("today", f"Today ({now.strftime('%d %b')}) — {date_counts[today_str]}"))
    if yesterday_str in date_counts:
        available_sessions.append(("yesterday", f"Yesterday ({(now - timedelta(days=1)).strftime('%d %b')}) — {date_counts[yesterday_str]}"))
    for d in sorted_dates[:14]:
        if d not in (today_str, yesterday_str):
            try:
                from datetime import datetime as dt_cls
                d_label = dt_cls.strptime(d, "%Y-%m-%d").strftime("%d %b %Y")
            except Exception:
                d_label = d
            available_sessions.append((d, f"{d_label} — {date_counts[d]}"))

    available_channels = [
        ("all", f"All Channels ({total_submitted})"),
        ("easy_apply", f"Portal & Easy Apply ({easy_apply_count})"),
        ("mail_outreach", f"Gmail Outreach ({mail_outreach_count})"),
        ("form", f"Feed Forms ({form_count})"),
        ("similar_jobs", f"Similar Jobs ({similar_jobs_count})"),
    ]

    available_statuses = [
        ("all", f"All Statuses ({total_submitted})"),
        ("applied", f"Applied ({total_submitted - responded_apps})"),
        ("replied", f"Replied & Interviews ({responded_apps})"),
    ]

    q_low = (q if isinstance(q, str) else "").strip().lower()
    filtered_apps = []
    for item in submitted_apps:
        app_date = item["applied_date_str"]
        ch_type = item["channel_type"]
        status_val = item["app"].status.value

        if session_filter == "today":
            if app_date != today_str:
                continue
        elif session_filter == "yesterday":
            if app_date != yesterday_str:
                continue
        elif session_filter != "all" and session_filter:
            if app_date != session_filter:
                continue

        if channel_filter != "all" and channel_filter:
            if ch_type != channel_filter:
                continue

        if status_filter == "applied":
            if status_val != "applied":
                continue
        elif status_filter == "replied":
            if status_val not in ("acknowledged", "screening", "interview", "offer"):
                continue

        if q_low:
            hay = f"{item['job'].company} {item['job'].title} {item['job'].source}".lower()
            if q_low not in hay:
                continue

        filtered_apps.append(item)

    filtered_total = len(filtered_apps)
    filtered_easy_apply = sum(1 for x in filtered_apps if x["channel_type"] == "easy_apply")
    filtered_mail_outreach = sum(1 for x in filtered_apps if x["channel_type"] == "mail_outreach")
    filtered_hr_responses = sum(
        1 for x in filtered_apps if x["app"].status in (
            ApplicationStatus.ACKNOWLEDGED,
            ApplicationStatus.SCREENING,
            ApplicationStatus.INTERVIEW,
            ApplicationStatus.OFFER,
        )
    )
    filtered_response_rate = round((filtered_hr_responses / filtered_total) * 100.0, 1) if filtered_total else 0.0

    # Paginate applications table (50 rows per page for instant rendering)
    per_page = 50
    total_pages = max(1, (filtered_total + per_page - 1) // per_page)
    page_num = min(page_num if isinstance(page_num, int) else 1, total_pages)
    start_idx = (page_num - 1) * per_page
    paged_apps = filtered_apps[start_idx : start_idx + per_page]

    # Only show the 4 most recent HR replies on Overview; full list is in /inbox
    apps_map = {a.id: a for a in all_apps if a.id is not None}
    inbox_replies: List[Dict[str, Any]] = []
    for m in all_messages[:4]:
        app_rec = apps_map.get(m.application_id) if m.application_id else None
        job = jobs_map.get(app_rec.job_id) if app_rec else None
        inbox_replies.append({"msg": m, "app": app_rec, "job": job})

    scores = list(
        session.exec(select(JobScore).order_by(JobScore.final_score.desc()).limit(8)).all()  # type: ignore[arg-type]
    )
    top_picks = [(jobs_map[s.job_id], s) for s in scores if s.job_id in jobs_map]

    recent_runs = list(
        session.exec(select(RunLog).order_by(RunLog.started_at.desc()).limit(5)).all()  # type: ignore[arg-type]
    )

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "page": "dashboard",
            "total_submitted": total_submitted,
            "easy_apply_count": easy_apply_count,
            "mail_outreach_count": mail_outreach_count,
            "hr_responses_count": hr_responses_count,
            "response_rate": response_rate,
            "filtered_total": filtered_total,
            "filtered_easy_apply": filtered_easy_apply,
            "filtered_mail_outreach": filtered_mail_outreach,
            "filtered_hr_responses": filtered_hr_responses,
            "filtered_response_rate": filtered_response_rate,
            "session_filter": session_filter,
            "channel_filter": channel_filter,
            "status_filter": status_filter,
            "q": q,
            "page_num": page_num,
            "total_pages": total_pages,
            "start_idx": start_idx,
            "available_sessions": available_sessions,
            "available_channels": available_channels,
            "available_statuses": available_statuses,
            "top_picks": top_picks,
            "submitted_apps": paged_apps,
            "all_submitted_count": len(submitted_apps),
            "inbox_replies": inbox_replies,
            "recent_runs": recent_runs,
            "is_running": automation_runner.is_running(),
            "recent_logs": automation_runner.get_recent_logs(),
            "params": automation_runner.get_params(),
            "automation_params": automation_runner.get_params(),
            "now": now,
        },
    )


@router.get("/jobs", response_class=HTMLResponse)
def jobs_page(
    request: Request,
    status: Optional[str] = Query(default=None),
    remote_type: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    session: Session = Depends(get_db_session),
) -> HTMLResponse:
    """2. Jobs (Top 50): sortable, filterable table with detail drawer."""
    jobs = list(session.exec(select(Job)).all())
    scores_by_job = {s.job_id: s for s in session.exec(select(JobScore)).all()}

    rows = []
    for j in jobs:
        if status and j.status.value != status:
            continue
        if remote_type and j.remote_type != remote_type:
            continue
        if q:
            q_low = q.lower()
            if (
                q_low not in j.title.lower()
                and q_low not in j.company.lower()
                and q_low not in j.location.lower()
            ):
                continue
        sc = scores_by_job.get(j.id)  # type: ignore[arg-type]
        rows.append((j, sc))

    rows.sort(key=lambda pair: (pair[1].final_score if pair[1] else 0.0), reverse=True)
    return templates.TemplateResponse(
        request,
        "jobs.html",
        {
            "page": "jobs",
            "rows": rows[:50],
            "filter_status": status or "",
            "filter_remote": remote_type or "",
            "filter_q": q or "",
        },
    )


@router.get("/jobs/{job_id}/drawer", response_class=HTMLResponse)
def job_detail_drawer(
    request: Request,
    job_id: int,
    session: Session = Depends(get_db_session),
) -> HTMLResponse:
    """HTMX detail drawer showing description, match rationale, matched/missing skills, and actions."""
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    score = session.exec(select(JobScore).where(JobScore.job_id == job_id)).first()
    latest_resume = session.exec(
        select(Resume).where(Resume.job_id == job_id).order_by(Resume.version.desc())  # type: ignore[arg-type]
    ).first()
    return templates.TemplateResponse(
        request,
        "partials/job_drawer.html",
        {"job": job, "score": score, "resume": latest_resume},
    )


@router.post("/jobs/{job_id}/shortlist", response_class=HTMLResponse)
def shortlist_job_action(
    job_id: int,
    session: Session = Depends(get_db_session),
) -> HTMLResponse:
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.status = JobStatus.SHORTLISTED
    session.add(job)
    session.commit()
    return HTMLResponse(
        '<span class="px-2 py-1 text-xs rounded bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200">shortlisted</span>'
    )


@router.post("/jobs/{job_id}/skip", response_class=HTMLResponse)
def skip_job_action(
    job_id: int,
    session: Session = Depends(get_db_session),
) -> HTMLResponse:
    record_not_interested_feedback(session, job_id)
    return HTMLResponse(
        '<span class="px-2 py-1 text-xs rounded bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-300">skipped</span>'
    )


@router.post("/jobs/{job_id}/tailor")
def tailor_job_action(
    job_id: int,
    instructions: str = Form(default=""),
    session: Session = Depends(get_db_session),
) -> RedirectResponse:
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.status = JobStatus.SHORTLISTED
    session.add(job)
    session.commit()
    tailor_resume_and_cover_note(session, job, instructions=instructions, use_llm=False)
    return RedirectResponse(url=f"/studio/{job_id}", status_code=303)


@router.post("/jobs/{job_id}/apply-assist", response_class=HTMLResponse)
def apply_assist_action(
    request: Request,
    job_id: int,
    session: Session = Depends(get_db_session),
) -> HTMLResponse:
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    resume = session.exec(
        select(Resume).where(Resume.job_id == job_id).order_by(Resume.version.desc())  # type: ignore[arg-type]
    ).first()
    cover = session.exec(
        select(CoverNote).where(CoverNote.job_id == job_id).order_by(CoverNote.id.desc())  # type: ignore[arg-type]
    ).first()
    payload = build_prefill_payload(session, job, resume=resume, cover_note=cover)
    return templates.TemplateResponse(
        request,
        "partials/apply_card.html",
        {"job": job, "payload": payload, "resume": resume, "cover": cover},
    )


@router.post("/jobs/{job_id}/launch-browser", response_class=HTMLResponse)
def launch_browser_prefill_action(
    job_id: int,
    session: Session = Depends(get_db_session),
) -> HTMLResponse:
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    resume = session.exec(
        select(Resume).where(Resume.job_id == job_id).order_by(Resume.version.desc())  # type: ignore[arg-type]
    ).first()
    cover = session.exec(
        select(CoverNote).where(CoverNote.job_id == job_id).order_by(CoverNote.id.desc())  # type: ignore[arg-type]
    ).first()
    payload = build_prefill_payload(session, job, resume=resume, cover_note=cover)
    res = launch_browser_and_prefill(payload, headless=False)
    return HTMLResponse(
        f"<div class='text-xs text-indigo-600 dark:text-indigo-400 font-medium pt-1'>"
        f"Browser Pre-fill status: <code>{res['status']}</code> (Stopped before Submit — review &amp; click Submit in the browser, then click 'I Submitted' below).</div>"
    )


@router.post("/jobs/{job_id}/auto-apply")
def auto_apply_job_action(
    job_id: int,
    session: Session = Depends(get_db_session),
) -> RedirectResponse:
    """One-click Auto-Apply (LinkedIn Easy Apply or Gmail Web outreach only)."""
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    resume = session.exec(
        select(Resume).where(Resume.job_id == job_id).order_by(Resume.version.desc())  # type: ignore[arg-type]
    ).first()
    cover = session.exec(
        select(CoverNote).where(CoverNote.job_id == job_id).order_by(CoverNote.id.desc())  # type: ignore[arg-type]
    ).first()
    if not resume or not cover:
        resume, cover = tailor_resume_and_cover_note(session, job, use_llm=settings.is_ai_enabled())
    resume.approved = True
    cover.approved = True
    session.add(resume)
    session.add(cover)
    job.status = JobStatus.SHORTLISTED
    session.add(job)
    session.commit()

    from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]

    profile_dir = get_chrome_profile_dir()
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            channel="chrome",
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            if job.source == "linkedin_post":
                apply_via_gmail_web(pg, session, job=job, resume=resume)
            elif job.source == "linkedin":
                apply_linkedin_easy_apply(pg, session, job=job, resume=resume)
        finally:
            ctx.close()
    return RedirectResponse(url="/kanban", status_code=303)


@router.post("/jobs/auto-apply-all")
def auto_apply_all_top_jobs_action(
    session: Session = Depends(get_db_session),
) -> RedirectResponse:
    """Auto-apply to all shortlisted/top ranked LinkedIn jobs & HR email posts."""
    applied_job_ids = {
        a.job_id
        for a in session.exec(select(Application)).all()
        if a.status != ApplicationStatus.PREPARED
    }
    scores = list(
        session.exec(select(JobScore).order_by(JobScore.final_score.desc()).limit(50)).all()  # type: ignore[arg-type]
    )
    from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]

    profile_dir = get_chrome_profile_dir()
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            channel="chrome",
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            for sc in scores:
                if sc.job_id in applied_job_ids:
                    continue
                job = session.get(Job, sc.job_id)
                if not job or job.status == JobStatus.SKIPPED or job.source not in ("linkedin", "linkedin_post"):
                    continue
                resume = session.exec(
                    select(Resume).where(Resume.job_id == job.id).order_by(Resume.version.desc())  # type: ignore[arg-type]
                ).first()
                cover = session.exec(
                    select(CoverNote).where(CoverNote.job_id == job.id).order_by(CoverNote.id.desc())  # type: ignore[arg-type]
                ).first()
                if not resume or not cover:
                    resume, cover = tailor_resume_and_cover_note(session, job, use_llm=settings.is_ai_enabled())
                resume.approved = True
                cover.approved = True
                job.status = JobStatus.SHORTLISTED
                session.add(resume)
                session.add(cover)
                session.add(job)
                session.commit()
                if job.source == "linkedin_post":
                    apply_via_gmail_web(pg, session, job=job, resume=resume)
                else:
                    out = apply_linkedin_easy_apply(pg, session, job=job, resume=resume)
                    if out.get("daily_limit_reached"):
                        break
        finally:
            ctx.close()
    return RedirectResponse(url="/kanban", status_code=303)


@router.post("/jobs/{job_id}/mark-applied")
def mark_applied_action(
    job_id: int,
    method: str = Form(default="portal"),
    notes: str = Form(default=""),
    session: Session = Depends(get_db_session),
) -> RedirectResponse:
    enum_method = ApplicationMethod(method) if method in ApplicationMethod._value2member_map_ else ApplicationMethod.PORTAL
    mark_application_as_applied(session, job_id=job_id, method=enum_method, notes=notes)
    return RedirectResponse(url="/kanban", status_code=303)


@router.post("/jobs/paste-url")
def paste_job_url_action(
    url: str = Form(...),
    raw_text: str = Form(default=""),
    session: Session = Depends(get_db_session),
) -> RedirectResponse:
    html_override = f"<html><head><title>Manual Job</title></head><body>{raw_text}</body></html>" if raw_text.strip() else None
    posting = fetch_job_from_pasted_url(url, html_override=html_override)
    ingest_postings(session, [posting])
    rank_jobs_to_top_50(session, use_llm=False)
    return RedirectResponse(url="/jobs", status_code=303)


@router.get("/studio", response_class=HTMLResponse)
def studio_index_page(
    request: Request,
    session: Session = Depends(get_db_session),
) -> HTMLResponse:
    """3. Resume Studio index redirecting or listing tailored resumes."""
    latest = session.exec(select(Resume).order_by(Resume.created_at.desc())).first()  # type: ignore[arg-type]
    if latest:
        return studio_job_page(request, latest.job_id, session=session)
    first_job = session.exec(select(Job)).first()
    if first_job and first_job.id:
        return studio_job_page(request, first_job.id, session=session)
    return templates.TemplateResponse(
        request,
        "studio.html",
        {
            "page": "studio",
            "job": None,
            "profile": load_profile(),
            "resume": None,
            "cover": None,
            "versions": [],
        },
    )


@router.get("/studio/{job_id}", response_class=HTMLResponse)
def studio_job_page(
    request: Request,
    job_id: int,
    session: Session = Depends(get_db_session),
) -> HTMLResponse:
    """3. Resume Studio: side-by-side master vs tailored with diff, ATS score, missing keywords,
    regenerate with instructions, approve, download PDF/DOCX, version history.
    """
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    profile = load_profile()
    versions = list(
        session.exec(
            select(Resume).where(Resume.job_id == job_id).order_by(Resume.version.desc())  # type: ignore[arg-type]
        ).all()
    )
    resume = versions[0] if versions else None
    cover = session.exec(
        select(CoverNote).where(CoverNote.job_id == job_id).order_by(CoverNote.id.desc())  # type: ignore[arg-type]
    ).first()
    return templates.TemplateResponse(
        request,
        "studio.html",
        {
            "page": "studio",
            "job": job,
            "profile": profile,
            "resume": resume,
            "cover": cover,
            "versions": versions,
        },
    )


@router.post("/studio/resumes/{resume_id}/approve")
def approve_resume_action(
    resume_id: int,
    session: Session = Depends(get_db_session),
) -> RedirectResponse:
    res = session.get(Resume, resume_id)
    if not res:
        raise HTTPException(status_code=404, detail="Resume not found")
    res.approved = True
    session.add(res)
    cover = session.exec(select(CoverNote).where(CoverNote.job_id == res.job_id)).first()
    if cover:
        cover.approved = True
        session.add(cover)
    session.commit()
    return RedirectResponse(url=f"/studio/{res.job_id}", status_code=303)


@router.get("/studio/resumes/{resume_id}/download/{fmt}")
def download_resume_file(
    resume_id: int,
    fmt: str,
    session: Session = Depends(get_db_session),
) -> FileResponse:
    res = session.get(Resume, resume_id)
    if not res:
        raise HTTPException(status_code=404, detail="Resume not found")
    file_path = Path(res.file_path_pdf if fmt.lower() == "pdf" else res.file_path_docx)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Rendered file not found on disk")
    return FileResponse(path=str(file_path), filename=file_path.name)


@router.get("/kanban", response_class=HTMLResponse)
@router.get("/applications", response_class=HTMLResponse)
def kanban_page(
    request: Request,
    session: Session = Depends(get_db_session),
) -> HTMLResponse:
    """4. Application Tracker (Kanban): fast preloaded columns capped at 40 recent cards per column."""
    columns = [
        ApplicationStatus.PREPARED,
        ApplicationStatus.APPLIED,
        ApplicationStatus.ACKNOWLEDGED,
        ApplicationStatus.SCREENING,
        ApplicationStatus.INTERVIEW,
        ApplicationStatus.OFFER,
        ApplicationStatus.REJECTED,
    ]
    jobs_map = {j.id: j for j in session.exec(select(Job)).all() if j.id is not None}
    resumes_map = {r.id: r for r in session.exec(select(Resume)).all() if r.id is not None}
    latest_msg_by_app: Dict[int, Message] = {}
    for m in session.exec(select(Message).order_by(Message.received_at.desc())).all():  # type: ignore[arg-type]
        if m.application_id and m.application_id not in latest_msg_by_app:
            latest_msg_by_app[m.application_id] = m
    generated_files = {p.name for p in settings.generated_dir.iterdir()} if settings.generated_dir.exists() else set()

    board = {col.value: [] for col in columns}
    col_totals = {col.value: 0 for col in columns}
    col_cap = 40
    for app_rec in session.exec(select(Application).order_by(Application.applied_at.desc())).all():  # type: ignore[arg-type]
        col_key = app_rec.status.value if app_rec.status in columns else ApplicationStatus.PREPARED.value
        col_totals[col_key] += 1
        if len(board[col_key]) < col_cap:
            job = jobs_map.get(app_rec.job_id)
            resume = resumes_map.get(app_rec.resume_id) if app_rec.resume_id else None
            board[col_key].append(
                _enrich_application_item(
                    app_rec,
                    job,
                    resume,
                    session=None,
                    latest_msg_override=latest_msg_by_app.get(app_rec.id) if app_rec.id else None,
                    generated_files=generated_files,
                )
            )

    return templates.TemplateResponse(
        request,
        "kanban.html",
        {
            "page": "kanban",
            "columns": [c.value for c in columns],
            "board": board,
            "col_totals": col_totals,
            "col_cap": col_cap,
        },
    )


@router.post("/kanban/{application_id}/status")
def update_kanban_status(
    application_id: int,
    status: str = Form(...),
    session: Session = Depends(get_db_session),
) -> RedirectResponse:
    app_rec = session.get(Application, application_id)
    if not app_rec:
        raise HTTPException(status_code=404, detail="Application not found")
    app_rec.status = ApplicationStatus(status)
    session.add(app_rec)
    session.commit()
    return RedirectResponse(url="/kanban", status_code=303)


@router.get("/inbox", response_class=HTMLResponse)
def inbox_page(
    request: Request,
    filter_type: str = Query(default="all"),
    page_num: int = Query(default=1, ge=1),
    session: Session = Depends(get_db_session),
) -> HTMLResponse:
    """5. Inbox: paginated recruiter messages with classification filters."""
    messages = list(
        session.exec(select(Message).order_by(Message.received_at.desc())).all()  # type: ignore[arg-type]
    )
    apps_map = {a.id: a for a in session.exec(select(Application)).all() if a.id is not None}
    jobs_map = {j.id: j for j in session.exec(select(Job)).all() if j.id is not None}

    if filter_type != "all":
        filtered_msgs = [m for m in messages if m.classification.value == filter_type]
    else:
        filtered_msgs = messages

    per_page = 50
    total_msgs = len(filtered_msgs)
    total_pages = max(1, (total_msgs + per_page - 1) // per_page)
    page_num = min(page_num, total_pages)
    start_idx = (page_num - 1) * per_page

    items = []
    for m in filtered_msgs[start_idx : start_idx + per_page]:
        app_rec = apps_map.get(m.application_id) if m.application_id else None
        job = jobs_map.get(app_rec.job_id) if app_rec else None
        items.append({"msg": m, "app": app_rec, "job": job})

    return templates.TemplateResponse(
        request,
        "inbox.html",
        {
            "page": "inbox",
            "items": items,
            "filter_type": filter_type,
            "total_msgs": total_msgs,
            "all_msgs_count": len(messages),
            "page_num": page_num,
            "total_pages": total_pages,
        },
    )


@router.post("/inbox/sync-gmail")
def sync_gmail_replies_action(
    request: Request,
    session: Session = Depends(get_db_session),
) -> RedirectResponse:
    """Scan Gmail Web (`#inbox`) via persistent Chrome profile, classify HR replies, and update Application statuses."""
    sync_gmail_web_replies(session, headless=True)
    referer = request.headers.get("referer") or "/"
    target_url = "/inbox" if "/inbox" in referer else "/"
    return RedirectResponse(url=target_url, status_code=303)


@router.get("/inbox/followup/{application_id}", response_class=HTMLResponse)
def inbox_followup_draft(
    application_id: int,
    session: Session = Depends(get_db_session),
) -> HTMLResponse:
    draft = generate_followup_draft_for_application(session, application_id, use_llm=False)
    return HTMLResponse(
        f"<div class='p-3 mt-2 rounded bg-slate-100 dark:bg-slate-800 text-xs'>"
        f"<strong>Subject:</strong> {draft.subject}<br/><pre class='mt-1 whitespace-pre-wrap'>{draft.body}</pre></div>"
    )


@router.get("/settings", response_class=HTMLResponse)
def settings_page(
    request: Request,
) -> HTMLResponse:
    """6. Settings: sources on/off, API keys status, LLM provider order, preferences, target companies."""
    prefs = load_preferences()
    targets = load_target_companies()
    api_status = {
        "GEMINI_API_KEY": bool(settings.gemini_api_key),
        "GROQ_API_KEY": bool(settings.groq_api_key),
        "OPENROUTER_API_KEY": bool(settings.openrouter_api_key),
        "ADZUNA_APP_KEY": bool(settings.adzuna_app_key),
        "JOOBLE_API_KEY": bool(settings.jooble_api_key),
    }
    return templates.TemplateResponse(
        request,
        "settings.html",
        {
            "page": "settings",
            "providers": settings.providers,
            "api_status": api_status,
            "prefs": prefs,
            "targets": targets.companies,
            "max_daily_sends": settings.max_daily_email_sends,
        },
    )


@router.get("/analytics", response_class=HTMLResponse)
def analytics_page(
    request: Request,
    session: Session = Depends(get_db_session),
) -> HTMLResponse:
    """7. Analytics: which sources and resume variants lead to responses."""
    jobs_by_id = {j.id: j for j in session.exec(select(Job)).all()}
    source_stats: dict[str, dict[str, int]] = {}
    for j in jobs_by_id.values():
        st = source_stats.setdefault(j.source, {"jobs": 0, "applied": 0, "responses": 0})
        st["jobs"] += 1

    for a in session.exec(select(Application)).all():
        j = jobs_by_id.get(a.job_id)
        if not j:
            continue
        st = source_stats.setdefault(j.source, {"jobs": 0, "applied": 0, "responses": 0})
        if a.status != ApplicationStatus.PREPARED:
            st["applied"] += 1
        if a.status in (
            ApplicationStatus.ACKNOWLEDGED,
            ApplicationStatus.SCREENING,
            ApplicationStatus.INTERVIEW,
            ApplicationStatus.OFFER,
        ):
            st["responses"] += 1

    return templates.TemplateResponse(
        request,
        "analytics.html",
        {"page": "analytics", "source_stats": source_stats},
    )


@router.get("/export/applications.csv")
def export_applications_csv(
    session: Session = Depends(get_db_session),
) -> StreamingResponse:
    """8. Export CSV/Excel-compatible file of all applications."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["Application ID", "Company", "Title", "Location", "Source", "Method", "Status", "Applied At", "Follow Up At", "Notes"]
    )
    for a in session.exec(select(Application)).all():
        j = session.get(Job, a.job_id)
        writer.writerow(
            [
                a.id,
                j.company if j else "",
                j.title if j else "",
                j.location if j else "",
                j.source if j else "",
                a.method.value,
                a.status.value,
                a.applied_at.isoformat() if a.applied_at else "",
                a.follow_up_at.isoformat() if a.follow_up_at else "",
                a.notes,
            ]
        )
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=jobpilot_applications.csv"},
    )


@router.post("/export/backup")
def create_database_backup() -> dict[str, str]:
    """Create a timestamped backup copy of `data/jobpilot.db`."""
    settings.ensure_dirs()
    db_file = settings.data_dir / "jobpilot.db"
    backup_file = settings.data_dir / f"jobpilot_backup_{utcnow().strftime('%Y%m%d_%H%M%S')}.db"
    if db_file.exists():
        shutil.copy2(db_file, backup_file)
    else:
        backup_file.write_bytes(b"")
    return {"status": "ok", "backup_path": str(backup_file)}

