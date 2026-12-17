import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    cw = pg.locator("#menuItem-7cae0ddd47da1000cd29f587c7b80000, [role='option']:has-text('Corporate Website')").first
    print("Clicking Corporate Website option...")
    cw.click()
    pg.wait_for_timeout(1000)
    
    # Check if sub-items appeared
    sub_opts = pg.locator("[role='option']").all()
    print("Sub options count:", len(sub_opts))
    for s in sub_opts:
        print("  Sub option:", s.inner_text())
    if sub_opts:
        sub_opts[0].click()
        print("[✓] Clicked first sub option")
        pg.wait_for_timeout(1000)
        
    print("Source box value now:", pg.locator("#source--source").input_value())
    
    # Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue...")
    save_btn.click(force=True)
    pg.wait_for_timeout(5000)
    
    print("New Page Steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()])

