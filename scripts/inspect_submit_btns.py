import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        btn_data = await page.evaluate('''() => {
            const els = [];
            document.querySelectorAll('button, input[type="submit"], [role="button"], a.postings-btn').forEach(el => {
                const rect = el.getBoundingClientRect();
                els.push({
                    tag: el.tagName,
                    id: el.id,
                    cls: el.className,
                    text: el.innerText ? el.innerText.trim() : el.value,
                    type: el.type,
                    visible: el.offsetParent !== null,
                    width: rect.width,
                    height: rect.height,
                    top: rect.top,
                    styleDisplay: window.getComputedStyle(el).display,
                    styleVisibility: window.getComputedStyle(el).visibility
                });
            });
            return els;
        }''')
        print("Buttons found on page:")
        print(json.dumps(btn_data, indent=2))

if __name__ == '__main__':
    asyncio.run(inspect())

