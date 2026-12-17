import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir

urls = [
    "https://www.naukri.com/job-listings-product-manager-target-bengaluru-3-to-5-years-051126502464",
    "https://www.naukri.com/job-listings-founders-office-professional-new-initiatives-rentomojo-bengaluru-2-to-5-years-290726503202",
]

p_dir = get_chrome_profile_dir()
free_chrome_profile_locks(p_dir)

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(p_dir),
        channel="chrome",
        headless=True,
        args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    )
    page = ctx.new_page()
    page.add_init_script("Object.defineProperty(navigator, 'webdriver', { get: () => undefined });")
    
    for u in urls:
        print("Checking URL:", u)
        page.goto(u, wait_until="domcontentloaded", timeout=25000)
        page.wait_for_timeout(3000)
        
        # Check buttons
        btns = page.locator("button, a.apply-button, .apply-button").all()
        for b in btns:
            try:
                t = b.inner_text().strip()
                if any(w in t.lower() for w in ("apply", "applied", "site", "login", "register")):
                    print(f"  Button: '{t}' | Tag: {b.evaluate('el => el.tagName')}")
            except Exception:
                pass
    ctx.close()

