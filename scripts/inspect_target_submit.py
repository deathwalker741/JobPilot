import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    print("Page Title:", pg.title())
    lines = [l.strip() for l in pg.inner_text("body").split("\n") if l.strip()]
    print("Step 5 Header:", lines[10:25])
    
    # Check submit button
    sub_btn = pg.locator("button:has-text('Submit'), [data-automation-id='pageFooterNextButton']").first
    print("Submit button text:", sub_btn.inner_text() if sub_btn.count() > 0 else "None")
    print("Submit button enabled:", sub_btn.is_enabled())

