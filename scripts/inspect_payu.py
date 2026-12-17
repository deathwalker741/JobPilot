import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]

        # Click Details select button
        await page.click('[id="266:_selectButton"]')
        await asyncio.sleep(1)

        popups = await page.evaluate('''() => {
            const res = [];
            document.querySelectorAll('.juicMenu, .juicPopup, .dialog, [role="listbox"], [role="menu"], [role="dialog"], .juicSelectPopup').forEach(el => {
                if (el.offsetParent !== null || window.getComputedStyle(el).display !== 'none') {
                    res.push({
                        id: el.id,
                        cls: el.className,
                        text: el.innerText.substring(0, 300)
                    });
                }
            });
            return res;
        }''')
        print("Details popup:", popups)

if __name__ == '__main__':
    asyncio.run(inspect())
