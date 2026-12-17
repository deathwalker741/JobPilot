import asyncio
from playwright.async_api import async_playwright

async def test_popup():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        # Grant popups
        await context.grant_permissions(['clipboard-read', 'clipboard-write'], origin='https://www.naukri.com')
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        # Let's intercept popup event
        popup_future = asyncio.Future()
        page.on("popup", lambda p: popup_future.set_result(p) if not popup_future.done() else None)

        print("Clicking #company-site-button with page.click...")
        await page.click('#company-site-button')

        try:
            popup = await asyncio.wait_for(popup_future, timeout=5)
            print("POPUP OPENED:", popup.url)
            print("Title:", await popup.title())
        except asyncio.TimeoutError:
            print("No popup event received.")

if __name__ == '__main__':
    asyncio.run(test_popup())

