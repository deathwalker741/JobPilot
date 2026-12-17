import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # Click Social Media
    sm = pg.locator("[data-automation-id='menuItem']:has-text('Social Media')").first
    print("Clicking Social Media...")
    sm.click()
    pg.wait_for_timeout(1000)
    
    # See what options appear under Social Media
    opts = pg.locator("[data-automation-id='menuItem']").all()
    print("Under Social Media:", [o.inner_text() for o in opts])
    
    # Click LinkedIn if inside
    li = pg.locator("[data-automation-id='menuItem']:has-text('LinkedIn')").first
    if li.count() > 0:
        li.click()
        print("[✓] Selected LinkedIn!")
    elif opts:
        opts[-1].click()
        print("[✓] Selected option!")
        
    pg.wait_for_timeout(1000)
    
    # Check if a pill or value is selected
    pills = pg.locator("[data-automation-id='selectedItem']").all_inner_texts()
    print("Selected pills:", pills)
    
    # Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue...")
    save_btn.click(force=True)
    pg.wait_for_timeout(5000)
    
    print("New Page Steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()])

