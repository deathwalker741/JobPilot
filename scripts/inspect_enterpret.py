import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        enterpret_url = "https://www.naukri.com/job-listings-founder-s-office-revenue-operations-systems-revops-enterpret-bengaluru-1-to-2-years-061126501608"
        print(f"Navigating to Enterpret: {enterpret_url}...")
        await page.goto(enterpret_url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(3)

        print("Page title:", await page.title())

        # Extract external apply URL from React Fiber
        fiber_data = await page.evaluate('''() => {
            const btn = document.getElementById("company-site-button") || document.getElementById("apply-button");
            if (!btn) return { btn: null };
            const key = Object.keys(btn).find(k => k.startsWith('__reactFiber'));
            let fiber = btn[key];
            while (fiber) {
                if (fiber.memoizedProps?.jobDetails) {
                    const jd = fiber.memoizedProps.jobDetails;
                    return {
                        btnText: btn.innerText.trim(),
                        applyRedirectUrl: jd.applyRedirectUrl,
                        companyApplyUrl: jd.companyApplyUrl,
                        title: jd.title,
                        company: jd.staticCompanyName
                    };
                }
                fiber = fiber.return;
            }
            return { btnText: btn.innerText.trim() };
        }''')
        print("Enterpret fiber data:", fiber_data)

if __name__ == '__main__':
    asyncio.run(inspect())

