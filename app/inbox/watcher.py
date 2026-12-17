"""Section 7.5: Inbox tracking — Gmail watcher, LLM/deterministic classifier, automatic
application status updates, notifications, and polite follow-up draft generator.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional

from sqlmodel import Session, select

from app.config import logger
from app.llm import LLMError, llm
from app.llm.prompts import email_classify, followup_draft
from app.llm.prompts.email_classify import EmailClassifySchema
from app.llm.prompts.followup_draft import FollowupDraftSchema
from app.models import (
    Application,
    ApplicationStatus,
    Event,
    Job,
    Message,
    MessageClassification,
    utcnow,
)
from app.resume.profile import MasterProfile, load_profile


CLASSIFICATION_TO_APP_STATUS = {
    MessageClassification.ACKNOWLEDGEMENT: ApplicationStatus.ACKNOWLEDGED,
    MessageClassification.ASSESSMENT: ApplicationStatus.SCREENING,
    MessageClassification.INTERVIEW_REQUEST: ApplicationStatus.INTERVIEW,
    MessageClassification.OFFER: ApplicationStatus.OFFER,
    MessageClassification.REJECTION: ApplicationStatus.REJECTED,
}


def classify_incoming_email(
    sender: str,
    subject: str,
    snippet: str,
    use_llm: bool = False,
) -> EmailClassifySchema:
    """Classify an incoming recruiter/application email and extract dates & links."""
    if use_llm:
        try:
            prompt = email_classify.build_prompt(sender, subject, snippet)
            return llm(
                prompt,
                schema=EmailClassifySchema,
                task="email_classify",
                system_prompt=email_classify.SYSTEM_PROMPT,
            )
        except LLMError:
            pass

    combined = f"{subject} {snippet}".lower()
    links = re.findall(r"https?://[^\s<>\"']+", snippet)
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}(?:\s+\d{1,2}:\d{2}(?:\s*[A-Z]{2,4})?)?", snippet)

    if any(
        w in combined
        for w in (
            "unfortunately",
            "not moving forward",
            "other candidates",
            "regret to inform",
            "will not be proceeding",
        )
    ):
        cls = MessageClassification.REJECTION
    elif any(w in combined for w in ("pleased to offer", "job offer", "offer letter", "compensation package")):
        cls = MessageClassification.OFFER
    elif any(
        w in combined
        for w in (
            "interview",
            "schedule a call",
            "calendly",
            "technical screen",
            "chat with our",
            "connect with you",
            "will connect",
            "connect shortly",
            "shortlisted",
            "discuss further",
            "schedule a discussion",
            "speak with you",
            "quick call",
            "introductory call",
            "hr round",
        )
    ):
        cls = MessageClassification.INTERVIEW_REQUEST
    elif any(
        w in combined
        for w in (
            "hackerrank",
            "codility",
            "take-home",
            "coding assessment",
            "online test",
            "case study",
            "assignment",
            "screening",
        )
    ):
        cls = MessageClassification.ASSESSMENT
    elif any(
        w in combined
        for w in (
            "received your application",
            "thank you for applying",
            "application received",
            "thank you for your application",
            "reviewing your profile",
            "under review",
        )
    ):
        cls = MessageClassification.ACKNOWLEDGEMENT
    elif any(w in combined for w in ("came across your profile", "reaching out", "open to new roles")):
        cls = MessageClassification.RECRUITER_OUTREACH
    else:
        cls = MessageClassification.OTHER

    return EmailClassifySchema(
        classification=cls,
        proposed_dates=dates,
        links=links,
        summary=subject[:120],
    )


def match_email_to_application(
    session: Session,
    sender: str,
    subject: str,
    snippet: str,
) -> Optional[Application]:
    """Match an incoming email to an active Application by recipient email, domain, role title, or company name."""
    apps = list(session.exec(select(Application)).all())
    if not apps:
        return None

    # Sort so submitted applications (not PREPARED) and most recent come first
    apps.sort(
        key=lambda a: (
            0 if a.status == ApplicationStatus.PREPARED else 1,
            a.applied_at.isoformat() if a.applied_at else "",
            a.id or 0,
        ),
        reverse=True,
    )

    haystack = f"{sender} {subject} {snippet}".lower()
    sender_low = sender.lower()
    subject_low = subject.lower()

    best_app: Optional[Application] = None
    best_score = 0

    for app_rec in apps:
        job = session.get(Job, app_rec.job_id)
        if not job:
            continue

        score = 0
        # 1. Exact email / domain match against job.apply_url (e.g. mailto:hr@ofstrideservices.com) or app notes
        apply_url_low = (job.apply_url or "").lower()
        notes_low = (app_rec.notes or "").lower()
        target_email = ""
        if apply_url_low.startswith("mailto:"):
            target_email = apply_url_low.replace("mailto:", "").split("?")[0].strip()
        if not target_email:
            m_em = re.search(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", notes_low)
            if m_em:
                target_email = m_em.group(0)

        if target_email:
            if target_email in sender_low or target_email in haystack:
                score += 100
            elif "@" in target_email:
                domain = target_email.split("@", 1)[1]
                if domain not in ("gmail.com", "yahoo.com", "outlook.com", "hotmail.com") and domain in sender_low:
                    score += 75

        # 2. Exact role title match in subject (e.g. "Program Manager - Strategy & Execution, Candidate Name")
        title_low = (job.title or "").strip().lower()
        if title_low and len(title_low) >= 5 and title_low in subject_low:
            score += 60

        # 3. Full company name or primary company token match
        comp_low = (job.company or "").strip().lower()
        if comp_low == "linkedin" and "linkedin.com" in sender_low and "linkedin" not in subject_low:
            pass
        elif comp_low and len(comp_low) >= 3 and comp_low in haystack:
            score += 50
        else:
            comp_token = comp_low.split()[0] if comp_low else ""
            if comp_token and len(comp_token) >= 3 and comp_token != "linkedin" and comp_token in haystack:
                score += 40

        if score > best_score:
            best_score = score
            best_app = app_rec

    return best_app if best_score >= 40 else None


def process_incoming_emails(
    session: Session,
    raw_messages: List[Dict[str, str]],
    use_llm: bool = False,
    notifier: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> List[Dict[str, Any]]:
    """Process incoming emails (`id`, `from`, `subject`, `snippet`), link to applications,
    update application statuses, store `Message` + `Event` records, and invoke `notifier`.
    """
    processed: List[Dict[str, Any]] = []

    seen_gmail_ids: set[str] = set()
    for msg_data in raw_messages:
        gmail_id = msg_data.get("id") or f"local-{len(processed)}"
        if gmail_id in seen_gmail_ids:
            continue
        seen_gmail_ids.add(gmail_id)
        existing = session.exec(
            select(Message).where(Message.gmail_message_id == gmail_id)
        ).first()
        if existing:
            continue

        sender = msg_data.get("from", "")
        subject = msg_data.get("subject", "")
        snippet = msg_data.get("snippet", "")

        classified = classify_incoming_email(sender, subject, snippet, use_llm=use_llm)
        matched_app = match_email_to_application(session, sender, subject, snippet)
        app_id = matched_app.id if matched_app else None

        # If an email directly matches an application and wasn't classified into a specific status transition,
        # treat it as at least an ACKNOWLEDGEMENT so the application moves out of APPLIED.
        if matched_app and classified.classification in (
            MessageClassification.OTHER,
            MessageClassification.RECRUITER_OUTREACH,
        ):
            classified.classification = MessageClassification.ACKNOWLEDGEMENT

        msg_rec = Message(
            application_id=app_id,
            direction="inbound",
            sender=sender,
            subject=subject,
            snippet=snippet,
            classification=classified.classification,
            gmail_message_id=gmail_id,
        )
        session.add(msg_rec)

        new_status = CLASSIFICATION_TO_APP_STATUS.get(classified.classification)
        if matched_app and new_status:
            old_status = matched_app.status
            matched_app.status = new_status
            reply_note = f" | HR Reply ({sender}): {snippet[:140]}"
            if reply_note not in (matched_app.notes or ""):
                matched_app.notes = ((matched_app.notes or "").strip() + reply_note).strip(" |")
            session.add(matched_app)
            session.add(
                Event(
                    application_id=matched_app.id,  # type: ignore[arg-type]
                    type="inbox_status_update",
                    detail=(
                        f"Email '{subject}' from '{sender}' classified as {classified.classification.value}; "
                        f"status updated {old_status.value} -> {new_status.value}"
                    ),
                )
            )

        try:
            session.commit()
            session.refresh(msg_rec)
        except Exception as commit_exc:
            session.rollback()
            logger.warning("Skipping duplicate/conflicting Gmail message %s: %s", gmail_id, commit_exc)
            continue

        notification_payload = {
            "message_id": msg_rec.id,
            "application_id": app_id,
            "classification": classified.classification.value,
            "new_status": new_status.value if new_status else None,
            "proposed_dates": classified.proposed_dates,
            "links": classified.links,
            "subject": subject,
            "sender": sender,
            "snippet": snippet,
        }
        if notifier is not None:
            notifier(notification_payload)

        processed.append(notification_payload)
        logger.info("Processed email '%s' -> %s", subject, classified.classification.value)

    return processed


NON_JOB_SENDER_IGNORE = (
    "swiggy",
    "bigbasket",
    "instamart",
    "spotify",
    "littlebox",
    "bse alerts",
    "nse_alerts",
    "cdsl",
    "sbi card",
    "icici",
    "dropbox",
    "udemy",
    "taaft",
    "there's an",
    "business insider",
    "joi-marie",
    "openai",
    "your application was sent to",
    "security code for your application",
)


def scrape_similar_jobs_from_linkedin_applied_emails(
    page: Any,
    session: Session,
    max_emails: int = 25,
) -> List[Any]:
    """Scan Gmail Web for LinkedIn '<FirstName>, your application was sent to <Company>' confirmation
    emails, extract all 'Similar jobs' (/jobs/view/<id>) inside those emails, supervise and filter
    them in Non-AI mode (0 AI credits), and return unapplied JobPosting objects ready to apply.
    """
    from app.models import JobPosting
    from app.pipeline.supervisor import supervise_and_self_train_linkedin_job

    existing_ext_ids: set[str] = set()
    for a in session.exec(select(Application)).all():
        if a.status != ApplicationStatus.PREPARED and (
            "Sent: True" in (a.notes or "")
            or "Submitted: True" in (a.notes or "")
            or "Browser submit clicked: True" in (a.notes or "")
        ):
            j = session.get(Job, a.job_id)
            if j and j.source_id:
                existing_ext_ids.add(j.source_id)

    discovered_cards: Dict[str, str] = {}
    try:
        page.goto("https://mail.google.com/mail/u/0/#inbox", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(4500)

        rows = page.locator("tr.zA:visible")
        row_count = min(rows.count(), 45)
        applied_indices: List[int] = []
        for idx in range(row_count):
            try:
                r_txt = rows.nth(idx).inner_text().strip()
            except Exception:
                continue
            if "your application was sent to" in r_txt.lower():
                applied_indices.append(idx)
                if len(applied_indices) >= max_emails:
                    break

        for idx in applied_indices:
            try:
                page.goto("https://mail.google.com/mail/u/0/#inbox", wait_until="domcontentloaded", timeout=35000)
                page.wait_for_timeout(2800)
                visible_rows = page.locator("tr.zA:visible")
                if idx >= visible_rows.count():
                    continue
                visible_rows.nth(idx).click()
                page.wait_for_timeout(2600)

                # Expand any collapsed message inside the thread
                for exp_sel in ("div.kv", "div.ajR", "span.adx"):
                    for el in page.locator(exp_sel).all():
                        try:
                            if el.is_visible():
                                el.click(timeout=1000)
                        except Exception:
                            pass
                page.wait_for_timeout(600)

                # Extract all Similar Job links ('jymbii' or non-'applied_jobs' /jobs/view/<id>)
                links = page.evaluate(
                    """() => {
                        const out = [];
                        document.querySelectorAll('div.a3s a[href]').forEach(a => {
                            const href = a.getAttribute('href') || '';
                            const text = (a.innerText || '').trim();
                            if (href.includes('linkedin.com') && (href.includes('/jobs/view/') || href.includes('/comm/jobs/view/'))) {
                                if (!href.includes('applied_jobs')) {
                                    out.push({href, text});
                                }
                            }
                        });
                        return out;
                    }"""
                )
                for lk in links:
                    href = lk.get("href") or ""
                    text = lk.get("text") or ""
                    m = re.search(r"/jobs/view/(\d+)", href)
                    if not m:
                        continue
                    jid = m.group(1)
                    if f"li-job-{jid}" in existing_ext_ids:
                        continue
                    # Keep the longest card text for this jid (which contains Title, Company · Location, Easy Apply)
                    if len(text) > len(discovered_cards.get(jid, "")):
                        discovered_cards[jid] = text
            except Exception as exc:
                logger.warning("Failed extracting similar jobs from Gmail row %d: %s", idx, exc)
    except Exception as exc:
        logger.warning("Gmail Similar Jobs scan encountered error: %s", exc)

    results: List[JobPosting] = []
    for jid, card_text in discovered_cards.items():
        lines = [ln.strip() for ln in card_text.splitlines() if ln.strip()]
        title = lines[0] if lines else "Strategy & Operations Manager"
        company = "LinkedIn Hiring Partner"
        loc = "India"
        if len(lines) >= 2:
            comp_loc = lines[1]
            for sep in ("·", "", "•", "-"):
                if sep in comp_loc:
                    parts = [p.strip() for p in comp_loc.split(sep, 1)]
                    if parts[0]:
                        company = parts[0]
                    if len(parts) > 1 and parts[1]:
                        loc = parts[1]
                    break
            else:
                company = comp_loc[:80]

        desc = card_text
        try:
            page.goto(f"https://www.linkedin.com/jobs/view/{jid}/", wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(1800)
            for d_sel in ("div.jobs-description__content", "div#job-details", "article.jobs-description", "main"):
                el = page.locator(d_sel).first
                if el.count() > 0:
                    d_txt = el.inner_text().strip()
                    if len(d_txt) > 80:
                        desc = d_txt[:4500]
                        break
        except Exception:
            pass

        keep_ok, _lessons = supervise_and_self_train_linkedin_job(
            title=title[:140],
            company=company[:120],
            desc_text=f"{loc}\n{desc}",
        )
        if not keep_ok:
            continue

        results.append(
            JobPosting(
                source="linkedin",
                source_id=f"li-job-{jid}",
                url=f"https://www.linkedin.com/jobs/view/{jid}/",
                title=title[:140],
                company=company[:120],
                location=loc[:120],
                remote_type="remote" if "remote" in loc.lower() else "onsite",
                description_text=(
                    f"LinkedIn Similar Job (from Gmail 'Application Sent' confirmation email)\n"
                    f"Role: {title} at {company} ({loc})\n\n{desc}"
                ),
                apply_url=f"https://www.linkedin.com/jobs/view/{jid}/",
            )
        )

    return results


def scrape_gmail_web_replies_with_page(
    page: Any,
    session: Session,
    max_inbox_rows: int = 35,
) -> List[Dict[str, str]]:
    """Scan Gmail Web (`#inbox`) for incoming HR/recruiter replies to submitted applications,
    open matching threads, extract non-self messages, and return normalized dicts for `process_incoming_emails`.
    """
    from app.resume.profile import load_profile
    _prof = load_profile()
    _self_name_low = (_prof.contact.name or "").strip().lower()
    _self_email_low = (_prof.contact.email or "").strip().lower()
    apps = list(session.exec(select(Application)).all())
    app_keywords: List[str] = [_self_name_low] if _self_name_low else []
    for a in apps:
        j = session.get(Job, a.job_id)
        if not j:
            continue
        if j.company and len(j.company.strip()) >= 3:
            app_keywords.append(j.company.strip().lower())
            first_tok = j.company.strip().lower().split()[0]
            if len(first_tok) >= 3:
                app_keywords.append(first_tok)
        if j.title and len(j.title.strip()) >= 5:
            app_keywords.append(j.title.strip().lower())
        if j.apply_url and j.apply_url.lower().startswith("mailto:"):
            em = j.apply_url.lower().replace("mailto:", "").split("?")[0].strip()
            if em:
                app_keywords.append(em)
                if "@" in em:
                    dom = em.split("@", 1)[1]
                    if dom not in ("gmail.com", "yahoo.com", "outlook.com", "hotmail.com"):
                        app_keywords.append(dom)

    raw_messages: List[Dict[str, str]] = []
    try:
        page.goto("https://mail.google.com/mail/u/0/#inbox", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(4500)

        rows = page.locator("tr.zA:visible")
        row_count = min(rows.count(), max_inbox_rows)
        candidate_indices: List[int] = []

        for idx in range(row_count):
            try:
                row_text = rows.nth(idx).inner_text().strip()
            except Exception:
                continue
            row_low = row_text.lower()
            if any(ign in row_low for ign in NON_JOB_SENDER_IGNORE):
                continue

            # Check if it's a thread reply to our outbound application ("me, HR" or ", <candidate name>")
            # or matches any applied company/role/email
            is_outbound_reply = ("me," in row_low or ", me" in row_low) and any(
                kw in row_low for kw in app_keywords
            )
            is_direct_app_match = any(
                kw in row_low for kw in app_keywords if kw != _self_name_low
            ) and any(
                w in row_low
                for w in (
                    "hr",
                    "application",
                    "interview",
                    "shortlist",
                    "connect",
                    "discuss",
                    "role",
                    "manager",
                    "analyst",
                    "consultant",
                    "offer",
                    "thank you for your application",
                    "received your application",
                )
            )
            if is_outbound_reply or is_direct_app_match:
                candidate_indices.append(idx)

        for idx in candidate_indices:
            try:
                page.goto("https://mail.google.com/mail/u/0/#inbox", wait_until="domcontentloaded", timeout=35000)
                page.wait_for_timeout(3000)
                visible_rows = page.locator("tr.zA:visible")
                if idx >= visible_rows.count():
                    continue
                target_row = visible_rows.nth(idx)
                row_preview = target_row.inner_text()
                target_row.click()
                page.wait_for_timeout(3200)

                # Expand collapsed message headers and trimmed quotes inside the thread using real clicks
                for exp_sel in ("div.kv", "div.ajR", "span.adx"):
                    for el in page.locator(exp_sel).all():
                        try:
                            if el.is_visible():
                                el.click(timeout=1500)
                                page.wait_for_timeout(400)
                        except Exception:
                            pass
                page.wait_for_timeout(1000)

                thread_data = page.evaluate(
                    """() => {
                        const subjEl = document.querySelector('h2.hP');
                        const subject = subjEl ? subjEl.innerText.trim() : '';
                        const msgs = [];
                        document.querySelectorAll('div.gs').forEach(gs => {
                            const senderEl = gs.querySelector('span.gD');
                            const senderName = senderEl ? (senderEl.getAttribute('name') || senderEl.innerText || '').trim() : '';
                            const senderEmail = senderEl ? (senderEl.getAttribute('email') || '').trim() : '';
                            const dateEl = gs.querySelector('span.g3');
                            const dateStr = dateEl ? (dateEl.getAttribute('title') || dateEl.innerText || '').trim() : '';
                            const bodyEl = gs.querySelector('div.a3s');
                            let bodyText = bodyEl ? bodyEl.innerText.trim() : gs.innerText.trim();
                            // Strip trailing quoted thread history ("On ..., ... wrote:")
                            const splitIdx = bodyText.search(/\\nOn\\s+.+wrote:/i);
                            if (splitIdx > 0) {
                                bodyText = bodyText.slice(0, splitIdx).trim();
                            }
                            msgs.push({senderName, senderEmail, dateStr, bodyText});
                        });
                        return {subject, msgs};
                    }"""
                )

                subject = thread_data.get("subject") or ""
                for m in thread_data.get("msgs", []):
                    s_email = (m.get("senderEmail") or "").lower()
                    s_name = (m.get("senderName") or "").strip()
                    if not s_email and not s_name:
                        continue
                    if (_self_email_low and _self_email_low in s_email) or (_self_name_low and s_name.lower() == _self_name_low):
                        continue

                    body = (m.get("bodyText") or "").strip()
                    # Clean header prefix if gs.innerText was used as fallback
                    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
                    if len(lines) >= 3 and lines[0].lower() == s_name.lower():
                        lines = lines[2:]
                    clean_body = " ".join(lines).strip()
                    if not clean_body and row_preview:
                        clean_body = " ".join(row_preview.splitlines()).strip()

                    date_slug = re.sub(r"[^a-z0-9]+", "-", (m.get("dateStr") or "today").lower()).strip("-")
                    subj_slug = re.sub(r"[^a-z0-9]+", "-", subject.lower())[:40].strip("-")
                    msg_id = f"gmail-web-{s_email or s_name.lower()}-{date_slug}-{subj_slug}"
                    from_header = f"{s_name} <{s_email}>".strip() if s_email else s_name

                    raw_messages.append(
                        {
                            "id": msg_id,
                            "from": from_header,
                            "subject": subject,
                            "snippet": clean_body[:500],
                        }
                    )
            except Exception as exc:
                logger.warning("Failed inspecting Gmail thread row %d: %s", idx, exc)
    except Exception as exc:
        logger.warning("Gmail Web reply scan encountered error: %s", exc)

    return raw_messages


def sync_gmail_web_replies(
    session: Session,
    page: Any = None,
    headless: bool = True,
) -> List[Dict[str, Any]]:
    """Connect to Gmail Web using `data/chrome_profile` (or an existing Playwright `page`),
    scrape HR/recruiter replies, classify them, update Application statuses, and log to DB.
    """
    from app.config import settings
    from app.models import RunLog
    from app.sources.linkedin import get_chrome_profile_dir

    use_llm = settings.is_ai_enabled()
    raw_messages: List[Dict[str, str]] = []

    if page is not None:
        raw_messages = scrape_gmail_web_replies_with_page(page, session=session)
    else:
        from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]

        profile_dir = get_chrome_profile_dir()
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                channel="chrome",
                headless=headless,
                args=["--disable-blink-features=AutomationControlled"],
            )
            pg = ctx.pages[0] if ctx.pages else ctx.new_page()
            try:
                raw_messages = scrape_gmail_web_replies_with_page(pg, session=session)
            finally:
                ctx.close()

    processed = process_incoming_emails(session, raw_messages, use_llm=use_llm)
    session.add(
        RunLog(
            step="inbox_gmail_sync",
            status="ok",
            counts={"scraped_replies": len(raw_messages), "new_messages_logged": len(processed)},
            finished_at=utcnow(),
        )
    )
    session.commit()
    return processed


def generate_followup_draft_for_application(
    session: Session,
    application_id: int,
    profile: Optional[MasterProfile] = None,
    use_llm: bool = False,
) -> FollowupDraftSchema:
    """Generate a polite follow-up email draft when an application passes `follow_up_at`."""
    active_profile = profile or load_profile()
    app_rec = session.get(Application, application_id)
    if not app_rec:
        raise ValueError(f"Application {application_id} not found")
    job = session.get(Job, app_rec.job_id)
    company = job.company if job else "Hiring Team"
    role = job.title if job else "Software Engineer"
    applied_str = (
        app_rec.applied_at.date().isoformat()
        if app_rec.applied_at
        else utcnow().date().isoformat()
    )
    highlight = f"{len(active_profile.skills)}+ core skills including {', '.join(active_profile.all_skill_names()[:3])}"

    if use_llm:
        try:
            prompt = followup_draft.build_prompt(
                candidate_name=active_profile.contact.name,
                company=company,
                role=role,
                applied_date=applied_str,
                key_highlight=highlight,
            )
            return llm(
                prompt,
                schema=FollowupDraftSchema,
                task="followup_draft",
                system_prompt=followup_draft.SYSTEM_PROMPT,
            )
        except LLMError:
            pass

    return FollowupDraftSchema(
        subject=f"Following up on {role} application — {active_profile.contact.name}",
        body=(
            f"Hi {company} Recruiting Team,\n\n"
            f"I hope your week is going well. I wanted to briefly follow up on my application "
            f"for the {role} position submitted on {applied_str}. I remain very interested in "
            f"the role and would be glad to share any additional details on my background in "
            f"{', '.join(active_profile.all_skill_names()[:4])}.\n\n"
            f"Thank you for your time and consideration.\n\n"
            f"Best regards,\n{active_profile.contact.name}"
        ),
    )

