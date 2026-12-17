import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        context = browser.contexts[0]
        pages = [pg for pg in context.pages if 'naukri.com' in pg.url]
        page = pages[0]
        user_info = await page.evaluate("""() => {
            const nameEl = document.querySelector('.nI-gNb-drawer__user-name, .user-name, [class*="user-name"]');
            const loginBtn = document.querySelector('#login_Layer, .login-btn');
            return {
                userName: nameEl ? nameEl.innerText : null,
                loginBtnFound: !!loginBtn,
                cookies: document.cookie.substring(0, 300)
            };
        }""")
        print("Naukri Auth Info:", user_info)

if __name__ == '__main__':
    asyncio.run(main())

