import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        closure_info = await page.evaluate('''() => {
            const btn = document.getElementById("company-site-button");
            const key = Object.keys(btn).find(k => k.startsWith('__reactFiber'));
            let fiber = btn[key];
            const props = [];
            while (fiber) {
                if (fiber.memoizedProps) {
                    props.push({
                        tag: fiber.tag,
                        type: typeof fiber.type === 'string' ? fiber.type : fiber.type?.name || 'Component',
                        props: Object.keys(fiber.memoizedProps).reduce((acc, k) => {
                            const val = fiber.memoizedProps[k];
                            if (typeof val === 'string' || typeof val === 'number' || typeof val === 'boolean') {
                                acc[k] = val;
                            } else if (typeof val === 'object' && val !== null) {
                                acc[k] = Object.keys(val);
                            }
                            return acc;
                        }, {})
                    });
                }
                fiber = fiber.return;
            }
            return props.slice(0, 10);
        }''')
        print("Ancestor props:\n", json.dumps(closure_info, indent=2))

if __name__ == '__main__':
    asyncio.run(inspect())

