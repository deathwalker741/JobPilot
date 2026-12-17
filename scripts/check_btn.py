import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[0]
    btn = pg.locator("button:has-text('Submit Application')").first
    print("Button count:", btn.count())
    if btn.count() > 0:
        print("is_enabled:", btn.is_enabled())
        print("is_visible:", btn.is_visible())
        print("outerHTML:", btn.evaluate("el => el.outerHTML"))

