import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    # Check all required fields on /apply step 1
    reqs = pg.eval_on_selector_all("[aria-required='true'], [required]", """els => els.map(e => ({
        id: e.id,
        name: e.name,
        type: e.type,
        val: e.value,
        ariaLabel: e.getAttribute('aria-label') || '',
        text: (e.closest('.css-146n0f') || e.parentElement)?.innerText || ''
    }))""")
    print("Required fields on /apply Step 1:")
    for r in reqs:
        print("  ", r)
        
    errs = pg.eval_on_selector_all(".css-1lxwves, [data-automation-id='errorMessage']", "els => els.map(e => e.innerText)")
    print("Errors:", [e.strip() for e in errs if e.strip()])

