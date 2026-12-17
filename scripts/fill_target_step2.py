import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 1. Source: LinkedIn
    try:
        src = pg.locator("#source--source").first
        if src.count() > 0:
            src.click()
            src.fill("LinkedIn")
            pg.wait_for_timeout(500)
            pg.keyboard.press("Enter")
    except Exception:
        pass

    # 2. Previous worker: No (click label or div)
    try:
        no_lbl = pg.locator("label[for='wk9d9'], label:has-text('No')").first
        if no_lbl.count() > 0:
            no_lbl.click()
            print("[✓] Clicked Previous Worker: No")
    except Exception:
        pass

    # 3. Address
    try:
        a1 = pg.locator("#address--addressLine1").first
        if a1.count() > 0:
            a1.fill("Your Neighborhood")
            print("[✓] Address line 1: Your Neighborhood")
            
        city = pg.locator("#address--city").first
        if city.count() > 0:
            city.fill("Bengaluru")
            print("[✓] City: Bengaluru")
            
        pc = pg.locator("#address--postalCode").first
        if pc.count() > 0:
            pc.fill("560001")
            print("[✓] Postal code: 560001")
    except Exception as e:
        print(f"Address error: {e}")

    # 4. State
    try:
        state_btn = pg.locator("[data-automation-id='address--subregion'] button, button:has-text('Select One')").first
        if state_btn.count() > 0:
            state_btn.click()
            pg.wait_for_timeout(500)
            ka = pg.locator("[role='option']:has-text('Karnataka')").first
            if ka.count() > 0:
                ka.click()
                print("[✓] State: Karnataka")
    except Exception as e:
        print(f"State error: {e}")

    pg.wait_for_timeout(1000)

    # 5. Save and Continue
    save_btn = pg.locator("button:has-text('Save and Continue'), [data-automation-id='bottom-navigation-next-button']").first
    if save_btn.count() > 0:
        print("Clicking Save and Continue...")
        save_btn.click(force=True)
        pg.wait_for_timeout(5000)

    print("Step 2 completed! Current step header snippet:\n", pg.inner_text("body")[:600])
