import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    # find page with dozee
    pg = None
    for page in b.contexts[0].pages:
        if "dozee" in page.url.lower():
            pg = page
            break
    if not pg:
        print("Dozee page not found")
        sys.exit(1)
        
    pg.bring_to_front()
    print("Dozee URL:", pg.url)
    btn = pg.locator("button#btn-submit, button[type='submit']").first
    print("Button text:", btn.inner_text())
    
    # Click without waiting for navigation hang
    btn.click(no_wait_after=True)
    pg.wait_for_timeout(3000)
    print("Clicked submit. Current URL:", pg.url)
    frames = [f.url for f in pg.frames if "arkose" in (f.url or "").lower() or "funcaptcha" in (f.url or "").lower()]
    print("Captcha frames count:", len(frames))
