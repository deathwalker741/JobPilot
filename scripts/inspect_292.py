import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]

        # Inspect 292 options
        await page.click('[id="292:_selectButton"]')
        await asyncio.sleep(1)

        opts = await page.evaluate('''() => {
            const popups = Array.from(document.querySelectorAll('.globalMenu, .sf-combo-listselect, .sf-list-select, .juicMenu'));
            for (const popup of popups) {
                if (popup.offsetParent !== null) {
                    return Array.from(popup.querySelectorAll('li, a, div, span')).filter(el => el.children.length === 0).map(el => ({
                        tag: el.tagName,
                        text: el.innerText.trim()
                    }));
                }
            }
            return [];
        }''')
        print("292 options:", opts)

if __name__ == '__main__':
    asyncio.run(inspect())

