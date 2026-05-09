import asyncio
from playwright.async_api import async_playwright

async def main():
    print("starting playwright...")
    pw = await async_playwright().start()
    print("launching chromium...")
    browser = await pw.chromium.launch(headless=True)
    print("launched.")
    await browser.close()
    await pw.stop()

if __name__ == "__main__":
    asyncio.run(main())
