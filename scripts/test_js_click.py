import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    print("Clicking via JS evaluate...")
    pg.eval_on_selector("[data-automation-id='pageFooterNextButton']", "el => el.click()")
    pg.wait_for_timeout(3000)
    
    lines = [l.strip() for l in pg.inner_text('body').split('\n') if l.strip()]
    print("Steps now:\n", [l for l in lines if 'step' in l.lower()][:4])
    print("Header section:\n", lines[8:16])

