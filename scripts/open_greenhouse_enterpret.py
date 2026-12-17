import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        gh_url = "https://job-boards.greenhouse.io/enterpret/jobs/8194486003"
        print(f"Navigating to Greenhouse: {gh_url}...")
        await page.goto(gh_url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(3)

        print("Page Title:", await page.title())
        print("Page URL:", page.url)

        fields = await page.evaluate('''() => {
            const items = [];
            document.querySelectorAll('input, select, textarea').forEach(el => {
                const label = document.querySelector(`label[for="${el.id}"]`) || el.closest('.field, .form-group, div')?.querySelector('label');
                items.push({
                    id: el.id,
                    name: el.name,
                    tagName: el.tagName,
                    type: el.type,
                    label: label ? label.innerText.replace(/\\s+/g, ' ').trim() : '',
                    visible: el.offsetParent !== null,
                    required: el.required
                });
            });
            return items;
        }''')
        print(f"Total fields: {len(fields)}")
        for f in fields:
            print(f"  [{f['tagName']}:{f['type']}] name='{f['name']}' id='{f['id']}' req={f['required']} label='{f['label']}'")

if __name__ == '__main__':
    asyncio.run(inspect())

