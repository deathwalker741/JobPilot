import sys
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
from playwright.sync_api import sync_playwright

TARGET_RESUME = Path("data/generated/Your_Tailored_Resume.pdf").resolve()
print(f"Target resume: {TARGET_RESUME} (Exists: {TARGET_RESUME.exists()})")

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    file_inp = pg.locator("input[type='file']").first
    print("File input count:", file_inp.count())
    if file_inp.count() > 0:
        file_inp.set_input_files(str(TARGET_RESUME))
        print("[✓] Uploaded Target tailored resume PDF!")
        pg.wait_for_timeout(3000)
        
    # Check if filename appears
    txt = pg.inner_text("body")[:600]
    print("Screen text:\n", txt)
    
    # Click Continue button
    cont_btn = pg.locator("button:has-text('Continue'), [data-automation-id='bottom-navigation-next-button']").first
    if cont_btn.count() > 0:
        print("Clicking Continue...")
        cont_btn.click(force=True)
        pg.wait_for_timeout(4000)
        
    print("New URL:", pg.url)
    print("New Title:", pg.title())
    new_txt = pg.inner_text("body")[:800]
    print("New Screen Text:\n", new_txt)

