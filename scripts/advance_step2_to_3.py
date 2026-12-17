import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # Check errors on Step 2
    errs = pg.eval_on_selector_all(".css-1lxwves, [data-automation-id='errorMessage']", "els => els.map(e => e.innerText)")
    print("Errors on Step 2:", [e.strip() for e in errs if e.strip()])
    
    # Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue on Step 2...")
    save_btn.click(force=True)
    pg.wait_for_timeout(5000)
    
    print("Current page steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()][:3])

