"""
Stealth browsing utilities.
Provides human-like browser interaction, anti-detection measures,
persistent sessions, and failure screenshot capture.
"""
import asyncio
import os
import random
from datetime import datetime

from playwright.async_api import async_playwright, Page, BrowserContext
from playwright_stealth import Stealth

from utils import config
from utils.logger import get_logger

log = get_logger("stealth")

# ── User Agent & Viewport Rotation ─────────────────────────

_user_agents = config.get("stealth.user_agents", [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
])
_viewports = config.get("stealth.viewports", [{"width": 1280, "height": 800}])

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SESSION_DIR = os.path.join(BASE_DIR, "data", "browser_sessions")


def _random_ua() -> str:
    return random.choice(_user_agents)


def _random_viewport() -> dict:
    vp = random.choice(_viewports)
    return {
        "width": vp["width"] + random.randint(-20, 20),
        "height": vp["height"] + random.randint(-10, 10),
    }


# ── Delay Utilities ────────────────────────────────────────

async def human_delay(min_ms: int = None, max_ms: int = None):
    """Sleep for a random duration to simulate human behavior."""
    if min_ms is None:
        min_ms = config.get("delays.between_fields_min", 300)
    if max_ms is None:
        max_ms = config.get("delays.between_fields_max", 800)
    delay = random.uniform(min_ms, max_ms) / 1000.0
    await asyncio.sleep(delay)


async def human_type(page_or_locator, text: str):
    """Type text character by character with random delays."""
    char_min = config.get("delays.typing_char_min", 30)
    char_max = config.get("delays.typing_char_max", 120)
    for char in text:
        await page_or_locator.press(char)
        delay = random.uniform(char_min, char_max) / 1000.0
        await asyncio.sleep(delay)


async def human_click(page: Page, locator):
    """Move mouse to element then click with natural delay."""
    try:
        box = await locator.bounding_box()
        if box:
            x = box["x"] + random.uniform(box["width"] * 0.2, box["width"] * 0.8)
            y = box["y"] + random.uniform(box["height"] * 0.2, box["height"] * 0.8)
            await page.mouse.move(x, y, steps=random.randint(5, 15))
            await human_delay(100, 300)
            await page.mouse.click(x, y)
        else:
            await locator.click()
    except Exception:
        await locator.click()


# ── Browser Creation ───────────────────────────────────────

async def create_stealth_browser(platform: str = "default"):
    """
    Create a stealth browser with a PERSISTENT user data directory.
    
    This means cookies, localStorage, and login sessions survive
    between runs. Log in manually once → never need to again.
    
    Returns (playwright_instance, browser, context, page).
    """
    headless = config.get("stealth.headless", False)
    viewport = _random_viewport()
    ua = _random_ua()

    # Create persistent session directory per platform
    user_data_dir = os.path.join(SESSION_DIR, platform)
    os.makedirs(user_data_dir, exist_ok=True)

    log.debug(f"Launching browser — UA: {ua[:50]}... Session: {platform}")

    stealth_obj = Stealth()
    pw = await async_playwright().start()

    # Use launch_persistent_context for cookie/session persistence
    context = await pw.chromium.launch_persistent_context(
        user_data_dir=user_data_dir,
        headless=headless,
        user_agent=ua,
        viewport=viewport,
        locale="en-US",
        timezone_id="Asia/Kolkata",
        color_scheme="light",
        args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--no-first-run",
            "--no-default-browser-check",
        ],
    )

    # Persistent contexts start with one page
    page = context.pages[0] if context.pages else await context.new_page()

    # Apply stealth
    await stealth_obj.apply_stealth_async(page)

    log.info("✅ Stealth browser launched successfully")
    # Return None for browser since persistent context IS the browser+context
    return pw, None, context, page


# ── Navigation ─────────────────────────────────────────────

async def safe_goto(page: Page, url: str, wait_state: str = "domcontentloaded"):
    """Navigate to URL with pre-delay and error handling, including retries for timeouts."""
    await human_delay(
        config.get("delays.page_load_min", 1500),
        config.get("delays.page_load_max", 3000),
    )
    try:
        # Increase default timeout to 60 seconds
        await page.goto(url, wait_until=wait_state, timeout=60000)
    except Exception as e:
        if "Timeout" in str(e):
            log.warning(f"   ⏳ Timeout reached for {url}, retrying with looser wait state...")
            try:
                # Fallback to commit state which doesn't wait for DOM to fully load
                await page.goto(url, wait_until="commit", timeout=60000)
                await human_delay(1000, 2000) # Give it a second to render
                return
            except Exception as retry_e:
                log.warning(f"⚠️  Retry Navigation to {url} failed: {retry_e}")
                raise retry_e
        else:
            log.warning(f"⚠️  Navigation to {url} failed: {e}")
            raise


# ── CAPTCHA / Checkpoint ──────────────────────────────────

async def check_and_handle_captcha(page: Page):
    """
    Detect CAPTCHA or security checkpoint and pause for human intervention.
    Checks for: reCAPTCHA iframes, challenge URLs, visible CAPTCHA elements.
    """
    from aioconsole import ainput

    captcha_detected = False

    # 1. URL-based detection
    url_lower = page.url.lower()
    if any(word in url_lower for word in ["checkpoint", "challenge", "captcha", "verify"]):
        captcha_detected = True

    # 2. reCAPTCHA iframe detection (v2 visible challenge)
    if not captcha_detected:
        try:
            recaptcha_selectors = [
                "iframe[src*='recaptcha']",
                "iframe[src*='captcha']",
                "iframe[title*='reCAPTCHA']",
                ".g-recaptcha",
                "#captcha",
                "[data-sitekey]",
            ]
            for sel in recaptcha_selectors:
                count = await page.locator(sel).count()
                if count > 0:
                    captcha_detected = True
                    break
        except Exception:
            pass

    # 3. Check for error messages indicating CAPTCHA failure
    if not captcha_detected:
        try:
            page_text = await page.inner_text("body")
            captcha_phrases = [
                "prove you're not a robot",
                "security verification",
                "complete the captcha",
                "human verification",
            ]
            for phrase in captcha_phrases:
                if phrase.lower() in page_text.lower():
                    captcha_detected = True
                    break
        except Exception:
            pass

    if captcha_detected:
        log.warning("⚠️  CAPTCHA / security checkpoint detected!")
        log.info("   👉 Please solve it in the browser window.")
        await ainput("   Press ENTER after you've solved it: ")
        log.info("   Resuming...")


async def wait_for_manual_login(page: Page, success_indicators: list[str], timeout_seconds: int = 120):
    """
    Wait for the user to manually log in by watching for URL changes.
    
    Args:
        page: The browser page
        success_indicators: List of URL substrings that indicate successful login
                           e.g., ["feed", "dashboard", "internships"]
        timeout_seconds: Max time to wait before giving up
    """
    from aioconsole import ainput

    log.info("   ────────────────────────────────────")
    log.info("   🔐 MANUAL LOGIN REQUIRED")
    log.info("   The browser window is open.")
    log.info("   Please log in manually (solve any CAPTCHA).")
    log.info("   The bot will detect when you're logged in.")
    log.info("   ────────────────────────────────────")

    # Poll the URL every 2 seconds
    elapsed = 0
    while elapsed < timeout_seconds:
        await asyncio.sleep(2)
        elapsed += 2

        current_url = page.url.lower()
        if any(indicator in current_url for indicator in success_indicators):
            log.info("   ✅ Login detected! Continuing automatically...")
            return True

    # Timeout — ask user
    log.warning(f"   ⏰ {timeout_seconds}s timeout reached.")
    response = await ainput("   Are you logged in? (y/n): ")
    return response.strip().lower() == "y"


# ── Screenshot on Failure ─────────────────────────────────

async def capture_screenshot(page: Page, name: str = "failure"):
    """Capture a screenshot for debugging failures."""
    screenshot_dir = config.get_path("paths.screenshots")
    os.makedirs(screenshot_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{name}_{timestamp}.png"
    path = os.path.join(screenshot_dir, filename)
    try:
        await page.screenshot(path=path, full_page=True)
        log.debug(f"📸 Screenshot saved: {path}")
        return path
    except Exception as e:
        log.debug(f"Could not capture screenshot: {e}")
        return None
