import asyncio
import json
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        page = [p for p in context.pages if "vahan" in p.url.lower()][0]

        next_data = await page.evaluate('''() => {
            const data = window.__NEXT_DATA__;
            if (!data) return "No __NEXT_DATA__";
            // search for applyUrl or externalApplyUrl or similar
            const str = JSON.stringify(data);
            const matches = [];
            const regex = /(https?:\\/\\/[^"\\s\\}]+(?:lever|greenhouse|workday|ashby|smartrecruiters|keka|pyjama|darwinbox|vahan)[^"\\s\\}]*)/gi;
            let m;
            while ((m = regex.exec(str)) !== null) {
                matches.push(m[1]);
            }
            return {
                pagePropsKeys: Object.keys(data.props?.pageProps || {}),
                jobDetails: data.props?.pageProps?.jobDetails ? Object.keys(data.props.pageProps.jobDetails) : null,
                applyUrl: data.props?.pageProps?.jobDetails?.applyUrl || data.props?.pageProps?.jobDetails?.externalApplyUrl || data.props?.pageProps?.jobDetails?.companySiteUrl || null,
                matches: matches
            };
        }''')
        print("Next.js Data:", json.dumps(next_data, indent=2))

if __name__ == '__main__':
    asyncio.run(inspect())

