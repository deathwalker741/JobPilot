import sys
sys.stdout.reconfigure(encoding="utf-8")
import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = await context.new_page()
        await page.goto('https://www.naukri.com/mnjuser/profile')
        await asyncio.sleep(4)
        info = await page.evaluate("""() => {
            const name = document.querySelector('.user-name, [class*="userName"]')?.innerText;
            const title = document.querySelector('.user-designation, [class*="designation"]')?.innerText;
            return { name, title };
        }""")
        print("Logged in as:", info)
        await page.close()

if __name__ == '__main__':
    asyncio.run(main())

