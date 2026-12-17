import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = await context.new_page()
        await page.goto('https://www.naukri.com/job-listings-program-manager-kids-gymnastic-center-north-whitefield-bengaluru-talent-corner-hr-services-bengaluru-1-to-6-years-021126007908')
        await asyncio.sleep(3)
        btn = await page.query_selector('#apply-button, .apply-button')
        btn_text = await btn.inner_text() if btn else 'No button'
        print(f"Button text: '{btn_text}'")
        
        # Check all buttons
        buttons = await page.evaluate("""() => {
            return Array.from(document.querySelectorAll('button')).map(b => b.innerText.trim()).filter(Boolean);
        }""")
        print("All buttons:", buttons)
        await page.close()

if __name__ == '__main__':
    asyncio.run(main())

