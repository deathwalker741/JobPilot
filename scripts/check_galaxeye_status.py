import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'galaxeye' in pg.url]
        page = pages[0]
        btn_html = await page.evaluate("""() => {
            const btn = document.querySelector("button[type='submit']");
            if (!btn) return 'no submit button';
            return {
                btnOuter: btn.outerHTML,
                parentOuter: btn.parentElement ? btn.parentElement.outerHTML : null,
                grandParentOuter: btn.parentElement && btn.parentElement.parentElement ? btn.parentElement.parentElement.outerHTML : null
            };
        }""")
        print("Submit Button Hierarchy:\n", btn_html)

if __name__ == '__main__':
    asyncio.run(main())
