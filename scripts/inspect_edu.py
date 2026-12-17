import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    # Locate Degree dropdown under education
    edu_section = pg.locator("text='Education 1'").locator("xpath=ancestor::div[contains(@class, 'css-')][3]")
    print("Education section text:\n", edu_section.inner_text() if edu_section.count() > 0 else "None")
    
    # Find all buttons / inputs inside Education section
    btns = edu_section.locator("button, [role='combobox'], [role='button'], input").all()
    for b in btns:
        print("  Edu element:", b.get_attribute("id"), b.get_attribute("data-automation-id"), b.inner_text())

