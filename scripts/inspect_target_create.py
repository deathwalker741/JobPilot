import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    inputs = pg.eval_on_selector_all("input", """els => els.map(e => ({
        id: e.id,
        name: e.name,
        type: e.type,
        ariaLabel: e.getAttribute('aria-label') || '',
        placeholder: e.placeholder || ''
    }))""")
    for inp in inputs:
        print("Input:", inp)
        
    buttons = pg.locator("button, [role='button']").all_inner_texts()
    print("Buttons:", [b.strip() for b in buttons if b.strip()])

