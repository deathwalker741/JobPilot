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
        args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    )
    page = ctx.new_page()
    page.add_init_script("Object.defineProperty(navigator, 'webdriver', { get: () => undefined });")
    page.goto("https://www.naukri.com/mnjuser/profile", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(3000)
    print("Profile URL:", page.url)
    
    text_content = page.content()
    for email in ["your.alt.email@example.com", "your.email@example.com"]:
        if email in text_content:
            print(f"Found email in page: {email}")
            
    page.screenshot(path="data/generated/naukri_profile_view.png")
    ctx.close()

