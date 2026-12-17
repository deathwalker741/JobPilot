import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    
    # Expand all sections if collapsed
    expand_btn = pg.locator("a:has-text('Expand all sections')").first
    if expand_btn.count() > 0:
        expand_btn.click()
        pg.wait_for_timeout(1000)
        print("[✓] Clicked Expand all sections")
        
    # Get all form questions and rows
    rows = pg.eval_on_selector_all(".rcmFormSectionBody tr, .form-group, tr[id]", """els => els.map(e => {
        let label = e.innerText || '';
        let inputs = Array.from(e.querySelectorAll('input, select, textarea')).map(i => ({
            id: i.id,
            name: i.name,
            type: i.type,
            val: i.value,
            placeholder: i.placeholder
        }));
        return { label: label.replace(/\\s+/g, ' ').trim(), inputs };
    }).filter(r => r.inputs.length > 0)""")
    
    print(f"Total form rows found: {len(rows)}")
    for r in rows:
        print(f"Row: '{r['label'][:60]}' | Inputs: {r['inputs']}")

