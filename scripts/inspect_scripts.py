import asyncio
import json
import re
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        script_urls = await page.evaluate('''() => {
            const urls = [];
            document.querySelectorAll('script').forEach(s => {
                const text = s.innerText;
                if (text && (text.includes('companySite') || text.includes('applyUrl') || text.includes('vahan'))) {
                    const match = text.match(/https?:\\/\\/[^"\\'\\s]+(?:lever|greenhouse|workday|ashby|smartrecruiters|keka|pyjama|darwinbox|vahan)[^"\\'\\s]*/gi);
                    if (match) urls.push(...match);
                }
            });
            return urls;
        }''')
        print("Script URLs:", script_urls)

        # Also let's inspect the onClick fiber more deeply: what does `j(e, t)` do?
        scope_info = await page.evaluate('''() => {
            const btn = document.getElementById("company-site-button");
            const key = Object.keys(btn).find(k => k.startsWith('__reactFiber'));
            let fiber = btn[key];
            const props = [];
            while (fiber) {
                if (fiber.memoizedProps) {
                    const p = fiber.memoizedProps;
                    for (const k in p) {
                        if (typeof p[k] === 'string' && (p[k].startsWith('http') || p[k].includes('vahan'))) {
                            props.push({ key: k, val: p[k] });
                        }
                    }
                }
                fiber = fiber.return;
            }
            return props;
        }''')
        print("Fiber URL props in ancestors:", scope_info)

if __name__ == '__main__':
    asyncio.run(inspect())

