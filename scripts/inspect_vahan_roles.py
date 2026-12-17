import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        roles = await page.evaluate('''() => {
            const els = Array.from(document.querySelectorAll('#open-roles a, [class*="role"] a, [class*="job"] a, .open-roles a, a[href*="/careers/"]'));
            return els.map(a => ({
                text: a.innerText.trim(),
                href: a.href
            })).filter(a => a.text.length > 2);
        }''')
        print(f"Roles on vahan.co/careers ({len(roles)}):")
        for r in roles:
            print(" ", r)

if __name__ == '__main__':
    asyncio.run(inspect())

