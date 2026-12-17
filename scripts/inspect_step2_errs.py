import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    errs = pg.eval_on_selector_all("[data-automation-id='errorMessage'], [role='alert'], [aria-invalid='true']", "els => els.map(e => e.innerText)")
    print("Alerts / Errors on Step 2:", [e.strip() for e in errs if e.strip()])
    
    # Check phone device type dropdown
    phone_type = pg.locator("text='Phone Device Type'").locator("xpath=..").inner_text()
    print("Phone device section:", phone_type)
    
    # Check legal name section
    legal = pg.locator("text='Legal Name'").locator("xpath=..").inner_text()
    print("Legal name section:", legal)

