import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'galaxeye' in pg.url]
        page = pages[0]
        
        print("Clicking lyte-button#cw-submit-btn...")
        # Scroll to button and click
        await page.evaluate("""() => {
            const btn = document.querySelector('lyte-button#cw-submit-btn');
            if (btn) {
                btn.scrollIntoView();
                btn.click();
            }
        }""")
        await asyncio.sleep(6)
        
        # Check current state
        res = await page.evaluate("""() => {
            const errors = Array.from(document.querySelectorAll('.error, .cx-error-msg, .crc-error, .lyteError, [class*="error"]')).map(e => e.innerText.trim()).filter(Boolean);
            const submitBtn = document.querySelector('lyte-button#cw-submit-btn');
            return {
                url: window.location.href,
                bodySnippet: document.body.innerText.substring(0, 600),
                errors: errors,
                submitBtnPresent: !!submitBtn
            };
        }""")
        print(f"URL: {res['url']}")
        print(f"Submit button present: {res['submitBtnPresent']}")
        print(f"Errors: {res['errors']}")
        print(f"Body snippet:\n{res['bodySnippet']}")

if __name__ == '__main__':
    asyncio.run(main())

