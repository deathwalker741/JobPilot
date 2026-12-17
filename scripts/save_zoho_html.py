import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'galaxeye' in pg.url]
        page = pages[0]
        
        html = await page.evaluate("""() => {
            const el = document.querySelector('career-apply-form') || document.querySelector('form') || document.body;
            return el.innerHTML;
        }""")
        with open('data/master/galaxeye_form.html', 'w', encoding='utf-8') as f:
            f.write(html)
        print("Saved galaxeye_form.html, length:", len(html))

if __name__ == '__main__':
    asyncio.run(main())

