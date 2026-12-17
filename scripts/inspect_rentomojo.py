import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].new_page()
    pg.goto("https://app.pyjamahr.com/careers?company=Rentomojo&job_id=383812&company_uuid=25D3B9BFB0", wait_until="domcontentloaded")
    pg.wait_for_timeout(3000)
    print("Rentomojo Title:", pg.title())
    
    apply_btn = pg.locator("button:has-text('Apply'), a:has-text('Apply')").first
    if apply_btn.count() > 0:
        apply_btn.click()
        pg.wait_for_timeout(2000)
        
    labels = pg.eval_on_selector_all("label, .form-label, input:not([type='hidden']), textarea", """els => els.map(e => ({
        tag: e.tagName,
        text: e.innerText || '',
        name: e.getAttribute('name') || '',
        placeholder: e.getAttribute('placeholder') || '',
        id: e.id || ''
    }))""")
    print("Found elements:", len(labels))
    for el in labels[:25]:
        desc = el['text'] or el['placeholder'] or el['name'] or el['id']
        if desc.strip():
            print(f"  [{el['tag']}] {desc.strip()}")

