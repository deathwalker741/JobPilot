import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[0]
    
    # Check all elements with text Required or This field is required
    errs = pg.eval_on_selector_all("*", """els => els.filter(e => {
        let t = (e.innerText || '').trim();
        return (t === 'Required' || t.includes('This field is required')) && e.children.length === 0;
    }).map(e => e.innerText)""")
    print("Exact error labels count:", len(errs))
    print("Errors:", errs)

