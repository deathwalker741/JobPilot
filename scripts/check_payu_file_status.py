import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    lbls = pg.eval_on_selector_all(".attachmentLabel, .attachSuccessIcon, .attachLoading", "els => els.map(e => ({ text: e.innerText, cls: e.className, id: e.id }))")
    print("Labels:", lbls)
    
    finp = pg.locator("input[type='file']").first
    if finp.count() > 0:
        fname = finp.evaluate("el => el.files.length > 0 ? el.files[0].name : 'no file in input'")
        print("File in input:", fname)

