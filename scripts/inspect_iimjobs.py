import asyncio
from playwright.async_api import async_playwright

async def login_and_inspect():
    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        page = await b.contexts[0].new_page()
        await page.goto('https://www.iimjobs.com/login', wait_until='domcontentloaded', timeout=25000)
        await asyncio.sleep(2)

        pwd_mode_btn = await page.query_selector("button:has-text('Use Password to Login')")
        if pwd_mode_btn:
            await pwd_mode_btn.click()
            await asyncio.sleep(2)

        inputs = await page.evaluate('''() => Array.from(document.querySelectorAll('input')).map(i => ({
            type: i.type, name: i.name, id: i.id, placeholder: i.placeholder
        }))''')
        print("Password mode inputs:", inputs)

        email_inp = await page.query_selector("input[type='email'], input[name='email'], input[placeholder*='Email' i], input#lotus-input")
        pwd_inp = await page.query_selector("input[type='password'], input[name='password']")
        if email_inp and pwd_inp:
            await email_inp.fill("your.alt.email@example.com")
            await pwd_inp.fill("YOUR_PASSWORD_IN_ENV")
            submit_btn = await page.query_selector("button[type='submit'], button:has-text('Login'), button:has-text('Sign In')")
            if submit_btn:
                await submit_btn.click()
                await asyncio.sleep(5)
        print("Post-login URL:", page.url)
        print("Post-login snippet:", (await page.evaluate("() => document.body.innerText"))[:300])
        await page.close()

asyncio.run(login_and_inspect())
