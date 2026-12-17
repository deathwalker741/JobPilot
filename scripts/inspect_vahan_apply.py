import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]
        
        info = await page.evaluate('''() => {
            const els = [];
            document.querySelectorAll('button, a, span, div').forEach(el => {
                const text = (el.innerText || '').trim();
                if (text === 'Apply' || text === 'Apply on company site' || text.toLowerCase().includes('already applied')) {
                    const rect = el.getBoundingClientRect();
                    els.push({
                        tag: el.tagName,
                        id: el.id,
                        cls: el.className,
                        text: text,
                        visible: el.offsetParent !== null,
                        width: rect.width,
                        height: rect.height,
                        top: rect.top,
                        left: rect.left
                    });
                }
            });
            return els;
        }''')
        print("Apply elements:", info)

if __name__ == '__main__':
    asyncio.run(inspect())

