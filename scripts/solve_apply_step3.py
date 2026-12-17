import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    txt = pg.inner_text("body")
    lines = [l.strip() for l in txt.split("\n") if l.strip()]
    print("Step 3 Questions excerpt:")
    for line in lines[15:40]:
        print(" ", line)
        
    # Find all dropdowns / buttons with 'Select One'
    selects = pg.locator("button:has-text('Select One'), div:has-text('Select One') button").all()
    print("Select One buttons count:", len(selects))
    
    for i, s_btn in enumerate(selects):
        print(f"Answering question {i+1} with 'No'...")
        s_btn.click(force=True)
        pg.wait_for_timeout(600)
        
        no_opt = pg.locator("[data-automation-id='menuItem']:has-text('No'), [role='option']:has-text('No')").first
        if no_opt.count() > 0:
            no_opt.click(force=True)
            print(f"  [✓] Clicked 'No' for question {i+1}")
        else:
            pg.keyboard.type("No")
            pg.wait_for_timeout(300)
            pg.keyboard.press("Enter")
            print(f"  [✓] Typed 'No' for question {i+1}")
        pg.wait_for_timeout(600)

    # Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue on Step 3...")
    save_btn.click(force=True)
    pg.wait_for_timeout(5000)
    
    print("Steps after save:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()][:3])

