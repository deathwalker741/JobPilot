"""Zero-AI LinkedIn Easy Apply Bot & Gmail Web ('Hiring Now' Post) Auto-Applier."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field
from sqlmodel import Session

from app.apply.form_assist import mark_application_as_applied
from app.config import logger, settings
from app.llm.client import LLMError, llm
from app.models import ApplicationMethod, Job, JobStatus, Resume
from app.pipeline.supervisor import (
    extract_true_author_and_salutation,
    get_few_shot_rules_block,
    is_excluded_company,
    normalize_company_name,
)
from app.resume.profile import MasterProfile, load_profile
from app.sources.linkedin import (
    JOB_ID_PATTERNS,
    NON_HUMAN_GREETING_TOKENS,
    _is_clean_role_title,
)


class OutreachEmailDraft(BaseModel):
    clean_role_title: str = Field(
        description="Clean, professional job title (e.g. 'Manager - Founder\\'s Office', 'Associate Consultant - Strategy', 'Product Strategy Manager'). Never a URL or filler phrase."
    )
    job_id: str = Field(
        default="",
        description="Explicit Job ID / Req ID if mentioned in the post/JD; empty string '' if none.",
    )
    salutation_name: str = Field(
        default="Hiring Team",
        description="Recruiter first name if clearly a human name, otherwise 'Hiring Team'.",
    )
    email_body: str = Field(
        description="Polished, natural executive outreach email body (130-165 words) including greeting, 2-3 tailored impact bullets from the candidate's real experience, key availability details, and professional sign-off."
    )


def format_exact_subject_line(role_title: str, job_id: str, candidate_name: str) -> str:
    """Format the email subject strictly as:
    `{Job Name}, {Job ID}, {My Name}` (if Job ID is present)
    or `{Job Name}, {My Name}` (if no Job ID is present).
    """
    clean_title = re.sub(r"https?://\S+", "", (role_title or "").strip()).strip(" -–|,:")
    if not _is_clean_role_title(clean_title):
        clean_title = "Strategy & Founder's Office Role"

    clean_jid = (job_id or "").strip(" ,|-:#")
    # Only include job_id if it looks like a real alphanumeric Req/Job code containing digits
    if clean_jid and any(c.isdigit() for c in clean_jid) and "http" not in clean_jid.lower() and len(clean_jid) <= 22:
        return f"{clean_title}, {clean_jid}, {candidate_name}"
    return f"{clean_title}, {candidate_name}"


def build_why_best_fit_email(
    job: Job,
    profile: Optional[MasterProfile] = None,
    use_llm: Optional[bool] = None,
) -> Tuple[str, str, str]:
    """Build `(recipient_email, subject, body_text)` for a LinkedIn 'Hiring Now'
    post or email-based job opening.
    - Subject strictly follows: `Job Name, ID (if there), <Candidate Name>`
    - Uses configured LLM for polished, tailored executive copy,
      with a rock-solid fallback built dynamically from `data/master/profile.yaml`.
    """
    active_profile = profile or load_profile()
    desc = job.description_text or ""
    low = f"{job.title} {job.company} {desc}".lower()

    # 1. Extract recipient email from apply_url or description_text
    recipient_email = ""
    if (job.apply_url or "").startswith("mailto:"):
        recipient_email = job.apply_url.replace("mailto:", "").strip()
    if not recipient_email:
        m_em = re.search(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b", desc)
        if m_em:
            recipient_email = m_em.group(0).strip()

    # 2. Always use "Hiring Team" for salutation (never mention individual recruiter names)
    norm_company = normalize_company_name(job.company)
    poster_name = "Hiring Team"

    job_id_str = ""
    m_jid_meta = re.search(r"^Job ID:[ \t]*(.+)$", desc, re.M)
    if m_jid_meta and m_jid_meta.group(1).strip():
        job_id_str = m_jid_meta.group(1).strip()
    if not job_id_str:
        # Check if LinkedIn job URL has a numeric ID or if description explicitly labels a Job/Req ID
        m_li_url = re.search(r"/jobs/view/(\d+)", f"{job.url} {desc}")
        if m_li_url:
            job_id_str = f"ID: {m_li_url.group(1)}"
        else:
            for jpat in JOB_ID_PATTERNS:
                m_j = re.search(jpat, desc, re.I)
                if m_j and any(ch.isdigit() for ch in m_j.group(1)):
                    job_id_str = m_j.group(1).strip()
                    break

    clean_role = job.title.strip() if _is_clean_role_title(job.title) else "Manager - Strategy & Founder's Office"
    comp_display = (
        norm_company
        if (norm_company and not any(x in norm_company.lower() for x in ("stealth", "hiring organization", "linkedin employer")))
        else "your organization"
    )

    from app.resume.profile import load_answers_bank
    bank = load_answers_bank()
    comp_bank = bank.get("compensation", {})
    np_bank = bank.get("notice_period", {})
    edu_first = active_profile.education[0] if active_profile.education else None
    edu_line = f"{edu_first.degree}, {edu_first.institution}" if edu_first else ""
    exp_lines = []
    for exp in active_profile.experience[:3]:
        top_b = "; ".join(exp.bullets[:2])
        exp_lines.append(f"- {exp.title}, {exp.company} ({exp.start_date}–{exp.end_date}): {top_b}")
    highlights_block = "\n".join(exp_lines) if exp_lines else f"- {active_profile.summary}"
    notice_txt = np_bank.get("text") or active_profile.notice_period or "Available"
    cur_ctc = comp_bank.get("current_ctc_text") or ""
    exp_ctc = comp_bank.get("expected_ctc_text") or ""
    ctc_line = f" | Current CTC: {cur_ctc}, Expected: {exp_ctc}" if (cur_ctc or exp_ctc) else ""

    # 3. Try configured LLM for polished, tailored outreach copy
    should_use_llm = use_llm if use_llm is not None else settings.is_ai_enabled()
    if should_use_llm:
        try:
            compact_prompt = (
                f"Candidate: {active_profile.contact.name} | {edu_line} | Phone: {active_profile.contact.phone} | "
                f"Email: {active_profile.contact.email} | LinkedIn: {active_profile.contact.linkedin or ''}\n"
                f"Candidate Highlights:\n{highlights_block}\n"
                f"- Availability: {notice_txt}{ctc_line}\n\n"
                f"Target Role: {clean_role}\n"
                f"Target Company: {comp_display}\n"
                f"Recruiter/Poster Hint: {poster_name}\n"
                f"Job ID Hint: {job_id_str}\n"
                f"Job/Post Text:\n{desc[:1200]}"
            )
            draft = llm(
                compact_prompt,
                schema=OutreachEmailDraft,
                task="outreach_email_draft",
                system_prompt=(
                    "Write a highly polished, crisp, executive-grade job application email. "
                    "Tone: confident, concise, human, zero fluff. "
                    "Structure:\n"
                    "1. Strictly start with 'Dear Hiring Team,' (NEVER mention a recruiter's name).\n"
                    "2. Crisp 2-sentence opening referencing the specific role and how the candidate's background fits.\n"
                    "3. 3 sharp bullet points ('• ') matching the candidate's real quantified achievements directly to this JD.\n"
                    f"4. Brief availability line ({edu_line} | {notice_txt}). Do NOT mention location or city preferences in the email.\n"
                    "5. Polite sign-off with full contact details."
                    + get_few_shot_rules_block()
                ),
                max_retries=2,
                timeout=18.0,
            )
            if _is_clean_role_title(draft.clean_role_title):
                clean_role = draft.clean_role_title.strip()
            subject = format_exact_subject_line(clean_role, job_id_str, active_profile.contact.name)
            body_clean = draft.email_body.strip()
            body_clean = re.sub(r"^(?:Dear|Hi|Hello)\s+[^\n,]+,", "Dear Hiring Team,", body_clean, count=1, flags=re.I)
            body_clean = re.sub(r"\n?•\s*Location[^\n]*", "", body_clean, flags=re.I)
            if len(body_clean) >= 150:
                return recipient_email, subject, body_clean
        except LLMError as exc:
            logger.debug("LLM email draft fallback: %s", exc)

    # 4. Polished Executive Fallback (built dynamically from profile.yaml when LLM is disabled/offline)
    subject = format_exact_subject_line(clean_role, job_id_str, active_profile.contact.name)

    selected_bullets: List[str] = []
    for exp in active_profile.experience[:3]:
        if exp.bullets:
            selected_bullets.append(f"• {exp.title} ({exp.company}): {exp.bullets[0]}")
    for b in active_profile.bullet_bank:
        if len(selected_bullets) >= 3:
            break
        selected_bullets.append(f"• {b}")

    bullets_block = "\n".join(selected_bullets[:3])
    at_company_phrase = f" at {comp_display}" if comp_display != "your organization" else ""
    summary_intro = (
        active_profile.summary.strip()
        if active_profile.summary and active_profile.summary.strip()
        else "I bring a strong track record of delivering measurable impact across my roles."
    )
    linkedin_str = active_profile.contact.linkedin or ""
    if linkedin_str and not linkedin_str.startswith("http"):
        linkedin_str = f"https://{linkedin_str}"

    body_text = (
        f"Dear Hiring Team,\n\n"
        f"I am writing to apply for the {clean_role} position{at_company_phrase}. {summary_intro}\n\n"
        f"{bullets_block}\n\n"
        f"Quick Profile Snapshot:\n"
        + (f"• Education: {edu_line}\n" if edu_line else "")
        + f"• Availability: {notice_txt}\n\n"
        f"I have attached my tailored resume for your consideration and would welcome the opportunity for a brief discussion this week.\n\n"
        f"Best regards,\n"
        f"{active_profile.contact.name}\n"
        + (f"{edu_line}\n" if edu_line else "")
        + f"Phone: {active_profile.contact.phone or ''} | Email: {active_profile.contact.email}\n"
        + (f"LinkedIn: {linkedin_str}" if linkedin_str else "")
    ).strip()

    return recipient_email, subject, body_text


def apply_via_gmail_web(
    page: Any,
    session: Session,
    job: Job,
    resume: Resume,
    profile: Optional[MasterProfile] = None,
    use_llm: Optional[bool] = None,
) -> Dict[str, Any]:
    """Send a tailored 'Why I'm Best for the Role' email with the exact-format PDF resume attached
    directly via the user's logged-in Gmail Web (`mail.google.com`) tab in Chrome.
    """
    recipient_email, subject, body_text = build_why_best_fit_email(job, profile=profile, use_llm=use_llm)
    if is_excluded_company(company=job.company, url=job.url, email=recipient_email, title=job.title):
        logger.info("Skipping excluded company for Gmail outreach: %s (%s)", job.company, recipient_email)
        job.status = JobStatus.SKIPPED
        session.add(job)
        session.commit()
        return {
            "application_id": None,
            "job_id": job.id,
            "company": job.company,
            "title": job.title,
            "recipient_email": recipient_email,
            "subject": subject,
            "status": "SKIPPED",
            "method": "EMAIL",
            "resume_used": resume.file_path_pdf,
            "browser_submitted": False,
            "proof_screenshot": "",
        }
    comp_slug = re.sub(r"[^a-z0-9]+", "_", job.company.lower()).strip("_")
    proof_file = settings.generated_dir / f"proof_job_{job.id}_{comp_slug}.png"
    screenshot_path_str = ""
    sent_ok = False

    if recipient_email:
        try:
            if "mail.google.com/mail" not in page.url.lower():
                page.goto("https://mail.google.com/mail/u/0/#inbox", wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(4500)
            else:
                page.wait_for_timeout(1500)

            # Click Compose button with force=True (bypasses Gmail's transparent .aSs overlay)
            compose_btn = page.locator("div[gh='cm'], div[role='button']:has-text('Compose')").first
            if compose_btn.count() > 0:
                compose_btn.click(force=True, timeout=4000)
                page.wait_for_timeout(2200)

            # 1. Fill 'To' recipient field
            to_input = page.locator(
                "input[aria-label*='To recipients' i], input[aria-label*='To' i], input[peoplekit-id], textarea[name='to']"
            ).first
            to_input.wait_for(state="visible", timeout=8000)
            to_input.click(force=True, timeout=3000)
            to_input.fill(recipient_email)
            page.wait_for_timeout(600)
            to_input.press("Enter")
            page.wait_for_timeout(500)

            # 2. Fill 'Subject' field
            subj_input = page.locator("input[name='subjectbox'], input[aria-label*='Subject' i]").first
            if subj_input.count() > 0:
                subj_input.click(force=True, timeout=3000)
                subj_input.fill(subject)
                page.wait_for_timeout(400)

            # 3. Fill Email Body
            body_el = page.locator("div[aria-label='Message Body'], div[role='textbox'][aria-label*='Body' i]").first
            if body_el.count() > 0:
                body_el.click(force=True, timeout=3000)
                body_el.fill(body_text)
                page.wait_for_timeout(500)

            # 4. Attach Tailored Exact-Format PDF Resume
            if resume.file_path_pdf and Path(resume.file_path_pdf).exists():
                file_input = page.locator("input[name='Filedata'], input[type='file']").first
                if file_input.count() > 0:
                    file_input.set_input_files(resume.file_path_pdf)
                    page.wait_for_timeout(3000)

            # 5. Save Proof Screenshot of the composed email + attached PDF before clicking Send
            try:
                page.screenshot(path=str(proof_file), full_page=True)
                screenshot_path_str = str(proof_file)
            except Exception:
                pass

            # 6. Click Send button (or Ctrl+Enter shortcut)
            send_btn = page.locator("div[role='button'][aria-label*='Send' i], div[data-tooltip*='Send' i]").first
            if send_btn.count() > 0 and send_btn.is_visible():
                send_btn.click(force=True, timeout=4000)
                page.wait_for_timeout(2500)
                sent_ok = True
            else:
                body_el.press("Control+Enter")
                page.wait_for_timeout(2500)
                sent_ok = True
        except Exception as exc:
            logger.warning("Gmail Web send encountered an error for %s: %s", recipient_email, exc)

    app_rec = None
    if sent_ok:
        app_rec = mark_application_as_applied(
            session,
            job_id=job.id,  # type: ignore[arg-type]
            method=ApplicationMethod.EMAIL,
            resume_id=resume.id,
            notes=(
                f"LinkedIn Hiring Post Email sent to {recipient_email} | Subject: {subject} "
                f"| Resume: {Path(resume.file_path_pdf).name} | Sent: {sent_ok}"
            ),
        )

    return {
        "application_id": app_rec.id if app_rec else None,
        "job_id": job.id,
        "company": job.company,
        "title": job.title,
        "recipient_email": recipient_email,
        "subject": subject,
        "status": app_rec.status.value if app_rec else "PREPARED",
        "method": app_rec.method.value if app_rec else "EMAIL",
        "resume_used": resume.file_path_pdf,
        "browser_submitted": sent_ok,
        "proof_screenshot": screenshot_path_str,
    }


def _answer_linkedin_modal_field(label_text: str, input_type: str = "text") -> str:
    """Deterministic Zero-AI rule engine for LinkedIn Easy Apply screening questions.
    Reads candidate details dynamically from `data/master/answers_bank.yaml` and `profile.yaml`.
    """
    from app.resume.profile import load_answers_bank
    prof = load_profile()
    bank = load_answers_bank()
    comp_bank = bank.get("compensation", {})
    np_bank = bank.get("notice_period", {})
    loc_bank = bank.get("locations", {})
    exp_bank = bank.get("experience_years", {})
    edu_bank = bank.get("education", {})

    q = label_text.strip().lower()

    # 1. Compensation / CTC
    if any(k in q for k in ("expected ctc", "expected salary", "desired salary", "expected compensation", "ectc")):
        exp_lpa = str(comp_bank.get("expected_ctc_lpa") or "15")
        exp_inr = str(comp_bank.get("expected_ctc_inr") or "1500000")
        exp_txt = str(comp_bank.get("expected_ctc_text") or exp_lpa)
        if input_type == "number" or "lpa" in q or "lakhs" in q:
            return exp_lpa if ("lpa" in q or "lakh" in q) else exp_inr
        return exp_txt
    if any(k in q for k in ("current ctc", "current salary", "present ctc", "present salary", "cctc", "fixed ctc")):
        cur_lpa = str(comp_bank.get("current_ctc_lpa") or "10")
        cur_inr = str(comp_bank.get("current_ctc_inr") or "1000000")
        cur_txt = str(comp_bank.get("current_ctc_text") or cur_lpa)
        if input_type == "number" or "lpa" in q or "lakhs" in q:
            return cur_lpa if ("lpa" in q or "lakh" in q) else cur_inr
        return cur_txt

    # 2. Notice Period & Joining Date
    if any(k in q for k in ("joining date", "date of joining", "last working day", "lwd", "when can you join", "earliest start")):
        if input_type == "date":
            return str(np_bank.get("joining_date_iso") or "")
        return str(np_bank.get("text") or prof.notice_period or "30 days")
    if "serving notice" in q:
        return "Yes" if "serving" in str(np_bank.get("status", "")).lower() else "No"
    if "notice period" in q or "how soon can you join" in q:
        if input_type == "number" or "in days" in q or "number of days" in q or "days" in q:
            return str(np_bank.get("days_numeric") or "30")
        if "month" in q:
            try:
                return str(max(0, round(int(np_bank.get("days_numeric") or 30) / 30)))
            except Exception:
                return "1"
        return str(np_bank.get("text") or prof.notice_period or "30 days")

    # 3. Experience Years
    if any(k in q for k in ("how many years", "years of experience", "total experience", "work experience", "relevant experience")):
        return str(exp_bank.get("total") or "2")

    # 4. Contact & Links
    if "phone" in q or "mobile" in q:
        return prof.contact.phone or ""
    if "email" in q:
        return prof.contact.email or ""
    if "linkedin" in q:
        return prof.contact.linkedin or ""
    if "city" in q or "current location" in q:
        return str(loc_bank.get("current_city") or prof.contact.location or "")

    # 5. Education / GPA
    if "gpa" in q or "cgpa" in q or "percentage" in q:
        return (prof.education[0].gpa_or_score if prof.education and prof.education[0].gpa_or_score else "8")
    if "degree" in q or "qualification" in q or "university" in q or "college" in q:
        return str(edu_bank.get("full_text") or (
            f"{prof.education[0].degree}, {prof.education[0].institution}" if prof.education else ""
        ))

    # 6. Open-ended screening questions
    if input_type != "number" and any(
        k in q for k in ("why", "describe", "tell us", "cover letter", "summary", "fit", "achievement", "project")
    ):
        if settings.is_ai_enabled():
            try:
                ans = llm(
                    f"Question: {label_text}\nCandidate: {prof.contact.name} | {prof.summary}",
                    task="screening_question",
                    system_prompt="Answer this job application question in 2 concise, factual executive sentences.",
                    max_retries=1,
                    timeout=10.0,
                )
                if ans and len(ans.strip()) > 10:
                    return ans.strip()
            except Exception:
                pass
        return prof.summary or f"Experienced professional interested in this role ({prof.contact.name})."

    # Default numeric vs text fallback
    if input_type == "number":
        return str(exp_bank.get("total") or "2")
    return "Yes"


def _fill_linkedin_easy_apply_step(page: Any, resume_pdf_path: str) -> List[str]:
    """Fill all visible inputs, dropdowns, radio buttons, date pickers, and file uploads
    on the current LinkedIn 2026 Easy Apply modal step.
    """
    filled: List[str] = []

    # 1. Upload tailored PDF resume if 'Upload resume' button or file input is present
    if resume_pdf_path and Path(resume_pdf_path).exists():
        abs_pdf = str(Path(resume_pdf_path).resolve())
        try:
            f_in = page.locator("input[type='file']").first
            if f_in.count() > 0:
                f_in.set_input_files(abs_pdf)
                page.wait_for_timeout(700)
                filled.append("resume_pdf_upload")
            else:
                up_btn = page.locator(
                    "button:has-text('Upload resume'):visible, label:has-text('Upload resume'):visible"
                ).first
                if up_btn.count() > 0:
                    with page.expect_file_chooser(timeout=2000) as fc_info:
                        up_btn.click(timeout=1500)
                    fc_info.value.set_files(abs_pdf)
                    page.wait_for_timeout(900)
                    filled.append("resume_pdf_upload")
        except Exception:
            pass

    # 2. Visible radio button groups (Resume selection, Yes/No questions, Notice period options)
    try:
        checked_radios = page.evaluate(
            """() => {
                const picked = [];
                const radios = Array.from(document.querySelectorAll('input[type="radio"]')).filter(r => {
                    const lbl = document.querySelector(`label[for="${CSS.escape(r.id)}"]`) || r.closest('label') || r.parentElement;
                    return (r.offsetParent !== null) || (lbl && lbl.offsetParent !== null);
                });
                const groups = new Map();
                radios.forEach((r, idx) => {
                    const container = r.closest('fieldset') || (r.parentElement && r.parentElement.parentElement) || r.parentElement;
                    const key = r.name || (container ? container.innerText.slice(0, 60) : ('g' + idx));
                    if (!groups.has(key)) groups.set(key, []);
                    groups.get(key).push(r);
                });
                for (const [key, grp] of groups.entries()) {
                    if (!grp.some(r => r.checked)) {
                        let chosen = grp[0];
                        const kLow = key.toLowerCase();
                        for (const r of grp) {
                            const lbl = document.querySelector(`label[for="${CSS.escape(r.id)}"]`) || r.closest('label') || r.parentElement;
                            const t = lbl ? lbl.innerText.trim().toLowerCase() : '';
                            if (kLow.includes('sponsorship') || kLow.includes('visa') || kLow.includes('relatives') || kLow.includes('previously worked')) {
                                if (t.startsWith('no')) { chosen = r; break; }
                            } else if (kLow.includes('join') || kLow.includes('notice')) {
                                if (t.includes('immediate') || t.includes('15') || t.includes('0') || t.includes('less') || t.includes('30')) {
                                    chosen = r; break;
                                }
                            } else if (t === 'yes') {
                                chosen = r; break;
                            }
                        }
                        const clickTarget = document.querySelector(`label[for="${CSS.escape(chosen.id)}"]`) || chosen.closest('label') || chosen;
                        clickTarget.click();
                        picked.push('radio:' + key.slice(0, 25));
                    }
                }
                return picked;
            }"""
        )
        if isinstance(checked_radios, list):
            filled.extend(checked_radios)
    except Exception:
        pass

    # 3. Visible text, number, tel, date-picker inputs, textareas, and selects
    try:
        vis_els = page.locator("input:visible, textarea:visible, select:visible").all()
        for el in vis_els:
            try:
                el_id = el.get_attribute("id") or ""
                if el_id in ("_r_4_", "_r_p_", "_r_s_"):
                    continue
                tag = el.evaluate("e => e.tagName.toLowerCase()")
                inp_type = (el.get_attribute("type") or "text").lower()
                test_id = (el.get_attribute("data-testid") or "").lower()
                if inp_type in ("radio", "checkbox", "file", "hidden", "submit", "button", "search"):
                    continue

                if "date-picker" in test_id or inp_type == "date":
                    el.fill("12/20/2026" if "date-picker" in test_id else "2026-12-20")
                    el.press("Tab")
                    filled.append("date:12/20/2026")
                    continue

                lbl_txt = el.evaluate(
                    """e => {
                        if (e.id) {
                            const l = document.querySelector(`label[for="${CSS.escape(e.id)}"]`);
                            if (l && l.innerText.trim()) return l.innerText.trim();
                        }
                        if (e.getAttribute('aria-label')) return e.getAttribute('aria-label');
                        let p = e.parentElement;
                        for (let i = 0; i < 4 && p; i++) {
                            const txt = (p.innerText || '').trim().split('\\n')[0];
                            if (txt && txt.length > 2 && txt.length < 160) return txt;
                            p = p.parentElement;
                        }
                        return '';
                    }"""
                )
                q = (lbl_txt or "").lower()
                if "search by title" in q or "select language" in q:
                    continue

                if tag == "select":
                    val = el.input_value()
                    if not val or "select" in val.lower():
                        options = [o.inner_text().strip() for o in el.locator("option").all()]
                        target_opt = ""
                        if any(k in q for k in ("sponsorship", "visa", "disability", "veteran")):
                            for o in options:
                                if o.lower().startswith("no"):
                                    target_opt = o
                                    break
                        elif any(k in q for k in ("notice", "join")):
                            for o in options:
                                if any(k in o.lower() for k in ("immediate", "0", "15", "less than", "30")):
                                    target_opt = o
                                    break
                        else:
                            for o in options:
                                if o.lower().startswith("yes"):
                                    target_opt = o
                                    break
                        if target_opt:
                            el.select_option(label=target_opt)
                        elif len(options) > 1:
                            el.select_option(index=1)
                        filled.append(f"select:{q[:25]}")
                    continue

                curr_val = (el.input_value() or "").strip()
                has_err = el.evaluate(
                    """e => {
                        const p = e.parentElement && e.parentElement.parentElement;
                        const t = p ? p.innerText.toLowerCase() : '';
                        return t.includes('invalid input') || t.includes('enter a whole number') || t.includes('enter a decimal') || t.includes('field is required');
                    }"""
                )

                should_fill = (
                    not curr_val
                    or has_err
                    or any(k in q for k in ("ctc", "salary", "compensation", "notice", "joining", "lwd"))
                )
                if should_fill:
                    if has_err and curr_val and not curr_val.isdigit():
                        ans = "2500000" if "expected" in q else ("1900000" if any(k in q for k in ("current", "compensation", "ctc", "salary")) else "3")
                    elif any(k in q for k in ("expected", "desired", "ectc")) and any(k in q for k in ("ctc", "salary", "compensation", "pay", "inr", "package", "ectc")):
                        ans = "25" if ("lpa" in q or "lakh" in q) else "2500000"
                    elif any(k in q for k in ("current", "present", "fixed", "cctc")) and any(k in q for k in ("ctc", "salary", "compensation", "pay", "inr", "package", "cctc")):
                        ans = "19" if ("lpa" in q or "lakh" in q) else "1900000"
                    elif any(k in q for k in ("compensation", "ctc", "salary", "remuneration")):
                        ans = "1900000"
                    elif any(k in q for k in ("years", "experience", "how many")):
                        ans = "1" if any(p in q for p in ("pharma", "market access", "rwd")) else "3"
                    elif any(k in q for k in ("notice", "how soon")):
                        ans = "0" if (inp_type == "number" or "days" in q or "month" in q) else "Immediate joiner (Dec 20)"
                    elif any(k in q for k in ("based", "city", "location", "where are you")):
                        ans = "Bengaluru, Karnataka, India"
                    elif tag == "textarea" or any(k in q for k in ("summary", "cover", "why", "describe", "tell us", "fit", "achievement")):
                        ans = _answer_linkedin_modal_field(lbl_txt or "summary", input_type="textarea")
                    else:
                        ans = _answer_linkedin_modal_field(lbl_txt or "question", input_type=inp_type)

                    el.fill(ans)
                    page.wait_for_timeout(150)
                    filled.append((lbl_txt or tag)[:35])
                    if any(k in q for k in ("city", "location", "based")):
                        page.wait_for_timeout(450)
                        opt = page.locator(
                            "div[data-floating-ui-portal] p:visible, div[role='option']:visible, li[role='option']:visible"
                        ).first
                        if opt.count() > 0:
                            opt.click(force=True, timeout=1200)
                        else:
                            el.press("Escape")
            except Exception:
                continue
    except Exception:
        pass

    return filled


def apply_linkedin_easy_apply(
    page: Any,
    session: Session,
    job: Job,
    resume: Resume,
) -> Dict[str, Any]:
    """Open a LinkedIn job posting, click Easy Apply, step through all modal screens,
    upload the tailored exact-format PDF resume, fill CTC (19 LPA / 25 LPA) and Notice Period
    (Immediate joiner / Dec 20), capture a proof screenshot, and click Submit application.
    """
    target_url = job.apply_url or job.url
    if is_excluded_company(company=job.company, url=target_url, title=job.title):
        logger.info("Skipping excluded company on LinkedIn Easy Apply: %s (%s)", job.company, job.title)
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
            "daily_limit_reached": False,
        }
    comp_slug = re.sub(r"[^a-z0-9]+", "_", job.company.lower()).strip("_")
    proof_file = settings.generated_dir / f"proof_job_{job.id}_{comp_slug}.png"
    screenshot_path_str = ""
    filled_fields: List[str] = []
    submitted_ok = False
    daily_limit_reached = False

    try:
        page.goto(target_url, wait_until="domcontentloaded", timeout=22000)
        page.wait_for_timeout(2400)

        easy_btn = page.locator(
            "button[aria-label*='Easy Apply' i]:visible, a[aria-label*='Easy Apply' i]:visible, "
            "a[href*='openSDUIApplyFlow']:visible, button.jobs-apply-button:visible, "
            "button:has-text('Easy Apply'):visible, a:has-text('Easy Apply'):visible"
        ).first
        if easy_btn.count() > 0:
            easy_btn.click(force=True, timeout=4000)
            page.wait_for_timeout(2200)

            try:
                body_txt = page.locator("body").inner_text()
            except Exception:
                body_txt = ""
            if "easy apply limit" in body_txt.lower():
                daily_limit_reached = True
                try:
                    got_it = page.locator("button:has-text('Got it'):visible").first
                    if got_it.count() > 0:
                        got_it.click(force=True, timeout=2000)
                        page.wait_for_timeout(600)
                    save_btn = page.locator("button[aria-label*='Save' i]:visible, button:has-text('Save'):visible").first
                    if save_btn.count() > 0 and "saved" not in (save_btn.inner_text() or "").lower():
                        save_btn.click(force=True, timeout=2000)
                        page.wait_for_timeout(600)
                except Exception:
                    pass

                # Check if job description has a direct HR email so we can still apply via Gmail Web
                emails_in_desc = re.findall(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", f"{job.description_text or ''}\n{body_txt}")
                own_email_low = (load_profile().contact.email or "").lower()
                valid_emails = [
                    em.lower() for em in emails_in_desc
                    if not any(bad in em.lower() for bad in ("linkedin.com", "example.com", "sentry.io"))
                    and (not own_email_low or own_email_low not in em.lower())
                ]
                if valid_emails:
                    job.apply_url = f"mailto:{valid_emails[0]}"
                    session.add(job)
                    session.commit()
                    gmail_out = apply_via_gmail_web(page, session, job=job, resume=resume)
                    gmail_out["daily_limit_reached"] = True
                    return gmail_out

                return {
                    "application_id": None,
                    "job_id": job.id,
                    "company": job.company,
                    "title": job.title,
                    "status": "SHORTLISTED",
                    "method": "PORTAL",
                    "filled_fields": [],
                    "browser_submitted": False,
                    "daily_limit_reached": True,
                    "resume_used": resume.file_path_pdf,
                    "proof_screenshot": "",
                }

            for _step in range(9):
                step_filled = _fill_linkedin_easy_apply_step(page, resume.file_path_pdf)
                filled_fields.extend(step_filled)

                modal_loc = page.locator("div.jobs-easy-apply-modal, div[data-test-modal-id='easy-apply-modal'], div[role='dialog']").last
                scope = modal_loc if modal_loc.count() > 0 else page

                # Check if 'Submit application' button is visible inside modal
                submit_btn = scope.locator(
                    "button[aria-label*='Submit application' i]:visible, button:has-text('Submit application'):visible, button:has-text('Submit'):visible"
                ).first
                if submit_btn.count() > 0 and submit_btn.is_visible():
                    try:
                        page.screenshot(path=str(proof_file), full_page=False)
                        screenshot_path_str = str(proof_file)
                    except Exception:
                        pass
                    submit_btn.click(force=True, timeout=4000)
                    page.wait_for_timeout(2200)
                    submitted_ok = True
                    break

                # Otherwise click 'Review' or 'Next' or 'Continue' inside modal (never job-list pagination)
                next_btn = scope.locator(
                    "button[aria-label*='Review your application' i]:visible, button:has-text('Review'):visible, "
                    "button[aria-label*='Continue to next step' i]:visible, "
                    "button:has-text('Next'):visible:not([data-testid*='pagination']), button:has-text('Continue'):visible"
                ).first
                if next_btn.count() > 0 and next_btn.is_visible():
                    next_btn.click(force=True, timeout=3000)
                    page.wait_for_timeout(1300)
                else:
                    break
        else:
            # Capture screenshot of the LinkedIn job page even if external apply
            try:
                page.screenshot(path=str(proof_file), full_page=False)
                screenshot_path_str = str(proof_file)
            except Exception:
                pass
    except Exception as exc:
        logger.warning("LinkedIn Easy Apply encountered an issue on %s: %s", target_url, exc)

    app_rec = None
    if submitted_ok:
        app_rec = mark_application_as_applied(
            session,
            job_id=job.id,  # type: ignore[arg-type]
            method=ApplicationMethod.PORTAL,
            resume_id=resume.id,
            notes=(
                f"LinkedIn Apply ({target_url}) | Fields filled ({len(filled_fields)}) | "
                f"Resume: {Path(resume.file_path_pdf).name} | Submitted: {submitted_ok}"
            ),
        )
    elif not daily_limit_reached:
        job.status = JobStatus.SKIPPED
        session.add(job)
        session.commit()

    return {
        "application_id": app_rec.id if app_rec else None,
        "job_id": job.id,
        "company": job.company,
        "title": job.title,
        "status": app_rec.status.value if app_rec else "PREPARED",
        "method": app_rec.method.value if app_rec else "PORTAL",
        "filled_fields": filled_fields,
        "browser_submitted": submitted_ok,
        "resume_used": resume.file_path_pdf,
        "proof_screenshot": screenshot_path_str,
    }


MAX_DAILY_CONNECT_DM = 12  # Safe daily cap (well below LinkedIn's ~20-25/day soft limit)


def _check_and_bump_connect_quota(increment: bool = False) -> tuple[bool, int]:
    """Track rolling 24h LinkedIn Connect/DM count in data/linkedin_connect_state.json."""
    import json
    import time

    state_path = settings.data_dir / "linkedin_connect_state.json"
    now = time.time()
    timestamps: List[float] = []
    if state_path.exists():
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
            timestamps = [float(t) for t in data.get("timestamps", []) if now - float(t) < 86400]
        except Exception:
            timestamps = []
    if increment:
        timestamps.append(now)
        try:
            state_path.parent.mkdir(parents=True, exist_ok=True)
            state_path.write_text(json.dumps({"timestamps": timestamps}, indent=2), encoding="utf-8")
        except Exception:
            pass
    return len(timestamps) < MAX_DAILY_CONNECT_DM, len(timestamps)


def apply_via_linkedin_connect_and_message(
    page: Any,
    session: Session,
    job: Job,
    resume: Resume,
    profile: MasterProfile,
) -> Dict[str, Any]:
    """Send a private LinkedIn Connection Request (with personalized note) or Direct Message
    to a hiring poster's `/in/...` profile. NEVER comments or posts publicly.
    """
    profile_url = (job.apply_url or job.url or "").strip()
    if is_excluded_company(job.company, job.title, job.description_text or "", profile_url):
        logger.info("Skipping excluded company LinkedIn Connect/DM: %s (%s)", job.company, job.title)
        job.status = JobStatus.SKIPPED
        session.add(job)
        session.commit()
        return {
            "application_id": None,
            "job_id": job.id,
            "company": job.company,
            "title": job.title,
            "profile_url": profile_url,
            "status": "SKIPPED",
            "browser_submitted": False,
            "resume_used": resume.file_path_pdf,
            "proof_screenshot": "",
        }

    allowed, used_today = _check_and_bump_connect_quota(increment=False)
    if not allowed:
        logger.info("Daily LinkedIn Connect/DM cap reached (%d/%d); deferring %s.", used_today, MAX_DAILY_CONNECT_DM, profile_url)
        return {
            "application_id": None,
            "job_id": job.id,
            "company": job.company,
            "title": job.title,
            "profile_url": profile_url,
            "status": "PREPARED",
            "browser_submitted": False,
            "resume_used": resume.file_path_pdf,
            "proof_screenshot": "",
        }

    _prof_note = load_profile()
    _cur_role = _prof_note.experience[0].title if _prof_note.experience else "Professional"
    _cur_comp = _prof_note.experience[0].company if _prof_note.experience else ""
    _bg = f"{_cur_role} at {_cur_comp}".strip(" at") if _cur_comp else _cur_role
    short_note = (
        f"Hi, saw your post for {job.title} at {job.company}. I'm a {_bg} "
        f"with relevant experience for this role. Would love to connect and share my resume!"
    )[:290]

    sent_ok = False
    action_taken = "none"
    screenshot_path_str = ""
    try:
        page.goto(profile_url, wait_until="domcontentloaded", timeout=25000)
        page.wait_for_timeout(3000)

        # 1. Try direct Message if already 1st-degree connected (no Connect button visible)
        connect_btn = page.locator("main button:has-text('Connect')").first
        pending_btn = page.locator("main button:has-text('Pending')").first
        msg_btn = page.locator("main button:has-text('Message')").first

        if pending_btn.count() > 0 and pending_btn.is_visible():
            action_taken = "already_pending"
        elif connect_btn.count() > 0 and connect_btn.is_visible():
            connect_btn.click(timeout=4000)
            page.wait_for_timeout(1200)
            add_note_btn = page.locator("button:has-text('Add a note')").first
            if add_note_btn.count() > 0 and add_note_btn.is_visible():
                add_note_btn.click(timeout=3000)
                page.wait_for_timeout(800)
                ta = page.locator("textarea[name='message'], textarea#custom-message").first
                if ta.count() > 0 and ta.is_visible():
                    ta.fill(short_note)
                    page.wait_for_timeout(500)
            send_btn = page.locator("button[aria-label='Send invitation'], button:has-text('Send'):visible").first
            if send_btn.count() > 0 and send_btn.is_visible() and send_btn.is_enabled():
                send_btn.click(timeout=4000)
                page.wait_for_timeout(1500)
                sent_ok = True
                action_taken = "connect_with_note"
        elif msg_btn.count() > 0 and msg_btn.is_visible():
            msg_btn.click(timeout=4000)
            page.wait_for_timeout(1500)
            msg_box = page.locator("div.msg-form__contenteditable[contenteditable='true']").first
            if msg_box.count() > 0 and msg_box.is_visible():
                msg_box.click()
                page.keyboard.type(short_note, delay=15)
                page.wait_for_timeout(500)
                send_msg = page.locator("button.msg-form__send-button:visible, button[type='submit']:has-text('Send'):visible").first
                if send_msg.count() > 0 and send_msg.is_enabled():
                    send_msg.click(timeout=4000)
                    page.wait_for_timeout(1500)
                    sent_ok = True
                    action_taken = "direct_message"

        if sent_ok:
            _check_and_bump_connect_quota(increment=True)
            comp_slug = re.sub(r"[^a-z0-9]+", "_", job.company.lower()).strip("_") or "linkedin"
            proof_file = settings.generated_dir / f"proof_job_{job.id}_{comp_slug}.png"
            try:
                page.screenshot(path=str(proof_file), full_page=False)
                screenshot_path_str = str(proof_file)
            except Exception:
                pass
    except Exception as exc:
        logger.warning("LinkedIn Connect/DM error for %s: %s", profile_url, exc)

    app_rec = None
    if sent_ok:
        app_rec = mark_job_applied(
            session,
            job_id=job.id,  # type: ignore[arg-type]
            method=ApplicationMethod.REFERRAL,
            resume_id=resume.id,
            notes=f"LinkedIn private {action_taken} to {profile_url} | Sent: True | Resume: {Path(resume.file_path_pdf).name}",
        )
    elif action_taken == "already_pending":
        job.status = JobStatus.SKIPPED
        session.add(job)
        session.commit()

    return {
        "application_id": app_rec.id if app_rec else None,
        "job_id": job.id,
        "company": job.company,
        "title": job.title,
        "profile_url": profile_url,
        "status": app_rec.status.value if app_rec else "PREPARED",
        "browser_submitted": sent_ok,
        "resume_used": resume.file_path_pdf,
        "proof_screenshot": screenshot_path_str,
    }

