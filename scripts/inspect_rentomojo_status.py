import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[0]
    print("Rentomojo current URL:", pg.url)
    errs = pg.eval_on_selector_all(".error, .text-danger, p[class*='error'], .Mui-error", "els => els.map(e => e.innerText)")
    print("Errors on page:", [e.strip() for e in errs if e.strip()])
    
    # Check required fields
    reqs = pg.eval_on_selector_all("[required]", """els => els.map(e => ({
        name: e.name || e.id || e.placeholder,
        val: e.value,
        type: e.type
    }))""")
    for r in reqs:
        print("  Req:", r)

