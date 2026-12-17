import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'galaxeye' in pg.url]
        page = pages[0]
        
        info = await page.evaluate("""() => {
            const img = document.querySelector('img[src*="GenerateCAPTCHA"]');
            const inp = document.querySelector('input[placeholder*="below image"], [data-zcqa*="Captcha"] input');
            return {
                imgSrc: img ? img.src : null,
                inpName: inp ? inp.name : null,
                inpPlaceholder: inp ? inp.placeholder : null,
                inpOuter: inp ? inp.outerHTML : null
            };
        }""")
        print("Captcha Info:", info)

if __name__ == '__main__':
    asyncio.run(main())

