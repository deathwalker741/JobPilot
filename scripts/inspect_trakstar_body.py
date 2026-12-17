import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        await asyncio.sleep(2)
        print("Page Title now:", await page.title())
        body = await page.evaluate('() => document.body.innerText')
        print("Body text snippet:\n", body[:1000])

        buttons = await page.evaluate('''() => {
            return Array.from(document.querySelectorAll('a, button')).map(el => ({
                tag: el.tagName,
                text: el.innerText.trim(),
                href: el.getAttribute('href'),
                cls: el.className
            }));
        }''')
        print("Buttons/Links:", buttons[:10])

if __name__ == '__main__':
    asyncio.run(inspect())

