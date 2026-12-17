import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    print("Page Title:", pg.title())
    
    # 1. Fill registration fields
    pg.locator("#fbclc_userName").fill("your.email@example.com")
    pg.locator("#fbclc_emailConf").fill("your.email@example.com")
    pg.locator("#fbclc_pwd").fill("YOUR_PASSWORD_IN_ENV")
    pg.locator("#fbclc_pwdConf").fill("YOUR_PASSWORD_IN_ENV")
    pg.locator("#fbclc_fName").fill("FirstName")
    pg.locator("#fbclc_lName").fill("LastName")
    print("[✓] Filled all registration fields")
    
    pg.wait_for_timeout(1000)
    
    # 2. Click Create Account button
    ca_btn = pg.locator("#fbclc_createAccountButton").first
    print("Clicking #fbclc_createAccountButton...")
    ca_btn.click()
    pg.wait_for_timeout(5000)
    
    print("After click Title:", pg.title())
    print("After click URL:", pg.url)
    lines = [l.strip() for l in pg.inner_text("body").split("\n") if l.strip()]
    print("Screen snippet:\n", lines[:20])

