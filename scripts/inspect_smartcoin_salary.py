import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir

p_dir = get_chrome_profile_dir()
free_chrome_profile_locks(p_dir)

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(str(p_dir), channel="chrome", headless=True)
    page = ctx.new_page()
    page.goto("https://smartcoin.keka.com/careers/applyjob/146578", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(3500)
    
    inps = page.locator("input").all()
    for i in inps:
        n = i.get_attribute("name") or ""
        p_val = i.get_attribute("placeholder") or ""
        fc = i.get_attribute("formcontrolname") or ""
        id_val = i.get_attribute("id") or ""
        t = i.get_attribute("type") or ""
        if any(w in (n + p_val + fc + id_val).lower() for w in ("salary", "comp", "amount", "curr")):
            print(f"tag=INPUT | type={t} | name={n} | fc={fc} | id={id_val}")
            
    ctx.close()

