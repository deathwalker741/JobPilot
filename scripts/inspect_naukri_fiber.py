import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'naukri.com' in pg.url]
        page = pages[0]
        
        info = await page.evaluate("""() => {
            const btn = document.getElementById("apply-button") || document.getElementById("company-site-button");
            if (!btn) return 'no btn';
            const key = Object.keys(btn).find(k => k.startsWith('__reactFiber'));
            let fiber = btn[key];
            let props = null;
            while (fiber) {
                if (fiber.memoizedProps) {
                    props = {
                        jobDetails: fiber.memoizedProps.jobDetails ? {
                            title: fiber.memoizedProps.jobDetails.title,
                            companyName: fiber.memoizedProps.jobDetails.companyName,
                            applyRedirectUrl: fiber.memoizedProps.jobDetails.applyRedirectUrl,
                            isApplyUrl: fiber.memoizedProps.jobDetails.isApplyUrl
                        } : null
                    };
                    if (props.jobDetails) break;
                }
                fiber = fiber.return;
            }
            return {
                btnId: btn.id,
                btnText: btn.innerText,
                props: props
            };
        }""")
        print("Apply Button Details:\n", info)

if __name__ == '__main__':
    asyncio.run(main())

