import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        fiber_info = await page.evaluate('''() => {
            const btn = document.getElementById("company-site-button");
            const key = Object.keys(btn).find(k => k.startsWith('__reactFiber') || k.startsWith('__reactProps'));
            if (!key) return "No react key found";
            const props = btn[key];
            return {
                key: key,
                hasOnClick: typeof props?.onClick === 'function' || typeof props?.memoizedProps?.onClick === 'function',
                memoizedProps: Object.keys(props?.memoizedProps || props || {})
            };
        }''')
        print("Fiber info:", fiber_info)

if __name__ == '__main__':
    asyncio.run(inspect())

