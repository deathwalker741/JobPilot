import asyncio
import os
from playwright.async_api import async_playwright

async def inspect_vahan():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = await context.new_page()
        
        url = "https://www.naukri.com/job-listings-associate-program-manager-founders-office-vahan-inc-bengaluru-1-to-3-years-150126502090"
        print(f"Navigating to {url}...")
        await page.goto(url, wait_until='domcontentloaded', timeout=30000)
        await asyncio.sleep(3)

        title = await page.title()
        print(f"Page Title: {title}")

        # Check apply buttons on Naukri
        apply_info = await page.evaluate('''() => {
            const buttons = Array.from(document.querySelectorAll('button, a')).filter(el => {
                const t = (el.innerText || '').toLowerCase();
                return t.includes('apply');
            });
            return buttons.map(b => ({
                id: b.id,
                tag: b.tagName,
                text: b.innerText.trim(),
                href: b.getAttribute('href'),
                cls: b.className
            }));
        }''')
        print("Apply buttons found on page:", apply_info)

if __name__ == '__main__':
    asyncio.run(inspect_vahan())

