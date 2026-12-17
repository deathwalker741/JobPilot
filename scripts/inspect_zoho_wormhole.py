import sys
sys.stdout.reconfigure(encoding="utf-8")
import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'galaxeye' in pg.url]
        page = pages[0]
        
        info = await page.evaluate("""() => {
            const wormholes = Array.from(document.querySelectorAll('lyte-wormhole, .alertFreezeLayer, lyte-alertbox, [class*="alert"], [class*="modal"], [class*="freeze"]')).map(el => ({
                tag: el.tagName,
                cls: el.className,
                text: el.innerText ? el.innerText.trim() : '',
                html: el.innerHTML.substring(0, 300)
            }));
            return wormholes;
        }""")
        print("Wormhole / Alert Elements:")
        for w in info:
            print(w)

if __name__ == '__main__':
    asyncio.run(main())

