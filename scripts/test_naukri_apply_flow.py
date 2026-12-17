import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = await context.new_page()
        
        url = "https://www.naukri.com/job-listings-program-manager-kids-gymnastic-center-north-whitefield-bengaluru-talent-corner-hr-services-bengaluru-1-to-6-years-021126007908"
        await page.goto(url, wait_until="domcontentloaded")
        await asyncio.sleep(4)
        
        # Check if already applied
        text = await page.evaluate("() => document.body.innerText")
        print("Page text snippet:\n", text[:400])
        print("Contains 'already applied':", "already applied" in text.lower())
        
        btn = await page.query_selector("#apply-button, .apply-button")
        if btn:
            print("Apply button text:", await btn.inner_text())
            await btn.click()
            await asyncio.sleep(5)
            
            # Check modal
            modals = await page.evaluate("""() => {
                const drawers = Array.from(document.querySelectorAll('.drawer-wrapper, .chatbot_drawer, .apply-message, [class*="modal"], [class*="drawer"]')).map(d => ({
                    cls: d.className,
                    text: d.innerText.substring(0, 300)
                }));
                return drawers;
            }""")
            print("Drawers / Modals after click:\n", modals)
            
            # Check full text
            text_after = await page.evaluate("() => document.body.innerText")
            print("Text after click snippet:\n", text_after[:500])

if __name__ == '__main__':
    asyncio.run(main())

