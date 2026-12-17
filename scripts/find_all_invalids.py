import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    # Check all elements that have error or invalid attributes
    invalids = pg.eval_on_selector_all("*", """els => els.filter(e => {
        let ariaInv = e.getAttribute('aria-invalid');
        let dataErr = e.getAttribute('data-automation-id');
        let cls = e.className || '';
        let style = e.getAttribute('style') || '';
        return ariaInv === 'true' || (dataErr && dataErr.includes('error')) || (typeof cls === 'string' && cls.includes('error'));
    }).map(e => ({ tag: e.tagName, text: e.innerText, ariaLabel: e.getAttribute('aria-label'), id: e.id, cls: e.className }))""")
    print("Invalid/Error elements count:", len(invalids))
    for inv in invalids:
        print("  ", inv)
        
    # Check all fields with * in label
    asterisks = pg.eval_on_selector_all("*", """els => els.filter(e => {
        return e.children.length === 0 && e.innerText && e.innerText.includes('*');
    }).map(e => e.innerText)""")
    print("Required labels with asterisk:\n", asterisks)

