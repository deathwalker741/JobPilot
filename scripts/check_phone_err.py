import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[0]
    has_err = pg.locator("text='This field is required'").count()
    print("Has 'This field is required' text:", has_err)
    
    # Check current phone input value
    val = pg.locator("input[type='tel']").first.input_value()
    print("Current phone input value:", val)

