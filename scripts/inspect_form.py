import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        form_info = await page.evaluate('''() => {
            const form = document.querySelector('form');
            if (!form) return "No form";
            return {
                id: form.id,
                action: form.action,
                method: form.method,
                btnOnclick: document.getElementById('btn-submit')?.getAttribute('onclick'),
                hcaptchaKey: form.querySelector('[data-sitekey]')?.getAttribute('data-sitekey')
            };
        }''')
        print("Form info:", form_info)

if __name__ == '__main__':
    asyncio.run(inspect())

