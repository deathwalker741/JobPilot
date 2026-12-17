import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 1. Fix Phone Number
    # Country code dropdown
    c_btn = pg.locator("button:has-text('Country Phone Code'), [data-automation-id='phone-device-country-code-prompt']").first
    if c_btn.count() == 0:
        c_btn = pg.locator("#phoneNumber--countryPhoneCode").first
        
    print("Clicking Country Phone Code...")
    c_btn.click()
    pg.wait_for_timeout(500)
    pg.keyboard.type("India")
    pg.wait_for_timeout(500)
    pg.keyboard.press("Enter")
    print("[✓] Selected India (+91)")
    
    # Phone number text box: just 10 digits
    p_box = pg.locator("#phoneNumber--phoneNumber").first
    p_box.click()
    p_box.fill("")
    p_box.fill("9876543210")
    print("[✓] Filled phone number: 9876543210")
    
    pg.wait_for_timeout(1000)

    # 2. Fix How Did You Hear About Us?
    src_inp = pg.locator("#source--source").first
    print("Clicking Source dropdown...")
    src_inp.click()
    pg.wait_for_timeout(500)
    src_inp.fill("LinkedIn")
    pg.wait_for_timeout(1000)
    
    # Click the option matching LinkedIn or press down arrow + enter
    opt = pg.locator("[role='option']:has-text('LinkedIn')").first
    if opt.count() > 0:
        opt.click()
        print("[✓] Clicked LinkedIn option")
    else:
        pg.keyboard.press("ArrowDown")
        pg.wait_for_timeout(300)
        pg.keyboard.press("Enter")
        print("[✓] Pressed Down + Enter")

    pg.wait_for_timeout(1000)

    # 3. Check errors
    errs = pg.eval_on_selector_all(".css-1lxwves", "els => els.map(e => e.innerText)")
    print("Errors now:", errs)

    # 4. Click Save and Continue
    save_btn = pg.locator("[data-automation-id='pageFooterNextButton']").first
    print("Clicking Save and Continue...")
    save_btn.click(force=True)
    pg.wait_for_timeout(5000)

    print("Current page steps:\n", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()])

