import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    # 1. Fill address
    pg.locator("input[data-automation-id='addressSection_addressLine1'], #address--addressLine1").first.fill("Your Neighborhood")
    pg.locator("input[data-automation-id='addressSection_city'], #address--city").first.fill("Bengaluru")
    pg.locator("input[data-automation-id='addressSection_postalCode'], #address--postalCode").first.fill("560001")
    print("[✓] Filled Address, City, Postal Code")
    
    # 2. Previous worker No
    no_lbl = pg.locator("label:has-text('No')").first
    if no_lbl.count() > 0:
        no_lbl.click()
        print("[✓] Clicked No for previous worker")
        
    pg.wait_for_timeout(1000)
    
    # Check values
    print("Address line 1:", pg.locator("#address--addressLine1").input_value())
    print("City:", pg.locator("#address--city").input_value())
    print("Postal code:", pg.locator("#address--postalCode").input_value())

