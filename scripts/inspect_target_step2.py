import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    pg.wait_for_timeout(3000)
    
    print("Page Title:", pg.title())
    print("Page URL:", pg.url)
    
    # Check fields
    inputs = pg.eval_on_selector_all("input", """els => els.map(e => ({
        id: e.id,
        name: e.name,
        type: e.type,
        val: e.value,
        ariaLabel: e.getAttribute('aria-label') || '',
        placeholder: e.placeholder || ''
    }))""")
    for inp in inputs:
        if inp['val'] or inp['type'] in ('text', 'tel', 'email'):
            print("  Input:", inp)
            
    # Check selects / buttons
    buttons = pg.locator("button, [role='button']").all_inner_texts()
    print("Buttons/selects:", [b.strip() for b in buttons if b.strip()][:15])

