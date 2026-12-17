import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 3 Select One buttons
    selects = pg.locator("button:has-text('Select One')").all()
    print("Found Select One buttons:", len(selects))
    
    for i in range(len(selects)):
        # Re-query each time
        btn = pg.locator("button:has-text('Select One')").first
        if btn.count() == 0:
            break
        print(f"Clicking Select One #{i+1}...")
        btn.click(force=True)
        pg.wait_for_timeout(600)
        
        # Select No from popup
        no_opt = pg.locator("[data-automation-id='menuItem']:has-text('No'), [role='option']:has-text('No')").first
        if no_opt.count() > 0:
            no_opt.click(force=True)
            print(f"  [✓] Selected No for question {i+1}")
        else:
            pg.keyboard.type("No")
            pg.wait_for_timeout(300)
            pg.keyboard.press("Enter")
            print(f"  [✓] Typed No for question {i+1}")
        pg.wait_for_timeout(600)

    # Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue on Step 3...")
    pg.eval_on_selector("[data-automation-id='pageFooterNextButton']", "el => el.click()")
    pg.wait_for_timeout(4000)
    
    lines = [l.strip() for l in pg.inner_text('body').split('\n') if l.strip()]
    print("Steps now:\n", [l for l in lines if 'step' in l.lower()][:4])
    print("Header section:\n", lines[8:16])

