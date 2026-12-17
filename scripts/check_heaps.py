import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'heaps' in pg.url]
        if not pages:
            print("No heaps page found!")
            return
        page = pages[0]
        res = await page.evaluate("""() => {
            const section = document.querySelector('#jobs');
            const iframes = Array.from(document.querySelectorAll('iframe')).map(f => f.src);
            return {
                sectionFound: !!section,
                sectionHTML: section ? section.innerHTML.substring(0, 1000) : '',
                sectionText: section ? section.innerText.substring(0, 1000) : '',
                iframes: iframes
            };
        }""")
        print("Section found:", res['sectionFound'])
        print("Iframes:", res['iframes'])
        print("Section Text:\n", res['sectionText'])
        print("Section HTML:\n", res['sectionHTML'][:500])

if __name__ == '__main__':
    asyncio.run(main())

