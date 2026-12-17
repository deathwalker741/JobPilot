import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        hcap_info = await page.evaluate('''() => {
            return {
                hasHcaptcha: typeof window.hcaptcha !== 'undefined',
                hcaptchaKeys: typeof window.hcaptcha === 'object' ? Object.keys(window.hcaptcha) : null,
                response: typeof window.hcaptcha?.getResponse === 'function' ? window.hcaptcha.getResponse() : null
            };
        }''')
        print("hCaptcha info:", hcap_info)

if __name__ == '__main__':
    asyncio.run(inspect())

