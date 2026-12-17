import sys
sys.stdout.reconfigure(encoding="utf-8")
import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = await context.new_page()
        url = 'https://www.naukri.com/job-listings-program-manager-kids-gymnastic-center-north-whitefield-bengaluru-talent-corner-hr-services-bengaluru-1-to-6-years-021126007908'
        await page.goto(url, wait_until="domcontentloaded")
        await asyncio.sleep(2)
        
        salary_info = await page.evaluate("""() => {
            const salEl = document.querySelector('.salary, [class*="salary"], [class*="Salary"], .styles_salary-info__') || 
                          Array.from(document.querySelectorAll('span, div')).find(el => (el.innerText || '').includes('Lacs P.A.') || (el.innerText || '').includes('Not Disclosed'));
            return {
                text: salEl ? salEl.innerText.trim() : null,
                className: salEl ? salEl.className : null,
                headerSnippet: document.querySelector('.top-row, .jd-header-comp-name, .styles_jhc__header__')?.parentElement?.innerText?.substring(0, 400)
            };
        }""")
        print("Salary info on Naukri:", salary_info)
        await page.close()

if __name__ == '__main__':
    asyncio.run(main())

