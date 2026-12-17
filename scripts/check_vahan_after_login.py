import asyncio
from playwright.async_api import async_playwright

async def inspect_vahan():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "naukri" in p.url.lower()][0]

        vahan_url = "https://www.naukri.com/job-listings-associate-program-manager-founders-office-vahan-inc-bengaluru-1-to-3-years-150126502090"
        print(f"Navigating to {vahan_url}...")
        await page.goto(vahan_url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(3)

        print("Page title:", await page.title())

        # Check all apply buttons
        btns = await page.evaluate('''() => {
            const res = [];
            document.querySelectorAll('button, a, span, div').forEach(el => {
                const t = (el.innerText || '').trim();
                if (t === 'Apply' || t === 'Apply on company site' || t.toLowerCase().includes('already applied')) {
                    const rect = el.getBoundingClientRect();
                    res.push({
                        tag: el.tagName,
                        id: el.id,
                        cls: el.className,
                        text: t,
                        visible: el.offsetParent !== null && rect.width > 0,
                        width: rect.width,
                        height: rect.height,
                        href: el.getAttribute('href')
                    });
                }
            });
            return res;
        }''')
        print("Visible apply elements:", [b for b in btns if b['visible']])

if __name__ == '__main__':
    asyncio.run(inspect_vahan())

