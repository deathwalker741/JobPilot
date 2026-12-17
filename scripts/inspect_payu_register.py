import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # Accept cookies if banner is present
    accept_btn = pg.locator("button:has-text('Accept All Cookies'), a:has-text('Accept All Cookies')").first
    if accept_btn.count() > 0:
        accept_btn.click()
        print("[✓] Accepted cookies")
        pg.wait_for_timeout(1000)
        
    # Check links
    create_link = pg.locator("a:has-text('Create an account'), button:has-text('Create an account'), a:has-text('Create Account')").first
    print("Create account link count:", create_link.count())
    if create_link.count() > 0:
        print("Create account text:", create_link.inner_text())
        create_link.click()
        pg.wait_for_timeout(3000)
        
    print("Page Title now:", pg.title())
    print("Page URL now:", pg.url)
    
    # Inspect registration fields
    inputs = pg.eval_on_selector_all("input", """els => els.map(e => ({
        id: e.id,
        name: e.name,
        type: e.type,
        placeholder: e.placeholder,
        label: (e.closest('.form-group') || e.parentElement)?.innerText || ''
    }))""")
    print("Inputs count:", len(inputs))
    for inp in inputs:
        print("  Input:", inp)

