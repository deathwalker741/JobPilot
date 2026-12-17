import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = await context.new_page()
        await page.goto('https://www.naukri.com/job-listings-program-manager-kids-gymnastic-center-north-whitefield-bengaluru-talent-corner-hr-services-bengaluru-1-to-6-years-021126007908')
        await asyncio.sleep(3)
        
        btn = await page.query_selector('#apply-button')
        if btn:
            print("Clicking #apply-button...")
            await btn.click()
            await asyncio.sleep(4)
            
            # Check what popped up
            popups = await page.evaluate("""() => {
                const visiblePopups = [];
                document.querySelectorAll('.drawer, .modal, .chatbot_drawer, .layer, .login-layer, [class*="drawer"], [class*="modal"], [class*="popup"]').forEach(el => {
                    if (el.offsetParent !== null && el.innerText.trim()) {
                        visiblePopups.push({
                            className: el.className,
                            text: el.innerText.substring(0, 200).replace(/\\n+/g, ' ')
                        });
                    }
                });
                return visiblePopups;
            }""")
            print(f"Visible popups/drawers: {len(popups)}")
            for p in popups:
                print(p)
                
        await page.close()

if __name__ == '__main__':
    asyncio.run(main())

