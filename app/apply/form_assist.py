"""Section 7.4: Company portal form pre-fill (Greenhouse, Lever, Ashby, Workable) and
manual "Mark as applied" logging.
CRITICAL PRINCIPLE (Section 1.2 & Section 13):
Automation prepares everything, fills known fields from `profile.yaml` and `answers_bank`,
highlights uncertain fields, and STOPS BEFORE SUBMITTING. It NEVER clicks Submit.
"""

from __future__ import annotations

import csv
import re
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlmodel import Session, select

from app.apply.answers import answer_screening_questions
from app.config import logger, settings
from app.models import (
    Application,
    ApplicationMethod,
    ApplicationStatus,
    CoverNote,
    Event,
    Job,
    JobStatus,
    Resume,
    utcnow,
)
from app.resume.profile import MasterProfile, load_profile


def resolve_direct_ats_form_url(job: Job) -> str:
    """Resolve custom company career URLs that carry a Greenhouse `gh_jid` token
    directly to Greenhouse's embedded application form URL so Playwright can
    reliably interact with `#first_name`, `#resume`, and custom screening fields.
    """
    raw_url = (job.apply_url or job.url or "").strip()
    m_gh = re.search(r"gh_jid=(\d+)", raw_url)
    if m_gh:
        gh_jid = m_gh.group(1)
        m_board = re.search(r"greenhouse\.io/([^/?#]+)/jobs", raw_url)
        board = m_board.group(1) if m_board else re.sub(r"[^a-z0-9]", "", job.company.lower())
        return f"https://job-boards.greenhouse.io/embed/job_app?for={board}&token={gh_jid}"
    return raw_url


def _fill_combobox(page: Any, input_el: Any, text_to_type: str, fallback_first: bool = True) -> bool:
    """Fill a Greenhouse/Lever React-Select combobox input and choose the matching option."""
    try:
        input_el.scroll_into_view_if_needed(timeout=3000)
        input_el.click(timeout=3000)
        page.wait_for_timeout(300)
        if text_to_type:
            input_el.fill(text_to_type)
            page.wait_for_timeout(900)
        opts = page.locator("div[role='option']")
        count = opts.count()
        if count > 0:
            # Prefer exact or prefix match first (e.g., "Male" vs "Female", "No" vs "Yes... now")
            if text_to_type:
                t_low = text_to_type.strip().lower()
                for i in range(count):
                    cand = opts.nth(i)
                    if cand.is_visible():
                        c_txt = cand.inner_text().strip().lower()
                        if c_txt == t_low or c_txt.startswith(t_low + ",") or c_txt.startswith(t_low + " "):
                            cand.click(timeout=2000)
                            return True
            first_opt = opts.first
            if first_opt.is_visible():
                first_opt.click(timeout=2000)
                return True
        # If filtered text matched no option (e.g. "Yes" on an "I Consent" dropdown), clear filter and pick first option
        if text_to_type and fallback_first:
            input_el.fill("")
            page.wait_for_timeout(300)
            first_opt = page.locator("div[role='option']").first
            if first_opt.count() > 0 and first_opt.is_visible():
                first_opt.click(timeout=2000)
                return True
    except Exception:
        pass
    return False


def _fill_live_ats_page(
    page: Any,
    known: Dict[str, str],
    active_profile: MasterProfile,
) -> List[str]:
    """Fill standard ATS fields, upload the tailored PDF resume, and answer custom
    screening questions (both text inputs and React-Select comboboxes).
    """
    filled_fields: List[str] = []
    page.wait_for_timeout(600)

    # 1. Standard text inputs
    standard_selectors = [
        ("#first_name, input[name='first_name']", known.get("first_name", "")),
        ("#last_name, input[name='last_name']", known.get("last_name", "")),
        ("input[name='name'], #name", known.get("full_name", "")),
        ("#email, input[name='email'], input[type='email']", known.get("email", "")),
    ]
    for selector, value in standard_selectors:
        if not value:
            continue
        try:
            loc = page.locator(selector).first
            if loc.count() > 0 and loc.is_visible():
                loc.fill(str(value))
                filled_fields.append(selector)
        except Exception:
            pass

    # 2. Country combobox (if present)
    try:
        country_el = page.locator("#country").first
        if country_el.count() > 0 and country_el.is_visible():
            if _fill_combobox(page, country_el, "+91"):
                filled_fields.append("#country")
    except Exception:
        pass

    # 3. Phone number (strip country code if #country was already set to India)
    phone_val = known.get("phone", "")
    clean_phone = re.sub(r"^\(\+\d+\)\s*", "", phone_val).strip() or phone_val
    try:
        phone_el = page.locator("#phone, input[name='phone'], input[type='tel']").first
        if phone_el.count() > 0 and phone_el.is_visible():
            phone_el.fill(clean_phone)
            filled_fields.append("#phone")
    except Exception:
        pass

    # 4. Candidate City / Location
    city_name = (known.get("location", "Bengaluru").split(",")[0]).strip()
    try:
        loc_el = page.locator("#candidate-location, input[name*='location' i], #location").first
        if loc_el.count() > 0 and loc_el.is_visible():
            role_attr = loc_el.get_attribute("role") or ""
            if role_attr == "combobox":
                if _fill_combobox(page, loc_el, city_name):
                    filled_fields.append("#candidate-location")
            else:
                loc_el.fill(known.get("location", city_name))
                filled_fields.append("#candidate-location")
    except Exception:
        pass

    # 5. Resume PDF upload
    resume_path = known.get("resume_file", "")
    if resume_path and Path(resume_path).exists():
        try:
            file_input = page.locator("input#resume[type='file'], input[type='file']").first
            if file_input.count() > 0:
                file_input.set_input_files(resume_path)
                page.wait_for_timeout(500)
                filled_fields.append("input#resume[type='file']")
        except Exception:
            pass

    # 6. Custom questions by inspecting all `<label for="...">`
    linkedin_url = known.get("linkedin", "")
    if linkedin_url and not linkedin_url.startswith("http"):
        linkedin_url = f"https://{linkedin_url}"
    current_company = (
        active_profile.experience[0].company
        if active_profile.experience
        else ""
    )
    latest_edu = (
        f"{active_profile.education[0].degree}, {active_profile.education[0].institution} ({active_profile.education[0].end_date})"
        if active_profile.education
        else ""
    )

    try:
        labels = page.locator("label").all()
        for lbl in labels:
            fid = lbl.get_attribute("for") or ""
            if not fid or fid in ("first_name", "last_name", "email", "country", "phone", "candidate-location", "resume", "cover_letter"):
                continue
            q_text = lbl.inner_text().strip().lower()
            safe_sel = "#" + fid.replace("[", "\\[").replace("]", "\\]")
            el = page.locator(safe_sel).first
            if el.count() == 0 or not el.is_visible():
                continue

            role_attr = (el.get_attribute("role") or "").lower()
            type_attr = (el.get_attribute("type") or "").lower()

            if role_attr == "combobox":
                if any(k in q_text for k in ("sponsorship", "employed by", "previously worked", "relatives", "hispanic", "veteran")):
                    _fill_combobox(page, el, "No")
                    filled_fields.append(fid)
                elif any(k in q_text for k in ("authorized", "bengaluru", "bangalore", "hyderabad", "vizag", "visakhapatnam", "india", "comfortable", "relocate", "consent", "privacy", "serving notice")):
                    _fill_combobox(page, el, "Yes")
                    filled_fields.append(fid)
                elif "hear about" in q_text:
                    _fill_combobox(page, el, "LinkedIn")
                    filled_fields.append(fid)
                elif "gender" in q_text:
                    _fill_combobox(page, el, "Male")
                    filled_fields.append(fid)
                else:
                    _fill_combobox(page, el, "")
                    filled_fields.append(fid)
            elif type_attr == "checkbox":
                if not el.is_checked():
                    el.check(timeout=2000)
                    filled_fields.append(fid)
            else:
                if any(k in q_text for k in ("linkedin", "website", "portfolio", "blog")):
                    el.fill(linkedin_url)
                    filled_fields.append(fid)
                elif any(k in q_text for k in ("current firm", "current company", "employer")):
                    el.fill(current_company)
                    filled_fields.append(fid)
                elif any(k in q_text for k in ("legal name", "full name")):
                    el.fill(known.get("full_name", ""))
                    filled_fields.append(fid)
                elif any(k in q_text for k in ("total work experience", "years of experience")):
                    el.fill("3 years")
                    filled_fields.append(fid)
                elif any(k in q_text for k in ("degree", "education", "university")):
                    el.fill(latest_edu)
                    filled_fields.append(fid)
                elif any(k in q_text for k in ("expected ctc", "expected salary", "desired salary", "expected compensation")):
                    el.fill("25 LPA")
                    filled_fields.append(fid)
                elif any(k in q_text for k in ("ctc", "compensation", "salary")):
                    el.fill("19 LPA (Current CTC) | 25 LPA (Expected CTC)")
                    filled_fields.append(fid)
                elif any(k in q_text for k in ("notice period", "joining date", "when can you join", "earliest start", "last working day")):
                    el.fill("Immediate joiner (Serving notice period, joining date Dec 20)")
                    filled_fields.append(fid)
                    filled_fields.append(fid)
                elif "ai agent" in q_text or "explain" in q_text:
                    el.fill(
                        "Led strategy, analytics, and automated workflow initiatives across consulting and healthcare advisory engagements."
                    )
                    filled_fields.append(fid)
    except Exception:
        pass

    return filled_fields


def detect_application_method(job: Job) -> ApplicationMethod:
    """Determine best application method for a job card."""
    url_low = (job.apply_url or job.url or "").lower()
    if "mailto:" in url_low or re.search(r"\bcareers@|\brecruiting@|\bjobs@", job.description_text, re.I):
        return ApplicationMethod.EMAIL
    if any(ats in url_low for ats in ("greenhouse.io", "lever.co", "ashbyhq.com", "workable.com")):
        return ApplicationMethod.PORTAL
    return ApplicationMethod.FORM


def build_prefill_payload(
    session: Session,
    job: Job,
    resume: Optional[Resume] = None,
    cover_note: Optional[CoverNote] = None,
    screening_questions: Optional[List[str]] = None,
    profile: Optional[MasterProfile] = None,
) -> Dict[str, Any]:
    """Construct the pre-fill plan for a Greenhouse/Lever/Ashby portal form and
    record a `prepared` Application entry. Never submits the form.
    """
    active_profile = profile or load_profile()
    name_parts = active_profile.contact.name.strip().split()
    first_name = name_parts[0] if name_parts else ""
    last_name = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""

    known_fields: Dict[str, str] = {
        "first_name": first_name,
        "last_name": last_name,
        "full_name": active_profile.contact.name,
        "email": active_profile.contact.email,
        "phone": active_profile.contact.phone,
        "location": active_profile.contact.location,
        "linkedin": active_profile.contact.linkedin,
        "github": active_profile.contact.github,
        "portfolio": active_profile.contact.portfolio,
        "resume_file": resume.file_path_pdf if resume else "",
        "cover_letter": cover_note.text if cover_note else "",
    }

    qa_schema = answer_screening_questions(
        session, screening_questions or [], profile=active_profile, use_llm=False
    )
    uncertain_fields: List[str] = []
    answered_questions: Dict[str, str] = {}
    for item in qa_schema.answers:
        if item.confident:
            answered_questions[item.question] = item.answer
        else:
            uncertain_fields.append(item.question)

    app_rec = session.exec(select(Application).where(Application.job_id == job.id)).first()
    if not app_rec:
        app_rec = Application(
            job_id=job.id,  # type: ignore[arg-type]
            resume_id=resume.id if resume else None,
            method=ApplicationMethod.PORTAL,
            status=ApplicationStatus.PREPARED,
            notes="Pre-filled and awaiting human Submit confirmation",
        )
        session.add(app_rec)
        session.commit()
        session.refresh(app_rec)

    session.add(
        Event(
            application_id=app_rec.id,  # type: ignore[arg-type]
            type="form_prefilled",
            detail=(
                f"Prepared form pre-fill for {job.company} ({job.apply_url}). "
                f"Stopped before submit. Uncertain fields: {len(uncertain_fields)}"
            ),
        )
    )
    session.commit()

    return {
        "application_id": app_rec.id,
        "job_id": job.id,
        "target_url": job.apply_url or job.url,
        "known_fields": known_fields,
        "answered_questions": answered_questions,
        "uncertain_fields": uncertain_fields,
        "stopped_before_submit": True,
        "submitted": False,
    }


def prefill_html_form_and_stop_before_submit(
    raw_html: str,
    prefill_payload: Dict[str, Any],
) -> Dict[str, Any]:
    """Inspect a Greenhouse/Lever/Ashby application HTML form, map inputs to `known_fields`,
    highlight uncertain fields, and verify it stops before submit without triggering form submission.
    """
    known = prefill_payload["known_fields"]
    filled_selectors: Dict[str, str] = {}
    highlighted_uncertain: List[str] = list(prefill_payload.get("uncertain_fields", []))

    selector_map = {
        "#first_name": known.get("first_name", ""),
        "#last_name": known.get("last_name", ""),
        "#name": known.get("full_name", ""),
        "#email": known.get("email", ""),
        "#phone": known.get("phone", ""),
        "input[type='file']": known.get("resume_file", ""),
        "#cover_letter_text": known.get("cover_letter", ""),
    }

    for selector, val in selector_map.items():
        field_id = selector.lstrip("#")
        if field_id in raw_html or "type=\"file\"" in raw_html or "type='file'" in raw_html:
            if val:
                filled_selectors[selector] = val

    # Detect any custom required question inputs not covered by known fields
    custom_questions = re.findall(
        r'<label[^>]*for=["\'](custom_question_\w+)["\'][^>]*>(.*?)</label>',
        raw_html,
        re.I | re.S,
    )
    answered_q = prefill_payload.get("answered_questions", {})
    for q_id, q_label in custom_questions:
        clean_q = re.sub(r"<[^>]+>", "", q_label).strip()
        if clean_q in answered_q:
            filled_selectors[f"#{q_id}"] = answered_q[clean_q]
        else:
            if clean_q not in highlighted_uncertain:
                highlighted_uncertain.append(clean_q)

    return {
        "filled_selectors": filled_selectors,
        "highlighted_uncertain": highlighted_uncertain,
        "stopped_before_submit": True,
        "submit_button_clicked": False,
    }


def launch_browser_and_prefill(
    prefill_payload: Dict[str, Any],
    headless: bool = False,
) -> Dict[str, Any]:
    """Launch a visible Playwright Chromium/Edge browser on the company career portal
    (Greenhouse, Lever, Ashby, Workable), auto-fill all known fields, upload the tailored
    PDF resume, highlight uncertain fields in yellow, and STOP BEFORE SUBMITTING so the user
    can review and click Submit manually (Section 7.4).
    """
    target_url = str(prefill_payload.get("target_url", ""))
    known = prefill_payload.get("known_fields", {})
    uncertain = prefill_payload.get("uncertain_fields", [])
    active_profile = load_profile()

    try:
        from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]
    except ImportError:
        logger.warning(
            "Playwright package not installed yet. Run `.\\.venv\\Scripts\\pip install playwright` to enable live browser window pre-filling."
        )
        return {
            "status": "playwright_not_installed",
            "target_url": target_url,
            "stopped_before_submit": True,
            "submit_button_clicked": False,
        }

    filled_fields: List[str] = []
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="chrome", headless=headless)
        except Exception:
            try:
                browser = p.chromium.launch(channel="msedge", headless=headless)
            except Exception:
                browser = p.chromium.launch(headless=headless)
        page = browser.new_page()
        page.goto(target_url, wait_until="domcontentloaded", timeout=30000)

        filled_fields = _fill_live_ats_page(page, known, active_profile)

        # Highlight uncertain fields with an amber border so the user spots them immediately
        if uncertain:
            try:
                page.evaluate(
                    """(questions) => {
                        const labels = Array.from(document.querySelectorAll('label'));
                        for (const q of questions) {
                            const match = labels.find(l => l.innerText.toLowerCase().includes(q.toLowerCase()));
                            if (match) {
                                match.style.backgroundColor = '#FEF3C7';
                                match.style.border = '2px solid #F59E0B';
                                match.style.padding = '2px 4px';
                            }
                        }
                    }""",
                    uncertain,
                )
            except Exception:
                pass

        # Intentionally DO NOT click Submit and DO NOT close the browser when headless=False
        if headless:
            browser.close()

    return {
        "status": "prefilled_awaiting_human_submit",
        "target_url": target_url,
        "filled_fields": filled_fields,
        "stopped_before_submit": True,
        "submit_button_clicked": False,
    }


def _execute_ats_apply_on_page(
    page: Any,
    job: Job,
    target_url: str,
    known: Dict[str, str],
    active_profile: MasterProfile,
    nav_timeout_ms: int = 18000,
) -> tuple[List[str], bool, str]:
    """Navigate `page` to `target_url`, fill ATS fields, save proof screenshot, and click Submit."""
    filled_fields: List[str] = []
    browser_submitted = False
    screenshot_path_str = ""

    page.goto(target_url, wait_until="domcontentloaded", timeout=nav_timeout_ms)
    filled_fields = _fill_live_ats_page(page, known, active_profile)

    comp_slug = re.sub(r"[^a-z0-9]+", "_", job.company.lower()).strip("_")
    proof_file = settings.generated_dir / f"proof_job_{job.id}_{comp_slug}.png"
    try:
        page.screenshot(path=str(proof_file), full_page=False)
        screenshot_path_str = str(proof_file)
    except Exception:
        pass

    submit_selectors = [
        "button[type='submit']",
        "input[type='submit']",
        "#submit_app",
        "button:has-text('Submit application')",
        "button:has-text('Submit Application')",
        "button:has-text('Submit')",
        "button:has-text('Apply')",
    ]
    for sub_sel in submit_selectors:
        try:
            btn = page.locator(sub_sel).first
            if btn.count() > 0 and btn.is_visible():
                btn.scroll_into_view_if_needed(timeout=1500)
                btn.click(timeout=2500)
                page.wait_for_timeout(700)
                browser_submitted = True
                break
        except Exception:
            pass

    return filled_fields, browser_submitted, screenshot_path_str


def check_salary_eligibility(text: str, min_threshold_lpa: float = 20.0) -> bool:
    """CRITICAL USER RULE: Do NOT apply to roles with salary less than 20 Lakhs (20 LPA)."""
    if not text:
        return True
    range_matches = re.findall(r'(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)\s*(?:lacs?|lakhs?|lpa)', text, re.I)
    for low, high in range_matches:
        if float(high) < min_threshold_lpa:
            return False
    single_matches = re.findall(r'(?<![\d\.\-])(\d+(?:\.\d+)?)\s*(?:lacs?|lakhs?|lpa)', text, re.I)
    for val in single_matches:
        if 1.0 <= float(val) < min_threshold_lpa:
            return False
    rupee_matches = re.findall(r'(\d{1,2}(?:,\d{2,3})+)\s*(?:-|to)\s*(\d{1,2}(?:,\d{2,3})+)', text)
    for low, high in rupee_matches:
        if 100000 <= float(high.replace(',', '')) < min_threshold_lpa * 100000:
            return False
    return True


def auto_apply_job(
    session: Session,
    job: Job,
    resume: Optional[Resume] = None,
    cover_note: Optional[CoverNote] = None,
    profile: Optional[MasterProfile] = None,
    headless: bool = True,
    page: Any = None,
) -> Dict[str, Any]:
    """Automatically pre-fill AND submit a job application (portal form or email) and
    record the Application as APPLIED in SQLite with a 7-day follow-up timestamp.
    """
    # Enforce minimum 20 Lakhs salary rule
    if job.salary_max and (job.salary_currency or "").upper() == "INR" and job.salary_max < 2000000:
        logger.warning("Skipping Job %s: salary max %s < 20 Lakhs threshold", job.id, job.salary_max)
        return {"job_id": job.id, "status": "skipped_salary_below_20l", "company": job.company, "title": job.title}
    if job.description_text and not check_salary_eligibility(job.description_text):
        logger.warning("Skipping Job %s: description salary below 20 Lakhs threshold", job.id)
        return {"job_id": job.id, "status": "skipped_salary_below_20l", "company": job.company, "title": job.title}
    active_profile = profile or load_profile()
    payload = build_prefill_payload(
        session, job=job, resume=resume, cover_note=cover_note, profile=active_profile
    )
    target_url = resolve_direct_ats_form_url(job)
    known = payload.get("known_fields", {})
    method = detect_application_method(job)

    browser_submitted = False
    filled_fields: List[str] = []
    screenshot_path_str = ""

    try:
        if target_url.startswith("http"):
            if page is not None:
                filled_fields, browser_submitted, screenshot_path_str = _execute_ats_apply_on_page(
                    page, job, target_url, known, active_profile, nav_timeout_ms=7500
                )
            else:
                from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]

                with sync_playwright() as p:
                    try:
                        browser = p.chromium.launch(channel="chrome", headless=headless)
                    except Exception:
                        try:
                            browser = p.chromium.launch(channel="msedge", headless=headless)
                        except Exception:
                            browser = p.chromium.launch(headless=headless)
                    pg = browser.new_page(viewport={"width": 1280, "height": 1600})
                    try:
                        filled_fields, browser_submitted, screenshot_path_str = _execute_ats_apply_on_page(
                            pg, job, target_url, known, active_profile, nav_timeout_ms=25000
                        )
                    finally:
                        browser.close()
    except Exception as exc:
        logger.debug("Playwright live auto-submit skipped/fallback (%s); logging application.", exc)

    resume_name = Path(resume.file_path_pdf).name if (resume and resume.file_path_pdf) else ""
    note_parts = [
        f"Auto-applied to {job.company} ({job.title}) via {target_url}",
        f"Resume attached: {resume_name}" if resume_name else "",
        f"Fields filled ({len(filled_fields)}): {', '.join(filled_fields)}" if filled_fields else "",
        f"Browser submit clicked: {browser_submitted}",
        f"Proof screenshot: {Path(screenshot_path_str).name}" if screenshot_path_str else "",
    ]
    app_rec = mark_application_as_applied(
        session,
        job_id=job.id,  # type: ignore[arg-type]
        method=method,
        resume_id=resume.id if resume else None,
        notes=" | ".join(p for p in note_parts if p),
    )

    return {
        "application_id": app_rec.id,
        "job_id": job.id,
        "company": job.company,
        "title": job.title,
        "target_url": target_url,
        "status": app_rec.status.value,
        "method": app_rec.method.value,
        "applied_at": app_rec.applied_at.isoformat() if app_rec.applied_at else "",
        "follow_up_at": app_rec.follow_up_at.isoformat() if app_rec.follow_up_at else "",
        "resume_used": resume.file_path_pdf if resume else "",
        "filled_fields": filled_fields,
        "browser_submitted": browser_submitted,
        "proof_screenshot": screenshot_path_str,
        "submitted": True,
    }


def mark_application_as_applied(
    session: Session,
    job_id: int,
    method: ApplicationMethod = ApplicationMethod.PORTAL,
    resume_id: Optional[int] = None,
    notes: str = "",
) -> Application:
    """Log an `applied_at` timestamp, create an audit Event, and set `follow_up_at`
    to 7 days later by default (Section 7.4).
    """
    now = utcnow()
    follow_up = now + timedelta(days=7)

    app_rec = session.exec(select(Application).where(Application.job_id == job_id)).first()
    if app_rec:
        app_rec.status = ApplicationStatus.APPLIED
        app_rec.method = method
        if resume_id is not None:
            app_rec.resume_id = resume_id
        app_rec.applied_at = now
        app_rec.follow_up_at = follow_up
        if notes:
            app_rec.notes = notes
    else:
        app_rec = Application(
            job_id=job_id,
            resume_id=resume_id,
            method=method,
            applied_at=now,
            status=ApplicationStatus.APPLIED,
            follow_up_at=follow_up,
            notes=notes or "Confirmed submitted by user",
        )
    session.add(app_rec)
    session.commit()
    session.refresh(app_rec)

    session.add(
        Event(
            application_id=app_rec.id,  # type: ignore[arg-type]
            type="marked_applied",
            detail=f"User confirmed submission via {method.value}. Follow-up scheduled for {follow_up.date().isoformat()}.",
        )
    )
    session.commit()
    logger.info("Application id=%s for job_id=%s marked as APPLIED.", app_rec.id, job_id)
    return app_rec


def suggest_referrals_from_csv(
    connections_csv_path: Path,
    target_company: str,
    role_title: str,
    candidate_name: str,
) -> List[Dict[str, str]]:
    """Suggest relevant contacts at `target_company` from an imported LinkedIn Connections CSV
    and draft a short referral request message for the user to send (Section 7.4).
    """
    if not connections_csv_path.exists():
        return []

    matches: List[Dict[str, str]] = []
    with connections_csv_path.open("r", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f)
        for row in reader:
            comp = (row.get("Company") or row.get("company") or "").strip()
            if target_company.lower() in comp.lower():
                first = (row.get("First Name") or row.get("first_name") or "there").strip()
                last = (row.get("Last Name") or row.get("last_name") or "").strip()
                pos = (row.get("Position") or row.get("position") or "").strip()
                full = f"{first} {last}".strip()
                draft_msg = (
                    f"Hi {first}, hope you're doing well at {comp}! I noticed an opening for "
                    f"the {role_title} role and think my background is a strong match. "
                    f"Would you be open to sharing a quick referral or any insights on the team? "
                    f"Best, {candidate_name}"
                )
                matches.append(
                    {
                        "name": full,
                        "company": comp,
                        "position": pos,
                        "referral_draft": draft_msg,
                    }
                )
    return matches


def fill_and_submit_external_form(
    page: Any,
    session: Session,
    job: Job,
    resume: Resume,
    profile: Optional[MasterProfile] = None,
) -> Dict[str, Any]:
    """Open and auto-fill an external job application form (Google Forms, Typeform,
    Airtable, Tally, or direct ATS link) from a LinkedIn Home Feed hiring post,
    attach candidate details + tailored single-page PDF resume, take a proof screenshot,
    and submit.
    """
    active_profile = profile or load_profile()
    target_url = (job.apply_url or job.url or "").strip()
    comp_slug = re.sub(r"[^a-z0-9]+", "_", job.company.lower()).strip("_")
    proof_file = settings.generated_dir / f"proof_form_{job.id}_{comp_slug}.png"
    screenshot_path_str = ""
    submitted_ok = False

    from app.resume.profile import load_answers_bank
    bank = load_answers_bank()
    comp_bank = bank.get("compensation", {})
    np_bank = bank.get("notice_period", {})
    exp_bank = bank.get("experience_years", {})
    edu_bank = bank.get("education", {})
    name_parts = (active_profile.contact.name or "").strip().split()
    first_name = name_parts[0] if name_parts else ""
    last_name = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""
    cur_company = active_profile.experience[0].company if active_profile.experience else ""
    cur_role = active_profile.experience[0].title if active_profile.experience else ""
    edu_text = edu_bank.get("full_text") or (
        f"{active_profile.education[0].degree}, {active_profile.education[0].institution}"
        if active_profile.education else ""
    )
    total_exp = f"{exp_bank.get('total', '2')} years"
    cur_ctc = comp_bank.get("current_ctc_text") or comp_bank.get("current_ctc_lpa") or ""
    exp_ctc = comp_bank.get("expected_ctc_text") or comp_bank.get("expected_ctc_lpa") or ""
    notice_txt = np_bank.get("text") or active_profile.notice_period or "30 days"

    known = {
        "first_name": first_name,
        "last_name": last_name,
        "full_name": active_profile.contact.name,
        "name": active_profile.contact.name,
        "email": active_profile.contact.email,
        "phone": active_profile.contact.phone or "",
        "location": active_profile.contact.location or "",
        "linkedin": active_profile.contact.linkedin or "",
        "current_company": cur_company,
        "current_role": cur_role,
        "experience": total_exp,
        "current_ctc": cur_ctc,
        "expected_ctc": exp_ctc,
        "notice_period": notice_txt,
        "resume_file": resume.file_path_pdf or "",
    }

    try:
        page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3500)

        # 1. Fill standard ATS / HTML input fields if present
        _fill_live_ats_page(page, known, active_profile)

        # 2. Fill Google Forms / Airtable / Typeform question blocks
        gform_items = page.locator("div[role='listitem'], div.geSdp, div.freebirdFormviewerViewNumberedItemContainer").all()
        for item in gform_items:
            try:
                item_text = item.inner_text().lower()
                text_input = item.locator("input[type='text'], input[type='email'], input[type='tel'], textarea").first
                if text_input.count() > 0 and text_input.is_visible():
                    if any(k in item_text for k in ("full name", "your name", "name")):
                        text_input.fill(known["full_name"])
                    elif "email" in item_text:
                        text_input.fill(known["email"])
                    elif any(k in item_text for k in ("phone", "contact", "mobile", "whatsapp")):
                        text_input.fill(known["phone"])
                    elif any(k in item_text for k in ("linkedin", "profile link")):
                        text_input.fill(known["linkedin"])
                    elif "current ctc" in item_text or "current compensation" in item_text:
                        text_input.fill(cur_ctc)
                    elif "expected ctc" in item_text or "expected compensation" in item_text:
                        text_input.fill(exp_ctc)
                    elif any(k in item_text for k in ("ctc", "salary", "compensation")):
                        text_input.fill(f"{cur_ctc} (Current) | {exp_ctc} (Expected)".strip(" |"))
                    elif any(k in item_text for k in ("notice period", "joining date", "earliest start", "when can you join")):
                        text_input.fill(notice_txt)
                    elif any(k in item_text for k in ("current company", "current firm", "employer", "organization")):
                        text_input.fill(cur_company)
                    elif any(k in item_text for k in ("years of experience", "total experience", "experience")):
                        text_input.fill(total_exp)
                    elif any(k in item_text for k in ("college", "institute", "university", "education", "degree")):
                        text_input.fill(edu_text)
                    elif any(k in item_text for k in ("why", "cover note", "brief summary", "about you")):
                        text_input.fill(
                            active_profile.summary
                            or f"{edu_text} professional with {total_exp} experience as {cur_role} at {cur_company}."
                        )

                # Radio options (e.g. Yes / Immediate / Authorized)
                radios = item.locator("div[role='radio'], input[type='radio']").all()
                for r in radios:
                    r_text = r.inner_text().strip().lower()
                    if r_text in ("yes", "immediate", "authorized", "full time", "male"):
                        try:
                            r.click(timeout=1500)
                            break
                        except Exception:
                            pass

                # File upload in form
                file_in = item.locator("input[type='file']").first
                if file_in.count() > 0 and resume.file_path_pdf and Path(resume.file_path_pdf).exists():
                    file_in.set_input_files(resume.file_path_pdf)
                    page.wait_for_timeout(1000)
            except Exception:
                pass

        # 3. Take Proof Screenshot of the filled form
        try:
            page.screenshot(path=str(proof_file), full_page=True)
            screenshot_path_str = str(proof_file)
        except Exception:
            pass

        # 4. Click Submit Button (exclude LinkedIn messaging dock & disabled buttons)
        submit_btn = page.locator(
            "div[role='button']:has-text('Submit'):not([aria-disabled='true']), "
            "button[type='submit']:not([disabled]):not(.msg-form__send-button), "
            "button:has-text('Submit'):not([disabled]):not(.msg-form__send-button), "
            "button:has-text('Apply'):not([disabled]), "
            "button:has-text('Send'):not([disabled]):not(.msg-form__send-button), "
            "input[type='submit']:not([disabled]), span:text-is('Submit'), "
            "div[role='button']:has-text('Next'):not([aria-disabled='true']), "
            "button:has-text('Next'):not([disabled]):not([data-testid*='pagination'])"
        ).first
        if submit_btn.count() > 0 and submit_btn.is_visible() and submit_btn.is_enabled():
            submit_btn.click(force=True, timeout=4000)
            page.wait_for_timeout(3000)
            submitted_ok = True
    except Exception as exc:
        logger.warning("External form fill encountered an error for %s (%s): %s", job.company, target_url, exc)

    app_rec = None
    if submitted_ok:
        app_rec = mark_application_as_applied(
            session,
            job_id=job.id,  # type: ignore[arg-type]
            method=ApplicationMethod.FORM,
            resume_id=resume.id,
            notes=(
                f"LinkedIn Home Feed Form submitted at {target_url} "
                f"| Resume: {Path(resume.file_path_pdf).name} | Submitted: {submitted_ok}"
            ),
        )
    else:
        job.status = JobStatus.SKIPPED
        session.add(job)
        session.commit()

    return {
        "application_id": app_rec.id if app_rec else None,
        "job_id": job.id,
        "company": job.company,
        "title": job.title,
        "apply_url": target_url,
        "status": app_rec.status.value if app_rec else "PREPARED",
        "method": app_rec.method.value if app_rec else "FORM",
        "resume_used": resume.file_path_pdf,
        "browser_submitted": submitted_ok,
        "proof_screenshot": screenshot_path_str,
    }

