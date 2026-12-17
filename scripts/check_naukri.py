import asyncio
from playwright.async_api import async_playwright

async def check_naukri_login():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        # Let's check cookies for naukri.com
        cookies = await context.cookies("https://www.naukri.com")
        names = [c["name"] for c in cookies]
        print("Naukri cookies:", names)

        # Check login elements
        login_btn = await page.query_selector('a#login_Layer, a:has-text("Login")')
        print("Login button on page:", login_btn is not None)

if __name__ == '__main__':
    asyncio.run(check_naukri_login())

