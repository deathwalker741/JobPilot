import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = await context.new_page()
        await page.goto('https://www.linkedin.com/jobs/view/4447849777/', wait_until='domcontentloaded')
        await asyncio.sleep(2)
        btn = await page.query_selector('button.apply-button, a.apply-button')
        attrs = await btn.evaluate('b => Array.from(b.attributes).map(a => `${a.name}=${a.value}`)')
        print('Apply button attributes:', attrs)
        await page.close()

asyncio.run(inspect())

