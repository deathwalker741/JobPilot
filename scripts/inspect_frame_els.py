import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        for idx in [2, 3]:
            f = page.frames[idx]
            els = await f.evaluate('''() => {
                const res = [];
                document.querySelectorAll('*').forEach(el => {
                    if (el.innerText && el.innerText.trim() && el.children.length === 0) {
                        res.push({ tag: el.tagName, text: el.innerText.trim(), id: el.id, cls: el.className });
                    }
                });
                return res.slice(0, 15);
            }''')
            print(f"Elements in Frame {idx}:", els)

if __name__ == '__main__':
    asyncio.run(inspect())

