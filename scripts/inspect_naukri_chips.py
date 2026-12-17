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
        
        btn = await page.query_selector("#apply-button")
        if btn:
            await btn.click()
            await asyncio.sleep(7)
            
            chips = await page.evaluate("""() => {
                const drawer = document.querySelector('._chatBotContainer, .chatbot_Drawer');
                if (!drawer) return 'no drawer';
                const items = Array.from(drawer.querySelectorAll('button, li, span, div.chip, [class*="chip"], [class*="option"], [class*="item"]')).map(el => ({
                    tag: el.tagName,
                    cls: el.className,
                    text: el.innerText ? el.innerText.trim() : ''
                })).filter(el => el.text && el.text.length < 50);
                return items;
            }""")
            print("Chatbot Interactive Chips:\n", chips)
            
        await page.close()

if __name__ == '__main__':
    asyncio.run(main())

