import asyncio
from playwright.async_api import async_playwright

async def login_naukri():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        print("Navigating to Naukri login page...")
        await page.goto("https://www.naukri.com/nlogin/login", wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(2)

        print("Page title:", await page.title())

        # Check for username / password fields
        user_input = await page.query_selector('#usernameField, input[placeholder*="Email"], input[type="email"]')
        pass_input = await page.query_selector('#passwordField, input[placeholder*="Password"], input[type="password"]')

        if user_input and pass_input:
            print("Found login fields. Typing credentials...")
            await user_input.fill("your.alt.email@example.com")
            await pass_input.fill("YOUR_PASSWORD_IN_ENV")
            await asyncio.sleep(1)

            submit_btn = await page.query_selector('button[type="submit"], button:has-text("Login")')
            if submit_btn:
                print("Clicking login submit button...")
                await submit_btn.click()
                await asyncio.sleep(5)
                print("After login title:", await page.title())
                print("After login URL:", page.url)
        else:
            print("Login fields not found! Checking page content...")

if __name__ == '__main__':
    asyncio.run(login_naukri())
