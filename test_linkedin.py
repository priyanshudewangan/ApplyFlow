import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto("https://www.linkedin.com/login")
        await page.wait_for_timeout(2000)
        content = await page.content()
        with open("linkedin_login.html", "w") as f:
            f.write(content)
        await page.screenshot(path="linkedin_login.png", full_page=True)
        await browser.close()

asyncio.run(main())
