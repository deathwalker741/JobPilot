import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    txt = pg.eval_on_selector("#input-4", "el => el.closest('.css-146n0f') ? el.closest('.css-146n0f').innerText : el.parentElement.innerText")
    print("Input 4 text:\n", txt)

