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
    
    # Try typing 'LinkedIn' into the search input and pressing enter
    src.fill("LinkedIn")
    pg.wait_for_timeout(1000)
    
    opts = pg.locator("[data-automation-id='menuItem']").all()
    print("Options for 'LinkedIn':", [o.inner_text() for o in opts])
    if opts:
        opts[0].click()
        print("[✓] Clicked first option for LinkedIn!")
        pg.wait_for_timeout(1000)
    else:
        # Try typing 'Job Boards'
        src.fill("Job Boards")
        pg.wait_for_timeout(1000)
        opts2 = pg.locator("[data-automation-id='menuItem']").all()
        print("Options for 'Job Boards':", [o.inner_text() for o in opts2])
        if opts2:
            opts2[0].click()
            pg.wait_for_timeout(1000)

    # Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue...")
    save_btn.click(force=True)
    pg.wait_for_timeout(5000)
    
    print("New Page Steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()])

