import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # Check errors
    errs = pg.locator("[data-automation-id='errorMessage']").all_inner_texts()
    print("Errors on Step 3:", errs)
    
    btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue on Step 3...")
    btn.click(no_wait_after=True)
    pg.wait_for_timeout(4000)
    
    print("Steps now:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()])

