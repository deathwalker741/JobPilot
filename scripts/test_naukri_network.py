import sys
sys.stdout.reconfigure(encoding="utf-8")
import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = await context.new_page()
        await page.goto('https://www.naukri.com/job-listings-program-manager-kids-gymnastic-center-north-whitefield-bengaluru-talent-corner-hr-services-bengaluru-1-to-6-years-021126007908')
        await asyncio.sleep(3)
        
        # Check network requests triggered by clicking apply-button
        page.on("request", lambda r: print(f"REQ: {r.method} {r.url[:80]}"))
        page.on("response", lambda r: print(f"RESP: {r.status} {r.url[:80]}"))
        
        btn = await page.query_selector("#apply-button")
        if btn:
            print("Clicking #apply-button...")
            await btn.click()
            await asyncio.sleep(5)
            
        print("Page URL after click:", page.url)
        await page.close()

if __name__ == '__main__':
    asyncio.run(main())

