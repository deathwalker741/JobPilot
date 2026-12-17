import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]

        # Check items in 218:
        items = await page.evaluate('''() => {
            const container = document.getElementById("218:container");
            if (!container) return [];
            return Array.from(container.querySelectorAll('*')).filter(el => el.innerText && el.innerText.trim() && el.children.length === 0).slice(0, 20).map(el => ({
                id: el.id,
                tag: el.tagName,
                cls: el.className,
                text: el.innerText.trim()
            }));
        }''')
        print("Container items:", items)

        # Also check if India is in container or if typing into 217:_input filters it
        has_india = await page.evaluate('''() => {
            const container = document.getElementById("218:container");
            if (!container) return false;
            return container.innerText.includes("India");
        }''')
        print("Container has India:", has_india)

if __name__ == '__main__':
    asyncio.run(inspect())
