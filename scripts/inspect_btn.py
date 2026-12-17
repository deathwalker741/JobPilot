import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        btn_info = await page.evaluate('''() => {
            const btn = document.getElementById("company-site-button");
            if (!btn) return null;
            return {
                onclick: btn.getAttribute('onclick'),
                href: btn.getAttribute('href'),
                dataset: JSON.stringify(btn.dataset),
                html: btn.outerHTML,
                parentHtml: btn.parentElement ? btn.parentElement.outerHTML.substring(0, 400) : null
            };
        }''')
        print("Btn info:", btn_info)

if __name__ == '__main__':
    asyncio.run(inspect())

