import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto("https://www.linkedin.com/jobs/search/?keywords=frontend%20developer&location=India")
        await page.wait_for_timeout(3000)
        titles = await page.locator(".base-search-card__title").all_inner_texts()
        companies = await page.locator(".base-search-card__subtitle").all_inner_texts()
        urls = await page.locator(".base-card__full-link").evaluate_all("els => els.map(e => e.href)")
        print(f"Titles: {len(titles)}, Companies: {len(companies)}, URLs: {len(urls)}")
        if titles: print(titles[0], companies[0], urls[0] if urls else "No URL")
        await browser.close()

asyncio.run(main())
