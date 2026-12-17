import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    print("Page Title:", pg.title())
    print("Steps:", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()][:3])
    
    # Check all questions / labels on Step 4
    txt = pg.inner_text("body")
    lines = [l.strip() for l in txt.split("\n") if l.strip()]
    print("Step 4 questions text:")
    for line in lines[15:45]:
        print(" ", line)
        
    # Check form controls on Step 4
    controls = pg.eval_on_selector_all("input, select, textarea, [role='radiogroup']", """els => els.map(e => ({
        id: e.id,
        name: e.name,
        type: e.type,
        ariaLabel: e.getAttribute('aria-label') || '',
        text: (e.closest('.css-146n0f') || e.parentElement)?.innerText || ''
    }))""")
    print("\nControls count:", len(controls))
    for c in controls:
        print("  Control:", c)

