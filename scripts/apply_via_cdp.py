import sys
sys.stdout.reconfigure(encoding="utf-8")
import os
import re
import time
import urllib.request
import json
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

LEVER_JOBS = [
    {
        "company": "Hevo Technologies",
        "title": "Strategy & Ops (Founder's Office)",
        "url": "https://jobs.lever.co/hevodata/8d0ee4a7-1ecb-4129-af6b-14abc69b84e5/apply"
    },
    {
        "company": "Dozee",
        "title": "Founders Office - Program Manager",
        "url": "https://jobs.lever.co/dozee/d346a57a-d4e4-4eeb-8bac-84c8a2b4c876/apply"
    }
]

def check_cdp_available() -> bool:
    try:
        req = urllib.request.urlopen(f"{CDP_URL}/json/version", timeout=2)
        data = json.loads(req.read().decode())
        print(f"[✓] Connected to JobPilot Chrome: {data.get('Browser', 'Chrome')}")
        return True
    except Exception:
        return False

def fill_lever_form(page, company):
    print(f"  [+] Filling form fields for {company}...", flush=True)
    # Upload Resume
    file_inp = page.locator("input[type='file']").first
    if file_inp.count() > 0 and PDF_PATH.exists():
        file_inp.set_input_files(str(PDF_PATH))
        print("    • Uploaded tailored Resume PDF.", flush=True)
        page.wait_for_timeout(2000)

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

def has_captcha(page) -> bool:
    for f in page.frames:
        url = (f.url or "").lower()
        if any(k in url for k in ("arkoselabs", "funcaptcha", "client-api.arkoselabs")):
            return True
    return page.locator("iframe[src*='arkoselabs'], iframe[src*='funcaptcha']").count() > 0

def is_submitted_check(page) -> bool:
    cur_url = (page.url or "").lower()
    body_txt = (page.locator("body").inner_text() or "").lower()
    return any(k in cur_url for k in ("thanks", "confirmation", "applied")) or \
           any(k in body_txt for k in ("application submitted", "thank you for applying", "we have received your application"))

def apply_job(page, job_info, engine):
    company = job_info["company"]
    title = job_info["title"]
    url = job_info["url"]

    print(f"\n{'='*70}", flush=True)
    print(f"  TARGET: {company} - {title}", flush=True)
    print(f"  URL: {url}", flush=True)
    print(f"{'='*70}", flush=True)

    page.goto(url, wait_until="domcontentloaded")
    page.bring_to_front()
    page.wait_for_timeout(2500)

    fill_lever_form(page, company)
    page.wait_for_timeout(1000)

    sub_btn = page.locator("button#btn-submit, button[type='submit']:has-text('Submit application')").first
    if sub_btn.count() > 0 and sub_btn.is_visible():
        sub_btn.scroll_into_view_if_needed()
        page.wait_for_timeout(500)
        sub_btn.click()
        page.wait_for_timeout(2000)

    # Check if submitted immediately or needs captcha
    if is_submitted_check(page):
        print(f"  [✓] Instant submission confirmed for {company}!", flush=True)
        is_success = True
    else:
        print("\n  ================================================================")
        print("  ⚠️  ATTENTION: Shape Puzzle / Captcha detected on your screen!")
        print("  Please solve the 2-second puzzle in your open Chrome window.")
        print("  ================================================================\n", flush=True)
        
        # Audio alert to notify user
        try:
            for _ in range(3):
                winsound.Beep(1000, 300)
                time.sleep(0.1)
        except Exception:
            pass

        # Wait for user to complete the puzzle (up to 300s)
        is_success = False
        start_wait = time.time()
        while time.time() - start_wait < 300:
            page.wait_for_timeout(1500)
            if is_submitted_check(page):
                is_success = True
                print(f"  [✓] Human verification completed! {company} successfully submitted!", flush=True)
                break

    slug = re.sub(r"[^a-z0-9]+", "_", company.lower()).strip("_")
    shot_path = f"data/generated/proof_cdp_lever_{slug}.png"
    page.screenshot(path=shot_path)
    print(f"  Proof screenshot captured: {shot_path}", flush=True)

    # Record in DB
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

    return is_success

def main():
    if not check_cdp_available():
        print("\n" + "!" * 70)
        print("❌ ERROR: JobPilot Chrome is not currently running with remote debugging port 9222.")
        print("\n👉 ACTION REQUIRED:")
        print("   Double-click the file 'Launch_JobPilot_Chrome.bat' on your Desktop.")
        print("   A real Chrome window will open on your screen.")
        print("   Then re-run this script.")
        print("!" * 70 + "\n")
        sys.exit(1)

    engine = get_engine()

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(CDP_URL)
        context = browser.contexts[0] if browser.contexts else browser.new_context()

        for job in LEVER_JOBS:
            try:
                page = context.new_page()
                apply_job(page, job, engine)
            except Exception as e:
                print(f"  [!] Error handling {job['company']}: {e}", flush=True)

        print("\nAll target Lever jobs processed successfully!", flush=True)
        # Note: Do NOT close context or browser so user keeps their window open!

if __name__ == "__main__":
    main()

