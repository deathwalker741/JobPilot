import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        hcap_frames = await page.evaluate('''() => {
            const frames = Array.from(document.querySelectorAll('iframe[src*="hcaptcha"], div[class*="hcaptcha"]'));
            return frames.map(f => {
                const rect = f.getBoundingClientRect();
                return {
                    tag: f.tagName,
                    src: f.src || null,
                    width: rect.width,
                    height: rect.height,
                    top: rect.top,
                    left: rect.left,
                    vis: f.offsetParent !== null,
                    style: f.getAttribute('style')
                };
            });
        }''')
        print("hCaptcha elements in DOM:")
        print(json.dumps(hcap_frames, indent=2))

if __name__ == '__main__':
    asyncio.run(inspect())

