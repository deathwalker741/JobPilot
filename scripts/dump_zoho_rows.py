import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'galaxeye' in pg.url]
        page = pages[0]
        
        info = await page.evaluate("""() => {
            const results = [];
            // Get all labels or field containers
            document.querySelectorAll('lyte-field, [class*="form-group"], [class*="field-row"], tr').forEach(row => {
                const text = row.innerText.trim();
                const inputs = Array.from(row.querySelectorAll('input:not([type="hidden"]), select, textarea, lyte-dropdown')).map(i => ({
                    tag: i.tagName,
                    name: i.getAttribute('name'),
                    id: i.id,
                    type: i.getAttribute('type'),
                    placeholder: i.getAttribute('placeholder')
                }));
                if (inputs.length > 0) {
                    results.push({
                        text_snippet: text.substring(0, 100).replace(/\\n+/g, ' | '),
                        inputs: inputs
                    });
                }
            });
            return results;
        }""")
        for idx, item in enumerate(info):
            print(f"[{idx}] {item['text_snippet']}")
            for inp in item['inputs']:
                print(f"     -> {inp}")

if __name__ == '__main__':
    asyncio.run(main())

