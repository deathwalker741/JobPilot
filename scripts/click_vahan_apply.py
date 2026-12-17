import asyncio
from playwright.async_api import async_playwright

async def click_apply():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        # Find the tab with Vahan
        vahan_page = None
        for page in context.pages:
            if "vahan" in (await page.title()).lower() or "vahan" in page.url.lower():
                vahan_page = page
                break
        
        if not vahan_page:
            print("Vahan page not found!")
            return

        print("Current Vahan tab URL:", vahan_page.url)

        # Listen for new page
        new_page_future = asyncio.Future()
        def on_page(new_p):
            if not new_page_future.done():
                new_page_future.set_result(new_p)
        context.on("page", on_page)

        # Click apply button
        print("Clicking apply button...")
        await vahan_page.click('#apply-button')
        
        # Wait up to 5 seconds for new tab or navigation
        try:
            new_p = await asyncio.wait_for(new_page_future, timeout=5)
            await asyncio.sleep(2)
            print("NEW TAB OPENED:", new_p.url)
            print("Title:", await new_p.title())
        except asyncio.TimeoutError:
            print("No new tab opened. Checking current page...")
            await asyncio.sleep(3)
            print("Current page URL:", vahan_page.url)
            print("Current page title:", await vahan_page.title())
            
            # Check for modals or text
            text = await vahan_page.evaluate('() => document.body.innerText')
            print("Page text snippet:", text[:500])

if __name__ == '__main__':
    asyncio.run(click_apply())

