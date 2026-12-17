import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = context.pages[0]

        questions = await page.evaluate('''() => {
            const list = [];
            document.querySelectorAll('.application-question, .form-group').forEach(q => {
                const label = q.querySelector('.application-label, label')?.innerText.trim() || '';
                const inputs = Array.from(q.querySelectorAll('input, textarea, select')).map(el => ({
                    name: el.name,
                    type: el.type,
                    id: el.id
                }));
                list.push({ label, inputs });
            });
            return list;
        }''')
        print("Questions on Drivetrain form:")
        print(json.dumps(questions, indent=2))

if __name__ == '__main__':
    asyncio.run(inspect())

