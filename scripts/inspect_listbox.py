import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    # In Workday, the popup items have data-automation-id="menuItem" or role="option"
    opts = pg.eval_on_selector_all("[role='option'], [data-automation-id='menuItem'], li[role='presentation']", """els => els.map(e => ({
        text: e.innerText,
        id: e.id,
        role: e.getAttribute('role'),
        autoid: e.getAttribute('data-automation-id')
    }))""")
    print("Found options count:", len(opts))
    for o in opts[:20]:
        print("  Opt:", o)

