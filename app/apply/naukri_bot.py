"""Naukri.com Direct Auto-Applier & Chatbot Q&A Solver (Zero-AI / Non-AI Supervised Mode):
1. Uploads tailored exact-format PDF resume to Naukri profile (`#attachCV`).
2. Opens each Naukri job listing, clicks `#apply-button`, answers all Naukri Recruiter Chatbot
   questions dynamically using `data/master/answers_bank.yaml` and `data/master/profile.yaml`.
3. Verifies submission on `/myapply/saveApply` ("Applied to ..."), captures a proof screenshot,
   and extracts the "Roles you might be interested in" (Similar Jobs) from the confirmation screen
   and from Naukri confirmation emails in Gmail.
4. If a Naukri job description contains a direct recruiter/HR email address and requires external apply,
   sends the tailored PDF resume via Gmail Web (`Dear Hiring Team,`, no location mentioned).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

from sqlmodel import Session

from app.apply.form_assist import mark_application_as_applied
from app.apply.linkedin_bot import apply_via_gmail_web
from app.config import logger, settings
from app.models import ApplicationMethod, Job, JobPosting, JobStatus, Resume
from app.pipeline.supervisor import is_excluded_company, supervise_and_self_train_linkedin_job


def upload_resume_to_naukri_profile(page: Any, pdf_path: str) -> bool:
    """Upload the latest tailored single-page PDF resume to `https://www.naukri.com/mnjuser/profile`."""
    p = Path(pdf_path)
    if not p.exists():
        return False
    try:
        page.goto("https://www.naukri.com/mnjuser/profile", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3200)
        file_inp = page.locator("input#attachCV, input[type='file']").first
        if file_inp.count() > 0:
            file_inp.set_input_files(str(p.resolve()))
            page.wait_for_timeout(3500)
            return True
    except Exception as exc:
        logger.warning("Failed uploading resume to Naukri profile: %s", exc)
    return False


def _answer_naukri_chatbot_drawer(page: Any, pdf_path: str) -> List[str]:
    """Step through Naukri's right-side Recruiter Chatbot drawer (`div.chatbot_DrawerContentWrapper`)
    and answer every question until the drawer closes or redirects to `/myapply/saveApply`.
    """
    answered: List[str] = []
    pdf_file = Path(pdf_path)

    for _step in range(10):
        drawer = page.locator("div.chatbot_DrawerContentWrapper:visible").first
        if drawer.count() == 0:
            break

        bot_msgs = drawer.locator("li.botItem div.botMsg").all()
        last_q = bot_msgs[-1].inner_text().strip() if bot_msgs else ""
        ql = last_q.lower()

        if ("upload" in ql or "resume" in ql or "cv" in ql) and pdf_file.exists():
            up = drawer.locator("input.chatbot_Uploader, input[type='file']").first
            if up.count() > 0:
                try:
                    up.set_input_files(str(pdf_file.resolve()))
                    answered.append("chatbot:resume_upload")
                    page.wait_for_timeout(2500)
                except Exception:
                    pass

        from app.resume.profile import load_answers_bank
        bank = load_answers_bank()
        comp_bank = bank.get("compensation", {})
        np_bank = bank.get("notice_period", {})
        loc_bank = bank.get("locations", {})
        exp_bank = bank.get("experience_years", {})
        edu_bank = bank.get("education", {})
        pref_cities = [c.lower() for c in loc_bank.get("preferred_cities", [])]
        highest_deg = (edu_bank.get("highest_degree") or "").lower()

        radios = drawer.locator(
            "div.ssrc__radio-btn-container label:visible, "
            "div.multicheckboxes-container label:visible, "
            "ul.chips-list li:visible"
        ).all()
        if radios:
            chosen = radios[0]
            preferred_tokens = ["yes", "immediate", "15 days", "serving notice"] + pref_cities
            if highest_deg:
                preferred_tokens.append(highest_deg)
            for r in radios:
                try:
                    rt = r.inner_text().strip().lower()
                except Exception:
                    continue
                if any(w and w in rt for w in preferred_tokens):
                    chosen = r
                    break
            try:
                chosen.click(force=True, timeout=2000)
                answered.append(f"radio:{last_q[:35]}")
                page.wait_for_timeout(500)
            except Exception:
                pass
        else:
            ta = drawer.locator(
                "div.textArea[contenteditable='true']:visible, input[type='text']:visible, input[type='number']:visible"
            ).first
            if ta.count() > 0:
                cur_lpa = str(comp_bank.get("current_ctc_lpa") or "10")
                cur_inr = str(comp_bank.get("current_ctc_inr") or "1000000")
                exp_lpa = str(comp_bank.get("expected_ctc_lpa") or "15")
                exp_inr = str(comp_bank.get("expected_ctc_inr") or "1500000")
                np_days = str(np_bank.get("days_numeric") or "30")
                np_status = str(np_bank.get("status") or "30 days")
                cur_city = str(loc_bank.get("current_city") or "Bengaluru")
                total_exp = str(exp_bank.get("total") or "2")

                ans = total_exp
                if "current" in ql and any(w in ql for w in ("ctc", "salary", "compensation", "package")):
                    ans = cur_lpa if any(w in ql for w in ("lakh", "lacs", "lpa")) else cur_inr
                elif "expected" in ql and any(w in ql for w in ("ctc", "salary", "compensation", "package")):
                    ans = exp_lpa if any(w in ql for w in ("lakh", "lacs", "lpa")) else exp_inr
                elif any(w in ql for w in ("ctc", "salary", "compensation")):
                    ans = cur_lpa if any(w in ql for w in ("lakh", "lacs", "lpa")) else cur_inr
                elif "notice" in ql or "join" in ql or "last working" in ql:
                    ans = np_days if "days" in ql else np_status
                elif "location" in ql or "city" in ql or "residing" in ql:
                    ans = cur_city
                elif "percentage" in ql or "cgpa" in ql or "marks" in ql:
                    ans = "80"
                elif "experience" in ql or "years" in ql or "how many" in ql:
                    ans = total_exp
                try:
                    ta.click(force=True, timeout=2000)
                    page.keyboard.press("Control+A")
                    page.keyboard.press("Backspace")
                    page.keyboard.type(ans)
                    answered.append(f"text:{last_q[:30]}={ans}")
                    page.wait_for_timeout(400)
                except Exception:
                    pass

        save_btn = drawer.locator(
            "div.send:not(.disabled) div.sendMsg:visible, button:has-text('Save'):visible, button:has-text('Submit'):visible"
        ).first
        if save_btn.count() > 0:
            try:
                save_btn.click(force=True, timeout=3000)
                page.wait_for_timeout(2000)
            except Exception:
                break
        else:
            # If a Skip button is present when Save is disabled, click Skip
            skip_btn = drawer.locator("text=/Skip this question/i").first
            if skip_btn.count() > 0:
                try:
                    skip_btn.click(force=True, timeout=2000)
                    page.wait_for_timeout(1500)
                    continue
                except Exception:
                    pass
            break

    return answered


def _extract_similar_jobs_from_naukri_page(page: Any) -> List[JobPosting]:
    """Extract 'Roles you might be interested in' / 'Similar Jobs' from Naukri's `/myapply/saveApply`
    confirmation page or job detail page, supervised in Non-AI mode.
    """
    similar: List[JobPosting] = []
    seen_ids: set[str] = set()
    try:
        cards = page.evaluate(
            """() => {
                const out = [];
                document.querySelectorAll('a[href*="job-listings-"]').forEach(a => {
                    const href = a.getAttribute('href') || '';
                    const title = (a.innerText || '').trim();
                    const container = a.closest('div, article, li');
                    const fullText = container ? (container.innerText || '').trim() : title;
                    if (href && title && title.length >= 4) {
                        out.push({href, title, fullText});
                    }
                });
                return out;
            }"""
        )
        for c in cards[:15]:
            href = c.get("href") or ""
            if href.startswith("/"):
                href = f"https://www.naukri.com{href}"
            clean_url = href.split("?")[0]
            m = re.search(r"-(\d{10,14})$", clean_url)
            jid = m.group(1) if m else ""
            if not jid or jid in seen_ids:
                continue

            lines = [ln.strip() for ln in (c.get("fullText") or "").splitlines() if ln.strip()]
            title = (c.get("title") or lines[0] if lines else "Program Manager").splitlines()[0].strip()
            company = "Naukri Hiring Partner"
            loc = "Bengaluru / Hyderabad, India"
            if len(lines) >= 2:
                comp_raw = re.sub(r"\d\.\d.*$", "", lines[1]).strip()
                if comp_raw and len(comp_raw) >= 2:
                    company = comp_raw[:100]
            for ln in lines[2:6]:
                if any(city in ln.lower() for city in ("bengaluru", "bangalore", "hyderabad", "mumbai", "gurugram", "pune", "india", "remote", "visakhapatnam", "vizag")):
                    loc = ln[:100]
                    break

            if is_excluded_company(company=company, url=clean_url, title=title):
                continue

            keep_ok, _lessons = supervise_and_self_train_linkedin_job(
                title=title,
                company=company,
                desc_text=f"{loc}\n{c.get('fullText') or ''}",
            )
            if not keep_ok:
                continue

            seen_ids.add(jid)
            similar.append(
                JobPosting(
                    source="naukri",
                    source_id=f"naukri-{jid}",
                    url=clean_url,
                    apply_url=clean_url,
                    title=title[:140],
                    company=company[:120],
                    location=loc[:120],
                    remote_type="remote" if "remote" in loc.lower() else "onsite",
                    description_text=(
                        f"Naukri Similar Job (from 'Roles you might be interested in')\n"
                        f"Role: {title} at {company} ({loc})\n\n{c.get('fullText') or ''}"
                    ),
                )
            )
    except Exception as exc:
        logger.debug("Could not extract Naukri similar jobs: %s", exc)
    return similar


def apply_naukri_job(
    page: Any,
    session: Session,
    job: Job,
    resume: Resume,
) -> Dict[str, Any]:
    """Open a Naukri job listing, click Apply, answer any Recruiter Chatbot questions,
    verify submission, capture proof screenshot, and extract Similar Jobs from the confirmation screen.
    """
    target_url = job.apply_url or job.url
    if is_excluded_company(company=job.company, url=target_url, title=job.title):
        logger.info("Skipping excluded company on Naukri: %s (%s)", job.company, job.title)
        job.status = JobStatus.SKIPPED
        session.add(job)
        session.commit()
        return {
            "application_id": None,
            "job_id": job.id,
            "company": job.company,
            "title": job.title,
            "status": "SKIPPED",
            "method": "PORTAL",
            "resume_used": resume.file_path_pdf,
            "filled_fields": [],
            "browser_submitted": False,
            "proof_screenshot": "",
            "similar_jobs_discovered": [],
        }
    comp_slug = re.sub(r"[^a-z0-9]+", "_", job.company.lower()).strip("_")
    proof_file = settings.generated_dir / f"proof_job_{job.id}_{comp_slug}.png"
    screenshot_path_str = ""
    filled_fields: List[str] = []
    submitted_ok = False
    similar_postings: List[JobPosting] = []

    try:
        page.goto(target_url, wait_until="domcontentloaded", timeout=28000)
        page.wait_for_timeout(2800)

        # Update job description from full Naukri page if available
        try:
            desc_el = page.locator("section.styles_job-desc-container__txpYf, div.styles_JDC__dang-inner-html__h0K4t").first
            if desc_el.count() > 0:
                full_desc = desc_el.inner_text().strip()
                if len(full_desc) > len(job.description_text or ""):
                    job.description_text = full_desc[:5000]
                    session.add(job)
                    session.commit()
        except Exception:
            pass

        already_el = page.locator("span#already-applied:visible, button:has-text('Already Applied'):visible").first
        if already_el.count() > 0:
            submitted_ok = True
            filled_fields.append("already_applied_on_naukri")
        else:
            apply_btn = page.locator(
                "button#apply-button:visible, button.apply-button:visible, button:has-text('Apply'):visible"
            ).first
            if apply_btn.count() > 0:
                btn_txt = (apply_btn.inner_text() or "").strip().lower()
                if "company site" not in btn_txt:
                    apply_btn.click(force=True, timeout=4000)
                    page.wait_for_timeout(2800)

                    if page.locator("div.chatbot_DrawerContentWrapper:visible").count() > 0:
                        chat_answers = _answer_naukri_chatbot_drawer(page, resume.file_path_pdf)
                        filled_fields.extend(chat_answers)
                        page.wait_for_timeout(2200)

                    cur_url = page.url.lower()
                    body_low = ""
                    try:
                        body_low = page.locator("body").inner_text().lower()
                    except Exception:
                        pass

                    if (
                        "saveapply" in cur_url
                        or "myapply" in cur_url
                        or "applied to" in body_low
                        or "successfully applied" in body_low
                        or page.locator("span#already-applied:visible").count() > 0
                    ):
                        submitted_ok = True
                        filled_fields.append("naukri_apply_confirmed")
                        similar_postings = _extract_similar_jobs_from_naukri_page(page)

        if not submitted_ok:
            # Check if the Naukri job description contains a direct HR/recruiter email address
            emails = re.findall(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", job.description_text or "")
            from app.resume.profile import load_profile
            own_email_low = (load_profile().contact.email or "").lower()
            valid_emails = [
                em.lower()
                for em in emails
                if not any(b in em.lower() for b in ("naukri.com", "example.com", "sentry.io"))
                and (not own_email_low or own_email_low not in em.lower())
            ]
            if valid_emails:
                job.apply_url = f"mailto:{valid_emails[0]}"
                session.add(job)
                session.commit()
                gmail_out = apply_via_gmail_web(page, session, job=job, resume=resume)
                gmail_out["similar_postings"] = []
                return gmail_out

        if submitted_ok:
            try:
                page.screenshot(path=str(proof_file), full_page=False)
                screenshot_path_str = str(proof_file)
            except Exception:
                pass
    except Exception as exc:
        logger.warning("Naukri apply encountered an issue on %s: %s", target_url, exc)

    if submitted_ok:
        app_rec = mark_application_as_applied(
            session,
            job_id=job.id,  # type: ignore[arg-type]
            method=ApplicationMethod.PORTAL,
            resume_id=resume.id,
            notes=(
                f"Naukri Apply ({target_url}) | Fields filled ({len(filled_fields)}) | "
                f"Resume: {Path(resume.file_path_pdf).name} | Submitted: True"
            ),
        )
        return {
            "application_id": app_rec.id,
            "job_id": job.id,
            "company": job.company,
            "title": job.title,
            "status": app_rec.status.value,
            "method": app_rec.method.value,
            "filled_fields": filled_fields,
            "browser_submitted": True,
            "resume_used": resume.file_path_pdf,
            "proof_screenshot": screenshot_path_str,
            "similar_postings": similar_postings,
        }

    # Mark non-1-click / external / expired Naukri jobs as SKIPPED so they don't clog future runs
    job.status = JobStatus.SKIPPED
    session.add(job)
    session.commit()

    return {
        "application_id": None,
        "job_id": job.id,
        "company": job.company,
        "title": job.title,
        "status": "SKIPPED",
        "method": "PORTAL",
        "filled_fields": filled_fields,
        "browser_submitted": False,
        "resume_used": resume.file_path_pdf,
        "proof_screenshot": "",
        "similar_postings": [],
    }

