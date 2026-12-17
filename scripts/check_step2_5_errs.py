import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    reqs = pg.eval_on_selector_all("[aria-required='true'], [required]", """els => els.map(e => ({
        id: e.id,
        val: e.value,
        name: e.name,
        type: e.type,
        ariaLabel: e.getAttribute('aria-label') || '',
        text: e.innerText || ''
    }))""")
    print("Required fields on Step 2 of 5 count:", len(reqs))
    for r in reqs:
        print("  Req:", r)
        
    btns = pg.locator("button").all_inner_texts()
    print("Buttons on page:", [b.strip() for b in btns if b.strip()])
