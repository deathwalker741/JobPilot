import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 1. Click the prompt icon on 'How Did You Hear About Us?'
    container = pg.locator("label:has-text('How Did You Hear About Us?')").locator("xpath=..")
    prompt_icon = container.locator("button, [data-automation-id='promptIcon'], svg, [role='button']").last
    prompt_icon.click(force=True)
    pg.wait_for_timeout(1000)
    
    # 2. Click 'Corporate Website'
    cw = pg.locator("[data-automation-id='menuItem']:has-text('Corporate Website')").first
    if cw.count() > 0:
        cw.click(force=True)
        print("[✓] Clicked Corporate Website")
        pg.wait_for_timeout(1000)
        
    # 3. Click 'Target.com/careers' specifically by text
    tc = pg.locator("[data-automation-id='menuItem']:has-text('Target.com/careers')").first
    if tc.count() > 0:
        tc.click(force=True)
        print("[✓] Selected Target.com/careers!")
        pg.wait_for_timeout(1500)
    else:
        print("Target.com/careers not found by selector, checking all items:")
        items = pg.locator("[data-automation-id='menuItem']").all_inner_texts()
        print("Items:", items)
        
    # 4. Check errors
    errs = pg.eval_on_selector_all(".css-1lxwves, [data-automation-id='errorMessage']", "els => els.map(e => e.innerText)")
    print("Errors on page now:", [e.strip() for e in errs if e.strip()])
    
    # 5. Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue...")
    save_btn.click(force=True)
    pg.wait_for_timeout(5000)
    
    print("New Steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()])
    print("New Title:", pg.title())

