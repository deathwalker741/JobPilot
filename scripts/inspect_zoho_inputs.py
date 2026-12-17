import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'galaxeye' in pg.url]
        page = pages[0]
        
        info = await page.evaluate("""() => {
            const inputs = Array.from(document.querySelectorAll("input:not([type='hidden']), select, textarea"));
            return inputs.map(inp => {
                let curr = inp;
                let path = [];
                for (let i = 0; i < 5 && curr; i++) {
                    path.push(curr.tagName + (curr.className ? '.' + curr.className.split(' ').join('.') : ''));
                    curr = curr.parentElement;
                }
                
                // Find nearest text or label
                let parent = inp.parentElement;
                let labelText = '';
                for (let i = 0; i < 4 && parent; i++) {
                    const txt = parent.innerText ? parent.innerText.trim() : '';
                    if (txt && txt.length < 100) {
                        labelText = txt;
                        break;
                    }
                    parent = parent.parentElement;
                }
                
                return {
                    name: inp.name,
                    id: inp.id,
                    type: inp.type,
                    placeholder: inp.placeholder,
                    labelText: labelText.replace(/\\n+/g, ' | '),
                    hierarchy: path.join(' < ')
                };
            });
        }""")
        print(f"Total inputs: {len(info)}")
        for idx, item in enumerate(info):
            print(f"[{idx}] Name: '{item['name']}' | Type: '{item['type']}' | Label: '{item['labelText']}'")

if __name__ == '__main__':
    asyncio.run(main())

