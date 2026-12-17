import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        # Monitor requests and window.open
        await page.evaluate('''() => {
            window.__openedUrls = [];
            const origOpen = window.open;
            window.open = function(url, ...args) {
                window.__openedUrls.push(url);
                return origOpen.apply(this, [url, ...args]);
            };
        }''')

        # Click using real mouse click
        btn = await page.query_selector('#company-site-button')
        box = await btn.bounding_box()
        print("Clicking at coordinates:", box)
        await page.mouse.click(box['x'] + box['width']/2, box['y'] + box['height']/2)

        await asyncio.sleep(3)

        opened = await page.evaluate('() => window.__openedUrls')
        print("Opened URLs via window.open:", opened)

        # Check all tabs in context
        print("Context pages count:", len(context.pages))
        for i, p in enumerate(context.pages):
            print(f"  [{i}] {p.url} - {await p.title()}")

if __name__ == '__main__':
    asyncio.run(inspect())

