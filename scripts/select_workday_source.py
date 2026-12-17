import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 1. Check open popup menu items
    menu_items = pg.locator("[data-automation-id='menuItem']").all()
    print("Open menu items count:", len(menu_items))
    if menu_items:
        for m in menu_items[:10]:
            print("  Menu item:", m.inner_text())
        # Click the first or LinkedIn
        li_opt = pg.locator("[data-automation-id='menuItem']:has-text('LinkedIn')").first
        if li_opt.count() > 0:
            li_opt.click()
            print("[✓] Clicked LinkedIn menu item!")
        else:
            menu_items[0].click()
            print("[✓] Clicked first menu item!")
        pg.wait_for_timeout(1000)

    # 2. Country Phone Code
    # In Workday, Country Phone Code is:
    cpc = pg.locator("#phoneNumber--countryPhoneCode").first
    if cpc.count() > 0:
        cpc.click(force=True)
        pg.wait_for_timeout(500)
        # Select India from popup
        india_item = pg.locator("[data-automation-id='menuItem']:has-text('India')").first
        if india_item.count() > 0:
            india_item.click()
            print("[✓] Clicked India phone code!")
        else:
            cpc.fill("India")
            pg.keyboard.press("Enter")
            print("[✓] Typed India")
        pg.wait_for_timeout(1000)

    # 3. Phone Number: 9876543210
    pn = pg.locator("#phoneNumber--phoneNumber").first
    if pn.count() > 0:
        pn.fill("")
        pn.fill("9876543210")
        print("[✓] Filled phone number: 9876543210")
        
    pg.wait_for_timeout(1000)
    
    # 4. Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue...")
    save_btn.click(force=True)
    pg.wait_for_timeout(5000)
    
    print("Current steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()])

