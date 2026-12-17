import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 1. Gender dropdown
    gender_btn = pg.locator("text='Please select your gender'").locator("xpath=..").locator("button").first
    if gender_btn.count() == 0:
        gender_btn = pg.locator("button:has-text('Select One')").first
        
    print("Clicking Gender dropdown...")
    gender_btn.click(force=True)
    pg.wait_for_timeout(600)
    
    # Select Male
    male_opt = pg.locator("[data-automation-id='menuItem']:has-text('Male'), [role='option']:has-text('Male')").first
    if male_opt.count() > 0:
        male_opt.click(force=True)
        print("[✓] Selected Gender: Male")
    else:
        pg.keyboard.type("Male")
        pg.wait_for_timeout(300)
        pg.keyboard.press("Enter")
        print("[✓] Typed Male")
    pg.wait_for_timeout(800)

    # 2. Check terms checkbox
    cb = pg.locator("input[type='checkbox']").first
    if cb.count() > 0:
        cb.check(force=True)
        print("[✓] Checked Terms & Conditions agreement checkbox")
        
    pg.wait_for_timeout(1000)

    # 3. Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue on Step 4...")
    pg.eval_on_selector("[data-automation-id='pageFooterNextButton']", "el => el.click()")
    pg.wait_for_timeout(5000)
    
    lines = [l.strip() for l in pg.inner_text('body').split('\n') if l.strip()]
    print("Steps now:\n", [l for l in lines if 'step' in l.lower()][:4])
    print("Header section:\n", lines[8:16])

