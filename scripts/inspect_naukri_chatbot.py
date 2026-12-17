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
            print("Clicking #apply-button...")
            await btn.click()
            print("Waiting 8 seconds for chatbot workflow to render...")
            await asyncio.sleep(8)
            
            # Inspect all chatbot elements
            cb_info = await page.evaluate("""() => {
                const chatbotContainers = Array.from(document.querySelectorAll('[class*="chatbot"], [class*="Chatbot"], [class*="drawer"], [class*="Drawer"], [id*="chatbot"], [id*="Chatbot"], .bot-container')).map(el => ({
                    tag: el.tagName,
                    cls: el.className,
                    id: el.id,
                    text: el.innerText.substring(0, 300).replace(/\\n+/g, ' ')
                }));
                const allInputs = Array.from(document.querySelectorAll('input:not([type="hidden"]), button')).map(el => ({
                    tag: el.tagName,
                    type: el.type,
                    text: el.innerText.trim(),
                    placeholder: el.placeholder
                })).filter(el => el.text || el.placeholder);
                return {
                    chatbotContainers,
                    allInputs
                };
            }""")
            print("Chatbot containers count:", len(cb_info['chatbotContainers']))
            for c in cb_info['chatbotContainers']:
                print("  ->", c)
            print("\nInputs/Buttons count:", len(cb_info['allInputs']))
            for i in cb_info['allInputs']:
                if any(k in i['text'].lower() for k in ("apply", "save", "submit", "yes", "no", "experience")):
                    print("  ->", i)
                    
        await page.close()

if __name__ == '__main__':
    asyncio.run(main())

