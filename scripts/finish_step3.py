import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # Click the last 'Select One' button
    s_btn = pg.locator("button:has-text('Select One')").first
    print("Clicking Select One button...")
    s_btn.click(force=True)
    pg.wait_for_timeout(800)
    
    # Select No from popup
    no_opt = pg.locator("[data-automation-id='menuItem']:has-text('No'), [role='option']:has-text('No')").first
    if no_opt.count() > 0:
        no_opt.click(force=True)
        print("[✓] Clicked No!")
    else:
        pg.keyboard.type("No")
        pg.wait_for_timeout(300)
        pg.keyboard.press("Enter")
        print("[✓] Typed No!")
        
    pg.wait_for_timeout(1000)
    
    # Click Save and Continue
    print("Clicking Save and Continue...")
    pg.eval_on_selector("[data-automation-id='pageFooterNextButton']", "el => el.click()")
    pg.wait_for_timeout(5000)
    
    lines = [l.strip() for l in pg.inner_text('body').split('\n') if l.strip()]
    print("Steps now:\n", [l for l in lines if 'step' in l.lower()][:4])
    print("Header section:\n", lines[8:16])

