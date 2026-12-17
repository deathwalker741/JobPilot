import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    print("Page URL:", pg.url)
    print("Frames count:", len(pg.frames))
    for i, f in enumerate(pg.frames):
        print(f"\n--- Frame {i}: {f.name} ({f.url[:70]}) ---")
        inps = f.eval_on_selector_all("input", """els => els.map(e => ({
            id: e.id,
            name: e.name,
            type: e.type,
            placeholder: e.placeholder
        }))""")
        print(f"  Inputs count in frame {i}: {len(inps)}")
        for inp in inps:
            if inp['type'] not in ('hidden', ''):
                print("   ", inp)

