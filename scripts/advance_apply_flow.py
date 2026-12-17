import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    print("Page URL:", pg.url)
    
    # Check if there are any errors on Step 1 of /apply
    errs = pg.eval_on_selector_all(".css-1lxwves, [data-automation-id='errorMessage']", "els => els.map(e => e.innerText)")
    print("Errors on Step 1:", [e.strip() for e in errs if e.strip()])
    
    # Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Next button enabled:", save_btn.is_enabled())
    if save_btn.is_enabled():
        print("Clicking Save and Continue on Step 1...")
        save_btn.click(force=True)
        pg.wait_for_timeout(4000)
        
    print("Current step header:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()][:3])

