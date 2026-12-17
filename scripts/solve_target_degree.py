import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 1. Degree dropdown
    deg_btn = pg.locator("[data-automation-id='education-135--degree'], button:has-text('Degree'), div:has-text('Degree') button").first
    print("Degree btn found:", deg_btn.count())
    if deg_btn.count() > 0:
        deg_btn.click(force=True)
        pg.wait_for_timeout(1000)
        
        # Check options
        opts = pg.locator("[data-automation-id='menuItem'], [role='option']").all_inner_texts()
        print("Degree options count:", len(opts))
        print("Degree options excerpt:", [o.strip() for o in opts if o.strip()][:15])
        
        # Select Master's Degree or MBA
        target_deg = pg.locator("[data-automation-id='menuItem']:has-text('Master'), [role='option']:has-text('Master')").first
        if target_deg.count() > 0:
            target_deg.click(force=True)
            print("[✓] Selected Master's Degree!")
            pg.wait_for_timeout(1000)

    # 2. Add Skills
    skill_box = pg.locator("#skills--skills, input[data-automation-id='skills--skills'], input[placeholder*='Skill']").first
    print("Skill box count:", skill_box.count())
    if skill_box.count() > 0:
        skill_box.click(force=True)
        skill_box.fill("Product Management")
        pg.wait_for_timeout(500)
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(500)
        print("[✓] Added Skill: Product Management")

    pg.wait_for_timeout(1000)

    # 3. Check remaining errors
    errs = pg.locator("text='The field Degree is required'").count()
    print("Degree error still present:", errs > 0)
    
    # 4. Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue on Step 3...")
    save_btn.click(force=True)
    pg.wait_for_timeout(5000)
    
    print("New Page Steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()])

