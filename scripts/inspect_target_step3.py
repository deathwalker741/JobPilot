import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[-1]
    pg.bring_to_front()
    
    print("Page Title:", pg.title())
    print("Current Step Header:", [l.strip() for l in pg.inner_text("body").split("\n") if "step" in l.lower()][:3])
    
    # Check what experience cards are present
    exp_cards = pg.locator("[data-automation-id='workExperienceSection']").inner_text() if pg.locator("[data-automation-id='workExperienceSection']").count() > 0 else "None"
    print("Work Experience Section text excerpt:\n", exp_cards[:600])
    
    # Check education
    edu = pg.locator("[data-automation-id='educationSection']").inner_text() if pg.locator("[data-automation-id='educationSection']").count() > 0 else "None"
    print("Education Section text excerpt:\n", edu[:400])
    
    # Check required fields on Step 3
    reqs = pg.eval_on_selector_all("[aria-required='true'], [required]", """els => els.map(e => ({
        id: e.id,
        val: e.value,
        ariaLabel: e.getAttribute('aria-label') || '',
        name: e.name
    }))""")
    print("Required fields on Step 3 count:", len(reqs))
    for r in reqs:
        print("  Req:", r)
        
    # Check errors on Step 3
    errs = pg.eval_on_selector_all("[data-automation-id='errorMessage'], .css-146n0f, .css-1lxwves", "els => els.map(e => e.innerText)")
    print("Errors on Step 3:", [e.strip() for e in errs if e.strip()])

