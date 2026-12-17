import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    if not b.contexts or not b.contexts[0].pages:
        print("No open pages found.")
        sys.exit(0)
    page = b.contexts[0].pages[0]
    print("Page URL:", page.url)
    print("Page Title:", page.title())

    # Check inputs
    inputs = page.locator("input, textarea").all()
    for inp in inputs:
        itype = inp.get_attribute("type") or "text"
        name = inp.get_attribute("name") or inp.get_attribute("id") or inp.get_attribute("placeholder") or "unnamed"
        val = inp.input_value() if itype not in ("file", "checkbox", "radio") else inp.get_attribute("value")
        if val or itype in ("text", "email", "tel", "file"):
            print(f"  [{itype}] {name}: {val}")

