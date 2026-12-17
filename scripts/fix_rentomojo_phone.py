import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = None
    for page in b.contexts[0].pages:
        if "pyjamahr" in page.url.lower() or "rentomojo" in page.url.lower():
            pg = page
            break
            
    res = pg.evaluate("""() => {
        let el = document.querySelector("input[type='tel']");
        if (!el) return "No tel input";
        
        // Native value setter
        let nativeSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
        nativeSetter.call(el, '+91 95738 08491');
        
        el.dispatchEvent(new Event('input', { bubbles: true }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
        el.dispatchEvent(new Event('blur', { bubbles: true }));
        
        return el.value;
    }""")
    print("JS evaluated result:", res)
