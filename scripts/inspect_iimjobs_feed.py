import asyncio
from playwright.async_api import async_playwright

async def inspect_feed():
    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = await b.contexts[0].new_page()
        await page.goto('https://www.iimjobs.com/search/strategy-jobs', wait_until='domcontentloaded', timeout=25000)
        await asyncio.sleep(4)
        data = await page.evaluate('''() => {
            const links = Array.from(document.querySelectorAll('a[href*="/j/"]')).slice(0, 15).map(a => ({
                text: (a.innerText || '').trim(),
                href: a.href,
                cardText: (a.closest('div[class*="job"], div[class*="card"], li, article')?.innerText || '').substring(0, 250)
            }));
            return { url: location.href, count: links.length, links };
        }''')
        print("Search URL:", data["url"], "Found job links:", data["count"])
        for l in data["links"][:5]:
            print(" -", l["text"], "|", l["href"])
        if data["links"]:
            first_url = data["links"][0]["href"]
            await page.goto(first_url, wait_until='domcontentloaded', timeout=25000)
            await asyncio.sleep(3)
            job_dom = await page.evaluate('''() => {
                const btns = Array.from(document.querySelectorAll('button, a')).filter(b => /apply/i.test(b.innerText || '')).map(b => ({
                    tag: b.tagName, id: b.id, cls: b.className, text: b.innerText.trim(), href: b.href || ''
                }));
                return { url: location.href, btns, snippet: document.body.innerText.substring(0, 600) };
            }''')
            print("\nJob Detail URL:", job_dom["url"])
            print("Apply buttons:", job_dom["btns"])
        await page.close()

asyncio.run(inspect_feed())

