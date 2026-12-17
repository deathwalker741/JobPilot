import asyncio
from playwright.async_api import async_playwright

async def click_company_site():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        # Setup listener for new tab
        new_page_promise = asyncio.Future()
        def on_page(new_p):
            if not new_page_promise.done():
                new_page_promise.set_result(new_p)
        context.on("page", on_page)

        print("Clicking 'Apply on company site' button...")
        await page.click('#company-site-button')

        try:
            new_p = await asyncio.wait_for(new_page_promise, timeout=10)
            print("New tab opened! Waiting for navigation...")
            await asyncio.sleep(4)
            print("New Tab URL:", new_p.url)
            print("New Tab Title:", await new_p.title())
        except asyncio.TimeoutError:
            print("No new tab opened. Checking current page navigation...")
            await asyncio.sleep(3)
            print("Current page URL:", page.url)
            print("Current page Title:", await page.title())

if __name__ == '__main__':
    asyncio.run(click_company_site())

