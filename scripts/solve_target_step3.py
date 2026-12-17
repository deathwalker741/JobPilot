import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 1. Fix company name for internship
    comp_inp = pg.locator("#workExperience-128--companyName").first
    if comp_inp.count() > 0:
        comp_inp.fill("")
        comp_inp.fill("PriorEmployer")
        print("[✓] Updated internship company: PriorEmployer")
        
    # 2. Add skills if needed
    skill_inp = pg.locator("#skills--skills").first
    if skill_inp.count() > 0:
        for sk in ["Product Management", "Data Analysis", "Strategy"]:
            try:
                skill_inp.click()
                skill_inp.fill(sk)
                pg.wait_for_timeout(400)
                pg.keyboard.press("Enter")
                pg.wait_for_timeout(400)
            except Exception:
                pass
        print("[✓] Entered Skills: Product Management, Data Analysis, Strategy")

    pg.wait_for_timeout(1000)

    # 3. Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue on Step 3...")
    save_btn.click(force=True)
    pg.wait_for_timeout(5000)

    print("Current Page Steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()])
    print("Page Title:", pg.title())

