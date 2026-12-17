import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 1. Click #education-135--degree
    deg = pg.locator("#education-135--degree").first
    print("Clicking Degree button...")
    deg.click(force=True)
    pg.wait_for_timeout(1000)
    
    # 2. Check options that popped up
    opts = pg.locator("[data-automation-id='menuItem'], [role='option']").all()
    print("Options count:", len(opts))
    for o in opts[:15]:
        print("  Degree option:", o.inner_text())
        
    # Select Master's / Postgraduate
    target_deg = None
    for o in opts:
        txt = o.inner_text().lower()
        if "master" in txt or "post" in txt or "mba" in txt or "graduate" in txt:
            target_deg = o
            break
            
    if target_deg:
        print(f"Clicking: {target_deg.inner_text()}")
        target_deg.click(force=True)
        pg.wait_for_timeout(1000)
    elif opts:
        opts[0].click(force=True)
        pg.wait_for_timeout(1000)
        
    print("Degree button text now:", deg.inner_text())
    
    # 3. Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue on Step 3...")
    save_btn.click(force=True)
    pg.wait_for_timeout(5000)
    
    print("New Page Steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()])

