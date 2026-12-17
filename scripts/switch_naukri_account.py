import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright
from app.sources.linkedin import free_chrome_profile_locks, get_chrome_profile_dir

TARGET_EMAIL = "your.alt.email@example.com"
TARGET_PASS = "YOUR_PASSWORD_IN_ENV"

def main():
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
            ],
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1440, "height": 900},
        )
        page = ctx.new_page()
        page.add_init_script("Object.defineProperty(navigator, 'webdriver', { get: () => undefined });")
        
        print("Navigating to Naukri login page...")
        page.goto("https://www.naukri.com/nlogin/login", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3500)
        
        email_el = page.locator("input[placeholder*='Email ID']").first
        pass_el = page.locator("input[placeholder*='Password']").first
        
        print(f"Email inputs: {email_el.count()}, Password inputs: {pass_el.count()}")
        if email_el.count() > 0:
            email_el.click()
            email_el.fill(TARGET_EMAIL)
            page.wait_for_timeout(400)
            
            pass_el.click()
            pass_el.fill(TARGET_PASS)
            page.wait_for_timeout(400)
            
            login_btn = page.locator("button:has-text('Login')").first
            print("Clicking Login button...")
            login_btn.click()
            page.wait_for_timeout(7000)
            
            print("Page URL after login:", page.url)
            page.screenshot(path="data/generated/naukri_logged_in_success.png")
            
            # Check profile URL
            page.goto("https://www.naukri.com/mnjuser/profile", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3500)
            print("Profile URL:", page.url)
            page.screenshot(path="data/generated/naukri_logged_in_profile.png")
            content = page.content()
            if TARGET_EMAIL in content:
                print(f"VERIFIED: Active session is now {TARGET_EMAIL}")
            else:
                print("Checking profile content...")
                
        ctx.close()

if __name__ == "__main__":
    main()
