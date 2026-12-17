import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = None
    for page in b.contexts[0].pages:
        if "pyjamahr" in page.url.lower() or "rentomojo" in page.url.lower():
            pg = page
            break
            
    if not pg:
        print("Tab not found")
        sys.exit(1)
        
    pg.bring_to_front()
    
    # 1. Click Years dropdown
    yr = pg.locator("#total_work_experience_years").first
    print("Clicking Years input...")
    yr.click()
    pg.wait_for_timeout(500)
    
    # Look for dropdown menu items
    menu_items = pg.locator("div[id*='react-select'], div[class*='option'], div[class*='menu'] div").all_inner_texts()
    print("Menu items count:", len(menu_items))
    print("First 15 menu items:", [m.strip() for m in menu_items if m.strip()][:15])
    
    # Try selecting '3'
    opt3 = pg.locator("div[id*='react-select']:has-text('3'), div[class*='option']:has-text('3')").first
    if opt3.count() > 0:
        opt3.click()
        print("[✓] Selected 3 Years")
    else:
        # Type '3' and press Enter
        yr.fill("3")
        pg.keyboard.press("Enter")
        print("[✓] Typed 3 and Enter")
        
    pg.wait_for_timeout(500)
    
    # 2. Click Months dropdown
    mo = pg.locator("#total_work_experience_months").first
    print("Clicking Months input...")
    mo.click()
    pg.wait_for_timeout(500)
    
    opt0 = pg.locator("div[id*='react-select']:has-text('0'), div[class*='option']:has-text('0')").first
    if opt0.count() > 0:
        opt0.click()
        print("[✓] Selected 0 Months")
    else:
        mo.fill("0")
        pg.keyboard.press("Enter")
        print("[✓] Typed 0 and Enter")
        
    pg.wait_for_timeout(500)
    
    # Check if 'Required' error is gone
    errs = pg.locator("text='Required'").count()
    print(f"Remaining 'Required' labels count: {errs}")
