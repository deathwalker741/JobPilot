import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Found next button:", btn.count())
    print("Button text:", btn.inner_text())
    
    # Scroll to it
    btn.scroll_into_view_if_needed()
    pg.wait_for_timeout(500)
    
    # Click it
    btn.click()
    print("Clicked next button.")
    pg.wait_for_timeout(4000)
    
    print("Current URL:", pg.url)
    lines = [l.strip() for l in pg.inner_text('body').split('\n') if l.strip()]
    print("Steps now:\n", [l for l in lines if 'step' in l.lower()][:4])
    print("Top section text:\n", lines[8:15])

