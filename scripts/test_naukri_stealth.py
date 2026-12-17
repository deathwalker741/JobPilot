import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir

p_dir = get_chrome_profile_dir()
free_chrome_profile_locks(p_dir)

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(p_dir),
        channel="chrome",
        headless=True,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-infobars",
        ],
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        viewport={"width": 1440, "height": 900},
    )
    page = ctx.new_page()
    page.add_init_script("Object.defineProperty(navigator, 'webdriver', { get: () => undefined });")
    page.goto("https://www.naukri.com/nlogin/login", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(4000)
    print("URL:", page.url)
    print("Title:", page.title())
    page.screenshot(path="data/generated/naukri_stealth_test.png")
    ctx.close()

