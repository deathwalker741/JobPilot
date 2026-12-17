import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # Click using force=True on the button or the overlay
    btn = pg.locator("[data-automation-id='createAccountSubmitButton'], div[aria-label='Create Account']").first
    print("Clicking Create Account with force=True...")
    btn.click(force=True)
    pg.wait_for_timeout(4000)
    
    print("Current URL:", pg.url)
    print("Page Title:", pg.title())
    body = pg.inner_text("body")[:600]
    print("Body snippet:\n", body)
