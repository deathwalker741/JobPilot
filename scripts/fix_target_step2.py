import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 1. Fix First Name to Title Case
    fn = pg.locator("#name--legalName--firstName").first
    fn.click()
    fn.fill("FirstName")
    print("[✓] Fixed First Name: FirstName")
    
    # 2. Fix Last Name to Title Case
    ln = pg.locator("#name--legalName--lastName").first
    ln.click()
    ln.fill("LastName")
    print("[✓] Fixed Last Name: LastName")
    
    # 3. Select No for previous worker (click label)
    no_lbl = pg.locator("label:has-text('No')").first
    if no_lbl.count() > 0:
        no_lbl.click()
        print("[✓] Clicked Previous Worker: No")
        
    pg.wait_for_timeout(1000)
    
    # 4. Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue...")
    save_btn.click()
    pg.wait_for_timeout(5000)
    
    print("Current steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()])

