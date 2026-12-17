import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        print("Navigating to https://vahan.co/careers...")
        await page.goto("https://vahan.co/careers", wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(3)

        print("Title:", await page.title())
        print("URL:", page.url)

        links = await page.evaluate('''() => {
            return Array.from(document.querySelectorAll('a')).map(a => ({
                text: a.innerText.trim(),
                href: a.href
            })).filter(a => a.text || a.href.includes('job') || a.href.includes('career'));
        }''')
        print(f"Total relevant links: {len(links)}")
        for l in links:
            if any(k in l['text'].lower() or k in l['href'].lower() for k in ['founder', 'program', 'associate', 'job', 'position', 'open']):
                print(" ", l)

if __name__ == '__main__':
    asyncio.run(inspect())

