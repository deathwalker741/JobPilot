import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'heaps' in pg.url]
        page = pages[0]
        
        url = "https://docs.google.com/forms/d/e/1FAIpQLSfhnuhewqWE3rCzrCOdhB9nFpwMIZ43cG6ECw7i8Pfid97AHw/viewform"
        print(f"Navigating to {url}...")
        await page.goto(url, wait_until="domcontentloaded")
        await asyncio.sleep(3)
        
        print("Page Title:", await page.title())
        form_info = await page.evaluate("""() => {
            const heading = document.querySelector('div[role="heading"]') ? document.querySelector('div[role="heading"]').innerText : '';
            const questions = Array.from(document.querySelectorAll('div[role="listitem"]')).map(q => {
                const title = q.querySelector('div[role="heading"], span.M7eMe') ? q.querySelector('div[role="heading"], span.M7eMe').innerText.trim() : '';
                const inputs = Array.from(q.querySelectorAll('input, textarea')).map(i => ({
                    type: i.type,
                    ariaLabel: i.getAttribute('aria-label'),
                    ariaLabelledBy: i.getAttribute('aria-labelledby')
                }));
                return { title, inputs };
            });
            return {
                title: document.title,
                heading: heading,
                bodySnippet: document.body.innerText.substring(0, 600),
                questions: questions
            };
        }""")
        print(f"Heading: {form_info['heading']}")
        print(f"Total questions: {len(form_info['questions'])}")
        for idx, q in enumerate(form_info['questions']):
            print(f"[{idx}] {q['title']}")
            print(f"     Inputs: {q['inputs']}")

if __name__ == '__main__':
    asyncio.run(main())

