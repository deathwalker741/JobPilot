import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = browser.contexts[0].pages[1]

        status = await page.evaluate('''() => {
            const vals = {};
            document.querySelectorAll('input, select').forEach(el => {
                if (el.offsetParent !== null && (el.value || el.id)) {
                    const label = document.querySelector('label[for=\"' + el.id + '\"]') || el.closest('tr')?.querySelector('label') || el.closest('div')?.querySelector('label');
                    const labelText = label ? label.innerText.replace(/\\s+/g, ' ').trim() : el.id;
                    vals[labelText] = el.value;
                }
            });
            // check for any active error messages on the page
            const errors = [];
            document.querySelectorAll('.error, [class*=\"error\"], [id*=\"error\"]').forEach(el => {
                if (el.offsetParent !== null && el.innerText.trim()) {
                    errors.push(el.innerText.trim());
                }
            });
            return { vals, errors };
        }''')
        print("FORM FIELDS SUMMARY:")
        print(json.dumps(status["vals"], indent=2))
        print("ACTIVE ERRORS:")
        print(json.dumps(status["errors"], indent=2))

if __name__ == '__main__':
    asyncio.run(inspect())

