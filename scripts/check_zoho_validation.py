import sys
sys.stdout.reconfigure(encoding="utf-8")
import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'galaxeye' in pg.url]
        page = pages[0]
        
        info = await page.evaluate("""() => {
            // Find all error messages or highlighted elements
            const errors = [];
            document.querySelectorAll('.error, .cx-error-msg, .crc-error, .lyteError, [class*="error"], lyte-error, .lyteErrorMessage').forEach(el => {
                if (el.offsetParent !== null && el.innerText.trim()) {
                    errors.push(el.innerText.trim());
                }
            });
            // Find required fields that are empty
            const requiredEmpty = [];
            document.querySelectorAll('[required], [aria-required="true"], [cx-prop-required="true"], [lt-prop-mandatory="true"]').forEach(el => {
                const inp = el.tagName === 'INPUT' ? el : el.querySelector('input');
                if (inp && !inp.value) {
                    requiredEmpty.push(el.getAttribute('data-zcqa') || el.id || inp.name || el.innerText);
                }
            });
            return {
                errors,
                requiredEmpty,
                captchaInputVal: document.querySelector("input[placeholder*='below image']")?.value
            };
        }""")
        print("Live Validation Info:\n", info)

if __name__ == '__main__':
    asyncio.run(main())

