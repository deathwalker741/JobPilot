import sys
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
from playwright.sync_api import sync_playwright

PAYU_RESUME = Path("data/generated/Your_Tailored_Resume.pdf").resolve()
print("Using PayU resume:", PAYU_RESUME, "(Exists:", PAYU_RESUME.exists(), ")")

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    # 1. Upload Resume
    file_inp = pg.locator("input[type='file']").first
    print("File inputs count:", file_inp.count())
    if file_inp.count() > 0:
        file_inp.set_input_files(str(PAYU_RESUME))
        print("[✓] Attached tailored resume PDF!")
        pg.wait_for_timeout(3500)
        
    # 2. Inspect all input fields and labels on the page
    fields = pg.eval_on_selector_all("input:not([type='hidden']), select, textarea", """els => els.map(e => ({
        id: e.id,
        name: e.name,
        type: e.type,
        val: e.value,
        label: (e.closest('.form-group') || e.closest('tr') || e.parentElement)?.innerText || ''
    }))""")
    print("\nTotal fields on PayU application form:", len(fields))
    for f in fields:
        clean_lbl = f['label'].replace('\n', ' ').strip()[:80]
        print(f"  [{f['type']}] {f['id'] or f['name']} | val: '{f['val']}' | lbl: {clean_lbl}")

