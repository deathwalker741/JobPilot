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
            
            html = await page.evaluate("""() => {
                const el = document.querySelector('._chatBotContainer') || document.querySelector('.chatbot_Drawer');
                return el ? el.innerHTML : 'no chatbot';
            }""")
            with open("data/master/naukri_chatbot.html", "w", encoding="utf-8") as f:
                f.write(html)
            print("Saved naukri_chatbot.html, length:", len(html))
            
        await page.close()

if __name__ == '__main__':
    asyncio.run(main())

