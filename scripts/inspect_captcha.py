import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir

p_dir = get_chrome_profile_dir()
free_chrome_profile_locks(p_dir)

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(str(p_dir), channel="chrome", headless=True)
    page = ctx.new_page()
    page.goto("https://jodo.keka.com/careers/applyjob/163308", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(3500)
    
    cap = page.locator("canvas, img, [class*='captcha']").all()
    print("Found elements:")
    for c in cap:
        tag = c.evaluate("el => el.tagName")
        cls = c.get_attribute("class") or ""
        src = c.get_attribute("src") or ""
        txt = c.inner_text().strip()
        if "captcha" in cls.lower() or "captcha" in src.lower() or tag == "CANVAS":
            print(f"  Tag: {tag} | Class: {cls} | Src: {src[:60]} | Text: {txt}")
            
    ctx.close()

