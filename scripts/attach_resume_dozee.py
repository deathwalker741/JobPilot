import sys
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = b.contexts[0].pages[1]
    pdf = str(Path("data/master/Your_Resume.pdf").resolve())
    print("PDF path:", pdf)
    
    file_inp = pg.locator("input#resume-upload-input")
    print("Locator count:", file_inp.count())
    
    # Try set_input_files
    file_inp.set_input_files(pdf)
    print("Called set_input_files.")
    pg.wait_for_timeout(3000)
    
    txt = pg.eval_on_selector("#resume-upload-input", "el => (el.closest('.application-question') || el.parentElement).innerText")
    print("After set_input_files innerText:\n", txt)
    
    hidden_storage = pg.eval_on_selector("input[name='resumeStorageId']", "el => el.value")
    print("resumeStorageId value:", hidden_storage)

