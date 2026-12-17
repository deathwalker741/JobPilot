import sys
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
from playwright.sync_api import sync_playwright

PAYU_URL = "https://careers.payu.in/PayU/job/Bengaluru-Product-Strategy-&-Operations/54147780/"
PAYU_RESUME = Path("data/generated/Your_Tailored_Resume.pdf").resolve()

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    ctx = b.contexts[0]
    
    # Open new tab for PayU
    page = ctx.new_page()
    page.bring_to_front()
    print("Navigating to PayU Careers...")
    page.goto(PAYU_URL, wait_until="domcontentloaded")
    page.wait_for_timeout(4000)
    
    print("Page Title:", page.title())
    print("Page URL:", page.url)
    
    # Look for Apply Now button
    apply_btn = page.locator("a:has-text('Apply Now'), button:has-text('Apply Now'), .btn-apply, a:has-text('Apply')").first
    print("Apply button count:", apply_btn.count())
    if apply_btn.count() > 0:
        print("Apply button text:", apply_btn.inner_text())
        apply_btn.click()
        page.wait_for_timeout(3500)
        
    print("After Apply click URL:", page.url)
    print("After Apply click Title:", page.title())
    lines = [l.strip() for l in page.inner_text("body").split("\n") if l.strip()]
    print("Top page lines:\n", lines[:20])

