import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]

        items = await page.evaluate('''() => {
            const list = document.getElementById("229:_listSelect");
            if (!list) return [];
            return Array.from(list.children).map(el => ({ id: el.id, tag: el.tagName, text: el.innerText.trim() }));
        }''')
        print("Items in 229:_listSelect:", [i for i in items if "Karnataka" in i["text"]])

if __name__ == '__main__':
    asyncio.run(inspect())
