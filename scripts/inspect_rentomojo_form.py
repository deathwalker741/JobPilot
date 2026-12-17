import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[0]
    print("Page Title:", pg.title())
    print("Page URL:", pg.url)
    
    inputs = pg.eval_on_selector_all("input, select, textarea", """els => els.map(e => ({
        id: e.id || '',
        name: e.name || '',
        type: e.type || '',
        placeholder: e.placeholder || '',
        label: (e.closest('.form-group') || e.parentElement)?.innerText || ''
    }))""")
    for inp in inputs:
        print("Field:", inp)

