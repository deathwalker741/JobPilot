import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'galaxeye' in pg.url]
        page = pages[0]
        
        vals = await page.evaluate("""() => {
            const inputs = Array.from(document.querySelectorAll("input:not([type='hidden']), select, textarea"));
            return inputs.map(i => ({
                id: i.id,
                name: i.name,
                placeholder: i.placeholder,
                value: i.value,
                zcqa: i.closest('[data-zcqa]')?.getAttribute('data-zcqa')
            }));
        }""")
        for v in vals:
            print(v)

if __name__ == '__main__':
    asyncio.run(main())

