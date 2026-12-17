import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = await context.new_page()
        await page.goto('https://www.naukri.com/mnjuser/profile')
        await asyncio.sleep(4)
        print("Profile URL:", page.url)
        print("Page Title:", await page.title())
        body = await page.evaluate("() => document.body.innerText.substring(0, 500)")
        print("Body snippet:\n", body)
        await page.close()

if __name__ == '__main__':
    asyncio.run(main())

