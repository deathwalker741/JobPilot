import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    # Check errors
    errs = pg.locator("[data-automation-id='errorMessage'], .css-146n0f, [aria-invalid='true']").all_inner_texts()
    print("Errors on Step 2:", [e.strip() for e in errs if e.strip()])
    
    # Check values of inputs
    inputs = pg.eval_on_selector_all("input", """els => els.map(e => ({
        id: e.id,
        val: e.value,
        ariaLabel: e.getAttribute('aria-label') || '',
        name: e.name
    }))""")
    for i in inputs:
        if i['val'] or i['id']:
            print("  ", i)

