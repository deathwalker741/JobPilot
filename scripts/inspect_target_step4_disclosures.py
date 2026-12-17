import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    txt = pg.inner_text("body")
    lines = [l.strip() for l in txt.split("\n") if l.strip()]
    print("Step 4 Voluntary Disclosures excerpt:")
    for line in lines[15:45]:
        print(" ", line)
        
    # Check selects / checkboxes
    btns = pg.locator("button:has-text('Select One'), div:has-text('Select One') button").all()
    print("Select One buttons count:", len(btns))
    
    cbs = pg.locator("input[type='checkbox']").all()
    print("Checkboxes count:", len(cbs))

