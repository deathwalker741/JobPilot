import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        title = await page.title()
        print("Title:", title)
        text = await page.evaluate('() => document.body.innerText')
        print("Body text snippet:\n", text[:1000])

if __name__ == '__main__':
    asyncio.run(inspect())

