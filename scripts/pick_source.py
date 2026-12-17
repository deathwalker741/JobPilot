import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    src = pg.locator("#source--source").first
    src.click(force=True)
    pg.wait_for_timeout(500)
    
    # Click Corporate Website
    cw = pg.locator("[data-automation-id='menuItem']:has-text('Corporate Website')").first
    if cw.count() > 0:
        cw.click()
        print("[✓] Clicked Corporate Website")
        pg.wait_for_timeout(1000)
        
        # Check if sub-items appeared
        sub = pg.locator("[data-automation-id='menuItem']").first
        if sub.count() > 0:
            sub.click()
            print("[✓] Clicked sub-option")
            pg.wait_for_timeout(1000)

    print("Source input value now:", src.input_value())
    
    # Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue...")
    save_btn.click(force=True)
    pg.wait_for_timeout(5000)
    
    print("Current steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()])
