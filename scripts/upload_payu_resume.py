import sys
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
from playwright.sync_api import sync_playwright

PAYU_RESUME = Path("data/generated/Your_Tailored_Resume.pdf").resolve()

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # Click the addAttachments plus icon
    icon = pg.locator("span.addAttachments").first
    print("Add attachments icon count:", icon.count())
    icon.click()
    pg.wait_for_timeout(2000)
    
    # Check if a file input was injected into DOM
    finps = pg.locator("input[type='file']").all()
    print("File inputs found now:", len(finps))
    if finps:
        for fi in finps:
            print("  File input id:", fi.get_attribute("id"), "name:", fi.get_attribute("name"))
        finps[0].set_input_files(str(PAYU_RESUME))
        print("[✓] Selected tailored resume file in input!")
        pg.wait_for_timeout(2000)
        
        # Look for upload / save / submit button in dialogue
        up_btn = pg.locator("button:has-text('Upload'), input[value='Upload'], button:has-text('Attach')").first
        if up_btn.count() > 0:
            up_btn.click()
            print("[✓] Clicked Upload button!")
            pg.wait_for_timeout(3000)
    else:
        # Check all dialog elements
        dialog_text = pg.locator("[role='dialog'], .ui-dialog").all_inner_texts()
        print("Dialog text:\n", dialog_text)
