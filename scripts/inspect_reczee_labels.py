import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        data = await page.evaluate('''() => {
            const list = [];
            document.querySelectorAll('.MuiFormControl-root, .form-group, div').forEach(el => {
                const label = el.querySelector('label')?.innerText.trim();
                const input = el.querySelector('input, textarea, select');
                if (label && input) {
                    list.push({
                        label: label,
                        name: input.name,
                        id: input.id,
                        type: input.type,
                        required: input.required,
                        placeholder: input.placeholder
                    });
                }
            });
            // Also get all headings and descriptions
            const textSnippets = Array.from(document.querySelectorAll('h1, h2, h3, h4, p, span')).filter(el => {
                const t = el.innerText.trim();
                return t.toLowerCase().includes('video') || t.toLowerCase().includes('ctc') || t.toLowerCase().includes('notice') || t.toLowerCase().includes('lakh');
            }).map(el => el.innerText.trim());
            return { formControls: list, snippets: textSnippets.slice(0, 10) };
        }''')
        print(json.dumps(data, indent=2))

if __name__ == '__main__':
    asyncio.run(inspect())

