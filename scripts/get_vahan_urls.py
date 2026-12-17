import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        urls = await page.evaluate('''() => {
            const btn = document.getElementById("company-site-button");
            const key = Object.keys(btn).find(k => k.startsWith('__reactFiber'));
            let fiber = btn[key];
            while (fiber) {
                if (fiber.memoizedProps?.jobDetails) {
                    const jd = fiber.memoizedProps.jobDetails;
                    return {
                        applyRedirectUrl: jd.applyRedirectUrl,
                        companyApplyUrl: jd.companyApplyUrl,
                        staticUrl: jd.staticUrl,
                        jobId: jd.jobId
                    };
                }
                fiber = fiber.return;
            }
            return null;
        }''')
        print("Vahan Apply URLs from Fiber:", json.dumps(urls, indent=2))

if __name__ == '__main__':
    asyncio.run(inspect())

