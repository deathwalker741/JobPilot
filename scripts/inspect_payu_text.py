import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    txt = pg.inner_text("body")
    lines = [l.strip() for l in txt.split("\n") if l.strip()]
    print("Total body lines:", len(lines))
    for i, line in enumerate(lines[:60]):
        print(f"[{i}] {line}")

