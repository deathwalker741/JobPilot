import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        btn = await page.query_selector('#btn-submit, button[type="submit"]')
        text = await btn.inner_text() if btn else None
        print("Submit button:", text)

        arkose = await page.evaluate('''() => {
            const iframes = Array.from(document.querySelectorAll('iframe')).map(f => f.src);
            return {
                iframes: iframes,
                hasArkose: document.querySelector('#arkose') !== null || document.querySelector('[data-callback]') !== null
            };
        }''')
        print("Arkose info:", arkose)

if __name__ == '__main__':
    asyncio.run(inspect())

