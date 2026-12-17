import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[1]
    print("Page Title:", pg.title())
    vals = pg.eval_on_selector_all("input, textarea", """els => els.map(e => ({
        name: e.name || e.id || e.placeholder,
        val: e.value,
        type: e.type
    }))""")
    for v in vals:
        if v["val"] or v["type"] in ("text", "email", "tel", "file"):
            print(f"  [{v['type']}] {v['name']}: {v['val']}")
