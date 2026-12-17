import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 1. Close modal with Escape or Cancel / X button
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(500)
    
    cancel_btn = pg.locator("button:has-text('Cancel'), button[aria-label='Close'], [data-automation-id='closeButton']").first
    if cancel_btn.count() > 0:
        cancel_btn.click(force=True)
        print("[✓] Clicked Cancel / Close on modal")
        pg.wait_for_timeout(1000)

    # 2. Check if modal is gone
    has_modal = "Change Email" in pg.inner_text("body")
    print("Change Email modal still present:", has_modal)

    # 3. Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue...")
    save_btn.click(force=True)
    pg.wait_for_timeout(5000)

    print("Current page steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()][:3])

