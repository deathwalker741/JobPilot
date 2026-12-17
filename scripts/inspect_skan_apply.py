import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = b.contexts[0]
        # Find skan apply tab
        page = None
        for p_curr in context.pages:
            if "applyjob" in p_curr.url.lower():
                page = p_curr
                break
        if not page:
            print("Apply job tab not found!")
            return

        print("Found Keka apply tab:", page.url)
        fields = await page.evaluate('''() => {
            const list = [];
            document.querySelectorAll('input, select, textarea').forEach(el => {
                const label = document.querySelector(`label[for="${el.id}"]`) || el.closest('.form-group, div')?.querySelector('label');
                list.push({
                    id: el.id,
                    name: el.name,
                    tagName: el.tagName,
                    type: el.type,
                    label: label ? label.innerText.replace(/\\s+/g, ' ').trim() : '',
                    visible: el.offsetParent !== null
                });
            });
            return list;
        }''')
        print("Keka apply fields count:", len(fields))
        for f in fields:
            if f['visible'] or f['type'] == 'file':
                print(f"  [{f['tagName']}:{f['type']}] id='{f['id']}' name='{f['name']}' label='{f['label']}'")

if __name__ == '__main__':
    asyncio.run(inspect())

