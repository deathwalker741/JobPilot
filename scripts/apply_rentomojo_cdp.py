import sys
sys.stdout.reconfigure(encoding="utf-8")
import os
import re
import time
from pathlib import Path
from sqlmodel import Session, select
from playwright.sync_api import sync_playwright

from app.db import get_engine
from app.models import Application, ApplicationMethod, ApplicationStatus, Job

CDP_URL = "http://127.0.0.1:9222"

TAILORED_RESUME = Path("data/generated/Your_Tailored_Resume.pdf").resolve()
if not TAILORED_RESUME.exists():
    TAILORED_RESUME = Path("data/master/Your_Resume.pdf").resolve()

print(f"Using tailored resume: {TAILORED_RESUME} (Exists: {TAILORED_RESUME.exists()})")

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp(CDP_URL)
    # Find Rentomojo / PyjamaHR tab
    page = None
    for pg in browser.contexts[0].pages:
        if "pyjamahr" in pg.url.lower() or "rentomojo" in pg.url.lower():
            page = pg
            break
            
    if not page:
        print("[-] PyjamaHR / Rentomojo tab not found.")
        sys.exit(1)
        
    page.bring_to_front()
    print(f"[+] Found tab: {page.url} ({page.title()})")

    # 1. Upload Tailored Resume (both inputs if present)
    for sel in ["input#resumeInput", "input#resumeInput2", "input[type='file']"]:
        f_el = page.locator(sel).first
        if f_el.count() > 0:
            try:
                f_el.set_input_files(str(TAILORED_RESUME))
                print(f"  [✓] Set tailored resume on {sel}")
                page.wait_for_timeout(2000)
            except Exception as e:
                print(f"  [!] Upload error on {sel}: {e}")

    # Wait for potential autofill or parsing
    page.wait_for_timeout(3000)

    # 2. Fill First and Last Name
    fn = page.locator("input[placeholder='First Name'], input[name='first_name']").first
    if fn.count() > 0:
        fn.fill("")
        fn.fill("FirstName")
        print("  [✓] Filled First Name: FirstName")

    ln = page.locator("input[placeholder='Last Name'], input[name='last_name']").first
    if ln.count() > 0:
        ln.fill("")
        ln.fill("LastName")
        print("  [✓] Filled Last Name: LastName")

    # 3. Phone Number
    phone_input = page.locator("input[type='tel'], input[placeholder*='Phone']").first
    if phone_input.count() > 0:
        phone_input.fill("")
        phone_input.fill("9876543210")
        print("  [✓] Filled Phone: 9876543210")

    # 4. Email Address
    email_input = page.locator("input[name*='Email'], input[placeholder*='Email']").first
    if email_input.count() > 0:
        email_input.fill("")
        email_input.fill("your.email@example.com")
        print("  [✓] Filled Email: your.email@example.com")

    # 5. Current Location (React Select or text)
    loc_input = page.locator("#react-select-2-input, input[placeholder*='City']").first
    if loc_input.count() > 0 and loc_input.is_visible():
        try:
            loc_input.fill("Bengaluru")
            page.wait_for_timeout(500)
            page.keyboard.press("Enter")
            print("  [✓] Set Location: Bengaluru")
        except Exception as e:
            print(f"  [!] Location error: {e}")

    # 6. Willing to relocate: Yes (Radio)
    yes_radio = page.locator("label:has-text('Yes') input[type='radio'], input[type='radio'][value='yes'], input[type='radio'][value='Yes']").first
    if yes_radio.count() > 0:
        yes_radio.check(force=True)
        print("  [✓] Checked Willing to relocate: Yes")
    else:
        # Click label containing Yes
        yes_lbl = page.locator("label:has-text('Yes')").first
        if yes_lbl.count() > 0:
            yes_lbl.click()
            print("  [✓] Clicked Yes label for relocate")

    # 7. Total years of experience
    exp_yr = page.locator("input#total_work_experience_years").first
    if exp_yr.count() > 0:
        exp_yr.fill("3")
        print("  [✓] Filled Experience Years: 3")
        
    exp_mo = page.locator("input#total_work_experience_months").first
    if exp_mo.count() > 0:
        exp_mo.fill("0")
        print("  [✓] Filled Experience Months: 0")

    # 8. Current and Expected CTC
    c_ctc = page.locator("input[name*='Current_CTC'], input[placeholder='450,000']").first
    if c_ctc.count() > 0:
        c_ctc.fill("19,50,000")
        print("  [✓] Filled Current CTC: 19,50,000 INR")

    e_ctc = page.locator("input[name*='Expected_CTC'], input[placeholder='850,000']").first
    if e_ctc.count() > 0:
        e_ctc.fill("25,00,000")
        print("  [✓] Filled Expected CTC: 25,00,000 INR")

    # Make sure second resume upload box has file if required
    r2 = page.locator("input#resumeInput2").first
    if r2.count() > 0:
        try:
            r2.set_input_files(str(TAILORED_RESUME))
            print("  [✓] Confirmed file attached on resumeInput2")
        except Exception:
            pass

    page.wait_for_timeout(2000)
    print("\n[+] All Rentomojo fields populated with tailored resume on your screen!")

