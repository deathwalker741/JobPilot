import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        info = await page.evaluate('''() => {
            const errors = [];
            document.querySelectorAll('.error, .alert, [class*="error"], [class*="alert"]').forEach(el => {
                if (el.offsetParent !== null && el.innerText.trim()) {
                    errors.push({ cls: el.className, text: el.innerText.trim() });
                }
            });
            // check any visible modal / dialog
            const modals = [];
            document.querySelectorAll('[role="dialog"], .modal, iframe').forEach(el => {
                if (el.offsetParent !== null) {
                    modals.push({ tag: el.tagName, id: el.id, src: el.src || null, cls: el.className });
                }
            });
            // check button text
            const btn = document.getElementById("btn-submit");
            return {
                errors,
                modals,
                btnText: btn ? btn.innerText.trim() : null,
                btnDisabled: btn ? btn.disabled : null
            };
        }''')
        print("Page state after submit click:")
        print(json.dumps(info, indent=2))

if __name__ == '__main__':
    asyncio.run(inspect())

