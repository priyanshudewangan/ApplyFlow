import asyncio
import os
from dotenv import load_dotenv
from playwright.async_api import async_playwright

load_dotenv()

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        
        email = os.getenv("INTERNSHALA_EMAIL")
        password = os.getenv("INTERNSHALA_PASSWORD")
        
        print("Goto login...")
        await page.goto("https://internshala.com/login/student")
        await page.wait_for_timeout(2000)
        
        print(f"Filling email: {email}")
        await page.fill('input[name="email"]', email)
        await page.fill('input[name="password"]', password)
        await page.click('button[type="submit"]')
        
        await page.wait_for_timeout(5000)
        print("URL after login:", page.url)
        await page.screenshot(path="internshala_debug.png", full_page=True)
        
        await browser.close()

asyncio.run(main())
