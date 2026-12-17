import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        for i, f in enumerate(page.frames):
            try:
                title = await f.title()
                print(f"Frame {i}: url={f.url[:80]} title={title}")
                checkbox = await f.query_selector('#checkbox, [aria-label*="captcha"]')
                if checkbox:
                    print(f"  FOUND CHECKBOX in frame {i}!")
            except Exception as e:
                pass

if __name__ == '__main__':
    asyncio.run(inspect())

