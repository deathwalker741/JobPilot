import asyncio
import os
import sys
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'galaxeye' in pg.url]
        if not pages:
            print("No galaxeye page found!")
            return
        page = pages[0]
        print(f"Targeting Galaxeye page: {page.url}")

        # 1. Dismiss cookie banner / freeze layer
        cookie_res = await page.evaluate("""() => {
            const btn = Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Accept all'));
            if (btn) {
                btn.click();
                return 'Clicked Accept all';
            }
            const freeze = document.querySelector('.cw-cookie-freeze-layer');
            if (freeze) {
                freeze.remove();
                return 'Removed freeze layer';
            }
            return 'No freeze layer';
        }""")
        print("Cookie result:", cookie_res)
        await asyncio.sleep(2)

        # 2. Click 'I'm interested'
        click_res = await page.evaluate("""() => {
            const btn = Array.from(document.querySelectorAll('button, a')).find(b => b.innerText.toLowerCase().includes('interested'));
            if (btn) {
                btn.click();
                return 'Clicked interested: ' + btn.innerText;
            }
            return 'Button not found';
        }""")
        print("Click result:", click_res)
        await asyncio.sleep(5)
        print("Page URL after click:", page.url)

        # Inspect any new inputs or modal
        inputs = await page.evaluate("""() => {
            const list = Array.from(document.querySelectorAll('input, select, textarea, button')).map(el => ({
                tag: el.tagName,
                id: el.id,
                name: el.name,
                type: el.type,
                value: el.value,
                placeholder: el.placeholder,
                text: el.innerText ? el.innerText.trim().substring(0, 40) : '',
                label: el.closest('div.form-group, div, label')?.querySelector('label')?.innerText || ''
            }));
            return {
                title: document.title,
                url: window.location.href,
                elements: list.filter(e => e.type !== 'hidden')
            };
        }""")
        print(f"Current Title: {inputs['title']}")
        print(f"Interactive elements count: {len(inputs['elements'])}")
        for el in inputs['elements']:
            print(el)

if __name__ == '__main__':
    asyncio.run(main())
