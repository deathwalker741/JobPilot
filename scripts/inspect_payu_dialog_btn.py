import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    # Check dialog buttons
    d_btns = pg.locator("[role='dialog'] button, .ui-dialog button, div[class*='dialog'] button, [role='dialog'] input[type='button'], [role='dialog'] input[type='submit']").all()
    print("Dialog buttons count:", len(d_btns))
    for db in d_btns:
        print("  Dialog btn:", db.get_attribute("id"), db.inner_text() or db.get_attribute("value"))
        
    # Check all visible buttons on page
    all_btns = pg.eval_on_selector_all("button, input[type='button'], input[type='submit']", """els => els.filter(e => e.offsetParent !== null).map(e => ({
        id: e.id,
        val: e.innerText || e.value,
        cls: e.className
    }))""")
    print("\nAll visible buttons:")
    for b in all_btns:
        print(" ", b)

