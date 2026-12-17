import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 1. Find all required fields
    reqs = pg.eval_on_selector_all("[aria-required='true'], [required]", """els => els.map(e => ({
        id: e.id,
        name: e.name,
        type: e.type,
        val: e.value,
        ariaLabel: e.getAttribute('aria-label') || '',
        text: e.innerText || ''
    }))""")
    print("Required elements on Step 2:")
    for r in reqs:
        print("  ", r)
        
    # 2. Check visible errors
    errs = pg.eval_on_selector_all("[data-automation-id='errorMessage'], [aria-invalid='true'], .css-146n0f", "els => els.map(e => e.innerText)")
    print("Errors on Step 2:", [e.strip() for e in errs if e.strip()])
    
    # 3. Print all buttons
    btns = pg.eval_on_selector_all("button", "els => els.map(e => ({ text: e.innerText, ariaLabel: e.getAttribute('aria-label'), id: e.id, autoid: e.getAttribute('data-automation-id') }))")
    for btn in btns:
        if any(k in (btn['text'] or '').lower() for k in ['save', 'continue', 'select', 'state', 'worker']):
            print("  Btn:", btn)

