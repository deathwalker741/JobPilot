import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        all_fields = await page.evaluate('''() => {
            const list = [];
            document.querySelectorAll('input, select, textarea, button').forEach(el => {
                const label = document.querySelector(`label[for="${el.id}"]`) || el.closest('.field, .form-group, div')?.querySelector('label');
                list.push({
                    id: el.id,
                    name: el.name,
                    tagName: el.tagName,
                    type: el.type,
                    label: label ? label.innerText.replace(/\\s+/g, ' ').trim() : '',
                    visible: el.offsetParent !== null,
                    text: el.innerText ? el.innerText.trim() : el.value
                });
            });
            return list;
        }''')
        print(f"Total elements: {len(all_fields)}")
        for f in all_fields:
            if f['visible'] or f['type'] == 'file':
                print(f"  [{f['tagName']}:{f['type']}] id='{f['id']}' label='{f['label']}' text='{f['text']}'")

if __name__ == '__main__':
    asyncio.run(inspect())

