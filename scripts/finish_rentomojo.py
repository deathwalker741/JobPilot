import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[0]
    
    # Click Yes
    yes_btn = pg.locator("label:has-text('Yes'), span:has-text('Yes')").first
    if yes_btn.count() > 0:
        yes_btn.click()
        print("[✓] Clicked Yes for relocation.")
        
    btn = pg.locator("button[type='submit'], button:has-text('Apply'), button:has-text('Submit')").first
    print("Submit button text:", btn.inner_text() if btn.count() > 0 else "None")

