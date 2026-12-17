import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    cv_btn = pg.locator("button:has-text('Upload a CV'), a:has-text('Upload a CV'), [role='button']:has-text('Upload a CV')").first
    print("Upload CV button count:", cv_btn.count())
    if cv_btn.count() > 0:
        print("Upload CV HTML:", cv_btn.evaluate("el => el.outerHTML"))
        parent = cv_btn.locator("xpath=..").inner_html()
        print("Parent HTML:\n", parent)

