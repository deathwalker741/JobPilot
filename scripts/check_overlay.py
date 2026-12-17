import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        res = await page.evaluate('''() => {
            const btn = document.getElementById("company-site-button");
            const rect = btn.getBoundingClientRect();
            const cx = rect.left + rect.width / 2;
            const cy = rect.top + rect.height / 2;
            const topEl = document.elementFromPoint(cx, cy);
            return {
                btnRect: rect,
                topElement: {
                    tag: topEl ? topEl.tagName : null,
                    id: topEl ? topEl.id : null,
                    cls: topEl ? topEl.className : null,
                    isBtn: topEl === btn
                }
            };
        }''')
        print("Element at point:", res)

if __name__ == '__main__':
    asyncio.run(inspect())

