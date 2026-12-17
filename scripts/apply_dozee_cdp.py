import sys
sys.stdout.reconfigure(encoding="utf-8")
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
import winsound
from sqlmodel import Session, select
from playwright.sync_api import sync_playwright

from app.db import get_engine
from app.models import Application, ApplicationMethod, ApplicationStatus, Job

CDP_URL = "http://127.0.0.1:9222"

CANDIDATE = {
    "full_name": "Your Name",
    "email": "your.email@example.com",
    "phone": "9876543210",
    "current_company": "Your Current Company",
    "current_location": "Bengaluru, Karnataka",
    "linkedin": "https://www.linkedin.com/in/your-linkedin-handle/",
    "current_ctc": "19 LPA",
    "expected_ctc": "25 LPA",
    "notice_period_days": "15",
    "experience_years": "3",
    "hsr_wfo_comfort": "Yes, I am based in Bengaluru and fully comfortable working on-site 5 days a week from Your Neighborhood.",
}

PDF_PATH = Path("data/master/Your_Resume.pdf").resolve()

def fill_lever_form(page, company):
    print(f"  [+] Filling form fields for {company}...", flush=True)
    # Upload Resume
    file_inp = page.locator("input[type='file'], input#resume-upload-input").first
    if file_inp.count() > 0 and PDF_PATH.exists():
        file_inp.set_input_files(str(PDF_PATH))
        print("    • Uploaded tailored Resume PDF.", flush=True)
        page.wait_for_timeout(2500)

    # Standard Fields
    fields_map = [
        ("input[name='name']", CANDIDATE["full_name"]),
        ("input[name='email']", CANDIDATE["email"]),
        ("input[name='phone']", CANDIDATE["phone"]),
        ("input[name='org']", CANDIDATE["current_company"]),
        ("input[name='urls[LinkedIn]']", CANDIDATE["linkedin"]),
    ]
    for sel, val in fields_map:
        el = page.locator(sel).first
        if el.count() > 0 and el.is_visible():
            el.fill("")
            el.fill(val)
            page.wait_for_timeout(150)

    loc_el = page.locator("input#location, input[name='location']").first
    if loc_el.count() > 0 and loc_el.is_visible():
        loc_el.fill(CANDIDATE["current_location"])

    # Custom Questions
    cards = page.locator(".application-question, .custom-question, div[class*='custom-question']").all()
    for c in cards:
        txt = (c.inner_text() or "").lower()
        inp = c.locator("input[type='text'], textarea").first
        if inp.count() > 0 and inp.is_visible():
            if "current" in txt and ("ctc" in txt or "salary" in txt or "compensation" in txt):
                inp.fill(CANDIDATE["current_ctc"])
            elif "expected" in txt and ("ctc" in txt or "salary" in txt or "compensation" in txt):
                inp.fill(CANDIDATE["expected_ctc"])
            elif "notice" in txt:
                inp.fill(CANDIDATE["notice_period_days"])
            elif "hsr" in txt or "office" in txt or "comfortable" in txt:
                inp.fill(CANDIDATE["hsr_wfo_comfort"])
            elif "experience" in txt or "years" in txt:
                inp.fill(CANDIDATE["experience_years"])

        # Radio options
        radios = c.locator("input[type='radio']").all()
        for r in radios:
            lbl = c.locator(f"label[for='{r.get_attribute('id')}'], label:has(input[value='{r.get_attribute('value')}'])").first
            rtxt = (lbl.inner_text() if lbl.count() > 0 else "").lower()
            if any(w in rtxt for w in ("0-15", "15 days", "immediate", "linkedin", "career site")):
                try:
                    r.check(force=True)
                except Exception:
                    pass

    print("    • All candidate form fields filled.", flush=True)

def is_submitted_check(page) -> bool:
    cur_url = (page.url or "").lower()
    body_txt = (page.locator("body").inner_text() or "").lower()
    return any(k in cur_url for k in ("thanks", "confirmation", "applied")) or \
           any(k in body_txt for k in ("application submitted", "thank you for applying", "we have received your application"))

def main():
    engine = get_engine()
    company = "Dozee"
    title = "Founders Office - Program Manager"
    url = "https://jobs.lever.co/dozee/d346a57a-d4e4-4eeb-8bac-84c8a2b4c876/apply"

    print(f"\n{'='*70}", flush=True)
    print(f"  TARGET: {company} - {title}", flush=True)
    print(f"  URL: {url}", flush=True)
    print(f"{'='*70}", flush=True)

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(CDP_URL)
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        page = context.new_page()
        page.bring_to_front()

        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        fill_lever_form(page, company)
        page.wait_for_timeout(1000)

        sub_btn = page.locator("button#btn-submit, button[type='submit']:has-text('Submit application')").first
        if sub_btn.count() > 0 and sub_btn.is_visible():
            sub_btn.scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            sub_btn.click()
            page.wait_for_timeout(2000)

        if is_submitted_check(page):
            print(f"  [✓] Instant submission confirmed for {company}!", flush=True)
            is_success = True
        else:
            print("\n  ================================================================")
            print("  ⚠️  ATTENTION: Shape Puzzle / Captcha detected on your screen!")
            print("  Please solve the 2-second puzzle in your open Chrome window.")
            print("  ================================================================\n", flush=True)
            
            try:
                for _ in range(3):
                    winsound.Beep(1000, 300)
                    time.sleep(0.1)
            except Exception:
                pass

            is_success = False
            start_wait = time.time()
            while time.time() - start_wait < 300:
                page.wait_for_timeout(1500)
                if is_submitted_check(page):
                    is_success = True
                    print(f"  [✓] Verification completed! {company} successfully submitted!", flush=True)
                    break

        slug = re.sub(r"[^a-z0-9]+", "_", company.lower()).strip("_")
        shot_path = f"data/generated/proof_cdp_lever_{slug}.png"
        page.screenshot(path=shot_path)
        print(f"  Proof screenshot captured: {shot_path}", flush=True)

        with Session(engine) as session:
            j = session.exec(select(Job).where(Job.company.ilike(f"%{company[:5]}%"))).first()
            now_utc = datetime.now(timezone.utc)
            if j:
                app = session.exec(select(Application).where(Application.job_id == j.id)).first()
                if not app:
                    app = Application(
                        job_id=j.id,
                        status=ApplicationStatus.APPLIED if is_success else ApplicationStatus.PREPARED,
                        method=ApplicationMethod.PORTAL,
                        applied_at=now_utc if is_success else None,
                        notes=f"CDP Lever Apply ({company}) | Status: {'Submitted' if is_success else 'Pending manual solve'} | Proof: {shot_path}"
                    )
                else:
                    app.status = ApplicationStatus.APPLIED if is_success else ApplicationStatus.PREPARED
                    if is_success:
                        app.applied_at = now_utc
                    app.notes = f"CDP Lever Apply ({company}) | Status: {'Submitted' if is_success else 'Pending manual solve'} | Proof: {shot_path}"
                session.add(app)
                session.commit()
                print(f"  [✓] Application recorded in local SQLite database.", flush=True)

if __name__ == "__main__":
    main()

