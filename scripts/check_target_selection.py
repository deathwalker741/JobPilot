import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    pills = pg.eval_on_selector_all("[data-automation-id='selectedItem'], [data-automation-id='promptSelectionLabel'], span[class*='pill']", "els => els.map(e => e.innerText)")
    print("Selected items:", [p.strip() for p in pills if p.strip()])
    
    errs = pg.eval_on_selector_all(".css-1lxwves, [data-automation-id='errorMessage']", "els => els.map(e => e.innerText)")
    print("Errors on page:", [e.strip() for e in errs if e.strip()])
    
    # Check Save and Continue button
    btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Next button enabled:", btn.is_enabled())

