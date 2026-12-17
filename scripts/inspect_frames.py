import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        for i, frame in enumerate(page.frames):
            print(f"Frame {i}: {frame.name} -> {frame.url}")

if __name__ == '__main__':
    asyncio.run(inspect())

