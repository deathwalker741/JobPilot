import sys
sys.stdout.reconfigure(encoding="utf-8")
import re
import time
from pathlib import Path
from playwright.sync_api import sync_playwright
from sqlmodel import Session, select
from app.db import get_engine
from app.models import Application, ApplicationMethod, ApplicationStatus, Job, Resume
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir
from app.config import settings

CANDIDATE = {
    "first_name": "FirstName",
    "last_name": "LastName",
    "full_name": "Your Name",
    "email": "your.email@example.com",
    "phone": "9876543210",
    "current_company": "Your Current Company",
    "current_title": "Associate Consultant",
    "current_location": "Bengaluru, Karnataka",
    "preferred_location": "Bengaluru",
    "linkedin": "https://www.linkedin.com/in/your-linkedin-handle/",
    "current_ctc": "19 LPA",
    "current_ctc_num": "1950000",
    "expected_ctc": "25 LPA",
    "expected_ctc_num": "2500000",
    "notice_period_days": "15",
    "notice_period_text": "Serving Notice Period / Immediate (15 Days)",
    "experience_years": "3",
    "education": "MBA, Your University",
    "gender": "Male",
    "marital_status": "Unmarried",
    "skills": "Management Consulting, Strategy & Operations, Founder's Office, Commercial Due Diligence, Market Sizing, Pricing & Profitability Modeling, Python, SQL, Power BI",
    "hsr_wfo_comfort": "Yes, I am based in Bengaluru and fully comfortable working on-site 5 days a week from Your Neighborhood.",
    "heard_from": "LinkedIn",
}

PDF_PATH = Path("data/master/Your_Resume.pdf").resolve()

def apply_lever(page, url, company, title):
    print(f"\n--- Applying on Lever: {company} ({title}) ---")
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(3000)
    
    # If on job description page, click Apply
    apply_btn = page.locator("a:has-text('Apply for this job'), a.postings-btn, button:has-text('Apply')").first
    if apply_btn.count() > 0 and apply_btn.is_visible():
        apply_btn.click()
        page.wait_for_timeout(3500)
        
    print(f"Current form URL: {page.url}")
    
    # 1. Upload Resume
    file_inp = page.locator("input[type='file']").first
    if file_inp.count() > 0 and PDF_PATH.exists():
        file_inp.set_input_files(str(PDF_PATH))
        print("  Uploaded resume PDF.")
        page.wait_for_timeout(3000)
        
    # 2. Standard Lever fields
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
            page.wait_for_timeout(300)

    # Location
    loc_el = page.locator("input#location, input[name='location'], input[placeholder*='location']").first
    if loc_el.count() > 0 and loc_el.is_visible():
        loc_el.fill(CANDIDATE["current_location"])
        page.wait_for_timeout(300)

    # 3. Custom Questions on Lever (cards / textareas / inputs)
    cards = page.locator(".application-question, .custom-question, div[class*='custom-question']").all()
    print(f"  Found {len(cards)} custom question containers on Lever.")
    for c in cards:
        txt = (c.inner_text() or "").lower()
        inp = c.locator("input[type='text'], textarea").first
        if inp.count() > 0 and inp.is_visible():
            if "current" in txt and ("ctc" in txt or "salary" in txt or "compensation" in txt):
                inp.fill(CANDIDATE["current_ctc"])
                print("    Filled Current CTC: 19 LPA")
            elif "expected" in txt and ("ctc" in txt or "salary" in txt or "compensation" in txt):
                inp.fill(CANDIDATE["expected_ctc"])
                print("    Filled Expected CTC: 25 LPA")
            elif "notice" in txt:
                inp.fill(CANDIDATE["notice_period_days"])
                print("    Filled Notice Period: 15")
            elif "hsr" in txt or "office" in txt or "comfortable" in txt:
                inp.fill(CANDIDATE["hsr_wfo_comfort"])
                print("    Filled HSR WFO answer.")
            elif "experience" in txt or "years" in txt:
                inp.fill(CANDIDATE["experience_years"])
                print("    Filled Experience: 3")

        # Radio options
        radios = c.locator("input[type='radio']").all()
        for r in radios:
            lbl = c.locator(f"label[for='{r.get_attribute('id')}'], label:has(input[value='{r.get_attribute('value')}'])").first
            rtxt = (lbl.inner_text() if lbl.count() > 0 else "").lower()
            if any(w in rtxt for w in ("0-15", "15 days", "immediate", "linkedin", "career site")):
                try:
                    r.check(force=True)
                    print(f"    Checked radio: {rtxt.strip()[:30]}")
                except Exception:
                    pass

    page.wait_for_timeout(1000)
    slug = re.sub(r"[^a-z0-9]+", "_", company.lower()).strip("_")
    pre_shot = f"data/generated/pre_submit_lever_{slug}.png"
    page.screenshot(path=pre_shot)
    print(f"  Pre-submit screenshot: {pre_shot}")
    
    # 4. Click Submit
    submit_btn = page.locator("button#btn-submit, button[type='submit']:has-text('Submit'), button:has-text('Submit application')").first
    if submit_btn.count() > 0 and submit_btn.is_visible():
        print("  Clicking Submit Application button...")
        submit_btn.click()
        page.wait_for_timeout(6000)
        
        post_shot = f"data/generated/proof_ext_lever_{slug}.png"
        page.screenshot(path=post_shot)
        print(f"  Captured final proof: {post_shot}")
        
        cur_url = page.url.lower()
        cur_text = page.locator("body").inner_text().lower()
        is_submitted = "thanks" in cur_url or "confirmation" in cur_url or "thank you" in cur_text or "received" in cur_text
        print(f"  Lever submission confirmed: {is_submitted}")
        return is_submitted, post_shot
    else:
        print("  Submit button not found or not visible!")
        return False, pre_shot

def apply_keka(page, url, company, title):
    print(f"\n--- Applying on Keka: {company} ({title}) ---")
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(3000)
    
    # If on job details, click apply
    apply_btn = page.locator("button:has-text('Apply for this job'), a:has-text('Apply for this job'), button:has-text('Apply')").first
    if apply_btn.count() > 0 and apply_btn.is_visible():
        apply_btn.click()
        page.wait_for_timeout(3500)
        
    print(f"Current form URL: {page.url}")
    
    # Upload Resume
    file_inp = page.locator("input[type='file']").first
    if file_inp.count() > 0 and PDF_PATH.exists():
        file_inp.set_input_files(str(PDF_PATH))
        print("  Uploaded resume PDF to Keka.")
        page.wait_for_timeout(3500)
        
    # Keka Inputs
    fields = [
        ("input[name='firstName'], input[formcontrolname='firstName'], input#firstName", CANDIDATE["first_name"]),
        ("input[name='lastName'], input[formcontrolname='lastName'], input#lastName", CANDIDATE["last_name"]),
        ("input[name='email'], input[formcontrolname='email'], input#email", CANDIDATE["email"]),
        ("input[name='mobilePhone'], input[formcontrolname='mobilePhone'], input#mobilePhone", CANDIDATE["phone"]),
        ("input[name='currentLocation'], input[formcontrolname='currentLocation']", CANDIDATE["current_location"]),
        ("input[name='preferedLocation'], input[formcontrolname='preferedLocation'], input[name='preferredLocation']", CANDIDATE["preferred_location"]),
        ("input[name='currentSalary'], input[formcontrolname='currentSalary']", CANDIDATE["current_ctc_num"]),
        ("input[name='expectedSalary'], input[formcontrolname='expectedSalary']", CANDIDATE["expected_ctc_num"]),
        ("input[name='availableToJoin'], input[formcontrolname='availableToJoin']", CANDIDATE["notice_period_days"]),
        ("input[name='experience'], input[formcontrolname='experience']", CANDIDATE["experience_years"]),
        ("input[name='educationInfo'], input[formcontrolname='educationInfo']", CANDIDATE["education"]),
        ("input[name='linkedInId'], input[formcontrolname='linkedInId']", CANDIDATE["linkedin"]),
        ("input[name='skills'], input[formcontrolname='skills']", CANDIDATE["skills"]),
    ]
    for sel, val in fields:
        el = page.locator(sel).first
        if el.count() > 0 and el.is_visible():
            el.fill("")
            el.fill(val)
            page.wait_for_timeout(200)

    # Gender dropdown
    gender_sel = page.locator("select[name='gender'], select[formcontrolname='gender']").first
    if gender_sel.count() > 0 and gender_sel.is_visible():
        try:
            gender_sel.select_option(label="Male")
        except Exception:
            pass

    slug = re.sub(r"[^a-z0-9]+", "_", company.lower()).strip("_")
    pre_shot = f"data/generated/pre_submit_keka_{slug}.png"
    page.screenshot(path=pre_shot)
    print(f"  Pre-submit screenshot: {pre_shot}")
    
    submit_btn = page.locator("button[type='submit']:has-text('Apply'), button:has-text('Submit'), button.btn-primary:has-text('Apply')").first
    if submit_btn.count() > 0 and submit_btn.is_visible():
        print("  Clicking Keka Submit/Apply button...")
        submit_btn.click()
        page.wait_for_timeout(6000)
        
        post_shot = f"data/generated/proof_ext_keka_{slug}.png"
        page.screenshot(path=post_shot)
        print(f"  Captured final proof: {post_shot}")
        cur_text = page.locator("body").inner_text().lower()
        is_submitted = "success" in cur_text or "thank you" in cur_text or "applied" in cur_text or "submitted" in cur_text
        print(f"  Keka submission confirmed: {is_submitted}")
        return is_submitted, post_shot
    else:
        print("  Keka Submit button not found or not visible!")
        return False, pre_shot

def main():
    engine = get_engine()
    p_dir = get_chrome_profile_dir()
    free_chrome_profile_locks(p_dir)
    
    results = []
    
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(p_dir),
            channel="chrome",
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1440, "height": 900},
        )
        page = ctx.new_page()
        page.add_init_script("Object.defineProperty(navigator, 'webdriver', { get: () => undefined });")

        # 1. Hevo Technologies (Lever)
        ok1, shot1 = apply_lever(
            page,
            url="https://jobs.lever.co/hevodata/8d0ee4a7-1ecb-4129-af6b-14abc69b84e5",
            company="Hevo Technologies",
            title="Strategy & Ops (Founder's Office)"
        )
        results.append(("Hevo Technologies", "Strategy & Ops (Founder's Office)", ok1, shot1))
        
        # 2. Dozee (Lever)
        ok2, shot2 = apply_lever(
            page,
            url="https://jobs.lever.co/dozee/d346a57a-d4e4-4eeb-8bac-84c8a2b4c876",
            company="Dozee",
            title="Founders Office - Program Manager"
        )
        results.append(("Dozee", "Founders Office - Program Manager", ok2, shot2))

        # 3. Jodo (Keka)
        ok3, shot3 = apply_keka(
            page,
            url="https://jodo.keka.com/careers/applyjob/163308",
            company="Jodo",
            title="Founder's Office Product & Analytics"
        )
        results.append(("Jodo", "Founder's Office Product & Analytics", ok3, shot3))

        # 4. Smartcoin (Keka)
        ok4, shot4 = apply_keka(
            page,
            url="https://smartcoin.keka.com/careers/applyjob/146578",
            company="Smartcoin (Olyv)",
            title="Product Manager"
        )
        results.append(("Smartcoin (Olyv)", "Product Manager", ok4, shot4))

        ctx.close()

    print("\n" + "="*60)
    print("EXTERNAL PORTAL SUBMISSION SUMMARY:")
    with Session(engine) as session:
        for comp, title, is_ok, shot in results:
            print(f"  • {comp} — {title} | Submitted: {is_ok} | Proof: {shot}")
            # Record in DB
            j = session.exec(select(Job).where(Job.company.ilike(f"%{comp[:6]}%"))).first()
            if j:
                existing_app = session.exec(select(Application).where(Application.job_id == j.id)).first()
                if not existing_app:
                    app = Application(
                        job_id=j.id,
                        status=ApplicationStatus.APPLIED if is_ok else ApplicationStatus.SUBMITTED,
                        method=ApplicationMethod.PORTAL,
                        applied_at=time.strftime('%Y-%m-%d %H:%M:%S'),
                        notes=f"External ATS Apply ({comp}) | Email: {CANDIDATE['email']} | Proof: {shot} | Submitted: {is_ok}"
                    )
                    session.add(app)
                else:
                    existing_app.status = ApplicationStatus.APPLIED if is_ok else existing_app.status
                    existing_app.notes = f"External ATS Apply ({comp}) | Email: {CANDIDATE['email']} | Proof: {shot} | Submitted: {is_ok}"
                    session.add(existing_app)
                session.commit()
    print("="*60)

if __name__ == "__main__":
    main()

