import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]

        # Click the 'India' anchor inside 218:container
        res = await page.evaluate('''() => {
            const container = document.getElementById("218:container");
            if (!container) return "No container";
            const links = Array.from(container.querySelectorAll('a'));
            const india = links.find(a => a.innerText.trim() === "India");
            if (india) {
                india.click();
                return "Clicked India";
            }
            return "India not found";
        }''')
        print("Click result:", res)
        await asyncio.sleep(1)

        val = await page.evaluate('() => document.getElementById("217:_input")?.value')
        print("217:_input value:", val)

        state_btn = await page.evaluate('''() => {
            const btn = document.getElementById("228:_selectButton");
            return {
                disabled: btn ? btn.disabled : null,
                visible: btn ? btn.offsetParent !== null : false
            };
        }''')
        print("State button after selecting India:", state_btn)

if __name__ == '__main__':
    asyncio.run(inspect())

