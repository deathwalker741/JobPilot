import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 1. Click State dropdown
    state_btn = pg.locator("#address--countryRegion").first
    print("Clicking State dropdown...")
    state_btn.click()
    pg.wait_for_timeout(1000)
    
    # 2. Select Karnataka
    ka_opt = pg.locator("[role='option']:has-text('Karnataka'), div:has-text('Karnataka')").last
    print("Karnataka option count:", ka_opt.count())
    if ka_opt.count() > 0:
        ka_opt.click()
        print("[✓] Selected Karnataka!")
        pg.wait_for_timeout(1000)
    else:
        # try typing Karnataka
        pg.keyboard.type("Karnataka")
        pg.wait_for_timeout(500)
        pg.keyboard.press("Enter")
        print("[✓] Typed Karnataka")
        
    pg.wait_for_timeout(1000)
    
    # 3. Check State button text now
    print("State button text now:", state_btn.inner_text())
    
    # 4. Click Save and Continue
    next_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue...")
    next_btn.click()
    pg.wait_for_timeout(5000)
    
    print("New Page Title:", pg.title())
    print("New Steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()])

