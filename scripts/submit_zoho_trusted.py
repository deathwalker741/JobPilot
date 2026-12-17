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
        
        print("Clicking #cw-submit-btn button with trusted Playwright click...")
        btn = await page.query_selector("#cw-submit-btn button, #cw-submit-btn")
        if btn:
            await btn.scroll_into_view_if_needed()
            await asyncio.sleep(1)
            await btn.click()
            print("Dispatched trusted click!")
            await asyncio.sleep(8)
        
        body = await page.evaluate("() => document.body.innerText")
        url = page.url
        print(f"URL: {url}")
        print(f"Body snippet (last 600 chars):\n{body[-600:]}")
        
        submitted = any(w in body.lower() for w in ["thank you", "application submitted", "received your application", "successfully"])
        print(f"Confirmed Submitted: {submitted}")

if __name__ == '__main__':
    asyncio.run(main())

