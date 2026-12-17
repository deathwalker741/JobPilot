import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        requests = []
        page.on("request", lambda r: requests.append((r.method, r.url, r.post_data)))
        page.on("response", lambda res: print(f"Response: {res.status} {res.url[:100]}"))

        print("Clicking #company-site-button...")
        await page.click('#company-site-button')
        await asyncio.sleep(4)

        print(f"Captured {len(requests)} requests:")
        for m, u, pd in requests:
            print(f"  {m} {u} (data: {pd[:100] if pd else 'none'})")

if __name__ == '__main__':
    asyncio.run(inspect())

