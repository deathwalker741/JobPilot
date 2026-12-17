import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]

        # Click state select button
        await page.click('[id="228:_selectButton"]')
        await asyncio.sleep(1)

        # Find and click Karnataka
        found = await page.evaluate('''() => {
            const items = Array.from(document.querySelectorAll('.juicMenu li, .sf-list-select li, .juicPopup li, [role="option"], a, span'));
            const match = items.find(el => el.innerText.trim() === 'Karnataka' && el.offsetParent !== null);
            if (match) {
                match.click();
                return "Clicked Karnataka";
            }
            return "Karnataka not found";
        }''')
        print("Karnataka result:", found)
        await asyncio.sleep(1)

        state_val = await page.evaluate('() => document.getElementById("228:_input")?.value')
        print("State is now:", state_val)

if __name__ == '__main__':
    asyncio.run(inspect())

