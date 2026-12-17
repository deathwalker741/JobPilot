import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[0]
    print("Page Title:", pg.title())
    form = pg.locator("form").first
    if form.count() > 0:
        print("Form Text:\n", form.inner_text())
    else:
        print("Body Text:\n", pg.inner_text("body")[:1000])

