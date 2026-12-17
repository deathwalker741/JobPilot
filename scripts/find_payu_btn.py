import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    btns = pg.eval_on_selector_all("button, input[type='submit'], [role='button'], a", """els => els.map(e => ({
        text: (e.innerText || e.value || '').trim(),
        id: e.id,
        name: e.name,
        cls: e.className
    }))""")
    for btn in btns:
        if any(k in btn['text'].lower() for k in ['create', 'account', 'register']):
            print("  Btn:", btn)

