import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    autofill_btn = pg.locator("text='Autofill with Resume'").first
    print("Clicking 'Autofill with Resume'...")
    autofill_btn.click()
    pg.wait_for_timeout(3000)
    
    print("After autofill click URL:", pg.url)
    modal_text = pg.inner_text("body")[:800]
    print("Modal / Screen text:\n", modal_text)
