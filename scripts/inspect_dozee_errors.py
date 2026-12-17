import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[1]
    
    # Check required fields
    reqs = pg.eval_on_selector_all("[required]", """els => els.map(e => ({
        name: e.name,
        val: e.value,
        type: e.type,
        checked: e.checked
    }))""")
    for r in reqs:
        print("  Required:", r)
        
    # Check visible errors
    errs = pg.eval_on_selector_all(".error, .error-message, [aria-invalid='true']", "els => els.map(e => e.innerText)")
    print("Errors:", [e for e in errs if e.strip()])

