"""
LinkedIn Easy Apply bot.
Uses stealth browsing, semantic form filling, RAG-based answers,
job description awareness, and SQLite persistence.
"""
import os
from dotenv import load_dotenv
from aioconsole import ainput

from bots.base_bot import BaseBotRunner
from utils import form_filler, llm_helper, stealth, database, config
from utils.logger import get_logger

load_dotenv()
log = get_logger("linkedin")


class LinkedInBot(BaseBotRunner):
    PLATFORM = "linkedin"

    async def _check_already_logged_in(self, page) -> bool:
        """Check if we're already logged in from a previous session."""
        try:
            await stealth.safe_goto(page, "https://www.linkedin.com/feed/")
            await stealth.human_delay(1000, 2000)

            if "feed" in page.url or "mynetwork" in page.url:
                return True
        except Exception:
            pass
        return False

    async def login(self, page) -> bool:
        """Log in to LinkedIn with stealth measures."""
        email = os.getenv("LINKEDIN_EMAIL")
        password = os.getenv("LINKEDIN_PASSWORD")

        if not email or not password:
            log.error("❌ LINKEDIN_EMAIL and LINKEDIN_PASSWORD must be set in .env")
            return False

        # ── Step 1: Check persistent session ──
        if await self._check_already_logged_in(page):
            log.info("✅ Already logged in (persistent session)")
            return True

        # ── Step 2: Try Automated Login ──
        log.info("   Attempting automated login...")
        await stealth.safe_goto(page, "https://www.linkedin.com/uas/login")

        try:
            await stealth.human_delay(500, 1000)
            
            email_field = page.get_by_label("Email or phone").first
            if not await email_field.is_visible(timeout=3000):
                 email_field = page.locator('input[autocomplete="username"]').first

            await email_field.fill(email)
            await stealth.human_delay(300, 700)
            
            pass_field = page.get_by_label("Password").first
            if not await pass_field.is_visible(timeout=3000):
                 pass_field = page.locator('input[type="password"]').first

            await pass_field.fill(password)
            await stealth.human_delay(500, 1200)

            await page.click("button[type='submit']")
            await page.wait_for_load_state("domcontentloaded")
            await stealth.human_delay(2000, 3000)
            
        except Exception as e:
            log.warning(f"   ⚠️ Automated login hit an error: {e}")

        # ── Step 3: Check success ──
        if "feed" in page.url or "mynetwork" in page.url or "jobs" in page.url:
            log.info("✅ Logged in successfully")
            return True

        # ── Step 4: Security Checkpoint / CAPTCHA Fallback ──
        log.warning("   ⚠️ Automated login blocked (likely CAPTCHA or security checkpoint)")
        log.info("   Falling back to manual login...")
        
        # Navigate to login page fresh if needed
        if "checkpoint" not in page.url and "challenge" not in page.url:
             await stealth.safe_goto(page, "https://www.linkedin.com/uas/login")
             await stealth.human_delay(1000, 2000)

        success = await stealth.wait_for_manual_login(
            page,
            success_indicators=["feed", "mynetwork", "jobs", "dashboard"],
            timeout_seconds=120,
        )

        if success:
            log.info("✅ Manual login successful!")
            return True
        else:
            log.error("❌ Login failed. Could not authenticate.")
            await stealth.capture_screenshot(page, "linkedin_login_final_fail")
            return False

    async def extract_job_description(self, page) -> str:
        """Extract the full job description from LinkedIn."""
        try:
            selectors = [
                ".jobs-description__content",
                ".jobs-description",
                "#job-details",
                ".jobs-box__html-content",
            ]
            for selector in selectors:
                el = page.locator(selector).first
                try:
                    if await el.is_visible(timeout=2000):
                        text = await el.inner_text()
                        if text and len(text.strip()) > 20:
                            return text.strip()
                except Exception:
                    continue
            return ""
        except Exception:
            return ""

    async def get_job_urls(self, page, keywords: list[str]) -> list[str]:
        """Search LinkedIn for Easy Apply jobs and collect URLs."""
        job_urls = []
        max_pages = config.get("search.max_pages_per_keyword", 2)

        for keyword in keywords:
            log.info(f"🔍 Searching LinkedIn jobs for: '{keyword}'")

            for page_num in range(max_pages):
                start = page_num * 25
                search_url = (
                    f"https://www.linkedin.com/jobs/search/"
                    f"?keywords={keyword.replace(' ', '%20')}"
                    f"&location=India"
                    f"&f_AL=true"
                    f"&f_E=1"
                    f"&start={start}"
                )

                try:
                    await stealth.safe_goto(page, search_url)
                    await stealth.human_delay(1000, 2000)

                    # Scroll to load more cards
                    job_list = page.locator(".jobs-search-results-list")
                    if await job_list.count() > 0:
                        for _ in range(3):
                            try:
                                await job_list.evaluate("el => el.scrollTop = el.scrollTop + 500")
                            except Exception:
                                await page.evaluate("window.scrollBy(0, 500)")
                            await stealth.human_delay(500, 1000)

                    # Extract job links
                    links = await page.locator("a[href*='/jobs/view/']").evaluate_all(
                        "elements => elements.map(e => e.href)"
                    )

                    added = 0
                    for link in links:
                        clean_url = link.split("?")[0]
                        if clean_url not in job_urls:
                            job_urls.append(clean_url)
                            added += 1

                    log.info(f"   Page {page_num + 1}: Found {added} new job URLs")

                except Exception as e:
                    log.warning(f"   ⚠️  Error on page {page_num + 1} for '{keyword}': {e}")
                    continue

        return job_urls

    async def process_application(self, page, job_url: str):
        """Process a single LinkedIn Easy Apply application."""
        log.info(f"\n{'─' * 60}")
        log.info(f"📌 Processing: {job_url}")

        if await database.was_already_applied(job_url):
            log.info("   ⏭️  Already applied (in database). Skipping.")
            return

        await stealth.safe_goto(page, job_url)
        await stealth.human_delay(800, 1500)

        job_description = await self.extract_job_description(page)

        try:
            # First wait for the page core to load
            await stealth.human_delay(1000, 2000)
            target = page.locator("h1.job-details-jobs-unified-top-card__job-title, h1.t-24, h1").first
            await target.wait_for(state="visible", timeout=5000)
            job_title = await target.inner_text()
            job_title = job_title.strip()
        except Exception:
            job_title = "Unknown Role"

        try:
            company_name = await page.locator(
                ".job-details-jobs-unified-top-card__company-name a, "
                ".job-details-jobs-unified-top-card__primary-description-container a"
            ).first.inner_text()
            company_name = company_name.strip()
        except Exception:
            company_name = "Unknown Company"

        log.info(f"   📋 {job_title} at {company_name}")

        # ── Keyword Filtering ──
        job_title_lower = job_title.lower()
        
        whitelist = ["intern", "engineer", "software", "developer", "data", "web", "app", "tech", "programmer", "analyst"]
        strict_keywords = [kw.replace("internship", "").replace("intern", "").strip().lower() for kw in self.keywords]
        strict_keywords += whitelist
        
        blacklist = ["marketing", "sales", "hr ", "human resource", "design", "business development", "finance", "content"]
        is_blacklisted = any(bl in job_title_lower for bl in blacklist) and not any(bl in kw for kw in strict_keywords for bl in blacklist)

        is_relevant = any(kw in job_title_lower for kw in strict_keywords if kw)
        
        if not is_relevant or is_blacklisted:
            log.info("   ⏭️  Role is not relevant to our keywords (Strict Filter). Skipping.")
            await database.log_application(self.PLATFORM, job_url, job_title, company_name, job_description, "skipped")
            return

        easy_apply_button = page.locator("button.jobs-apply-button:has-text('Easy Apply')").first
        try:
            # Increased timeout to 8 seconds, LinkedIn pages can be slow
            if not await easy_apply_button.is_visible(timeout=8000):
                log.info("   ⏭️  Not an Easy Apply job or already applied. Skipping.")
                await database.log_application(self.PLATFORM, job_url, job_title, company_name,
                                                job_description, "skipped")
                return
        except Exception:
            log.info("   ⏭️  Easy Apply button not found. Skipping.")
            return

        await stealth.human_delay(300, 800)
        await easy_apply_button.click()
        await stealth.human_delay(800, 1500)

        step = 1
        all_generated_answers = {}
        max_steps = config.get("form.max_form_steps", 10)

        while step <= max_steps:
            await stealth.human_delay(500, 1000)
            log.info(f"   Step {step}...")

            await form_filler.fill_form_fields(page, self.profile)
            answers = await form_filler.handle_custom_questions(
                page, llm_helper, job_title, company_name, job_description
            )
            all_generated_answers.update(answers)

            submit_button = page.locator("button:has-text('Submit application')").first
            next_button = page.locator("button:has-text('Next'), button:has-text('Review')").first

            try:
                if await submit_button.is_visible(timeout=1500):
                    
                    async def on_skip():
                        try:
                            await page.click("button[aria-label='Dismiss']")
                            await stealth.human_delay(300, 600)
                            await page.click("button:has-text('Discard')")
                        except: pass
                    
                    submitted = await self.review_and_submit(
                        page=page,
                        submit_locator=submit_button,
                        job_url=job_url,
                        role=job_title,
                        company=company_name,
                        description=job_description,
                        answers=all_generated_answers,
                        on_skip=on_skip
                    )
                    
                    if submitted:
                        await stealth.human_delay(1000, 2000)
                        # Close success modal if exists
                        try:
                            await page.click("button[aria-label='Dismiss']", timeout=2000)
                        except: pass
                        
                    break

                elif await next_button.is_visible(timeout=1500):
                    await stealth.human_delay(300, 600)
                    await next_button.click()
                    step += 1
                else:
                    log.warning("   ⚠️  Stuck or finished form steps.")
                    await database.log_application(self.PLATFORM, job_url, job_title, company_name,
                                                    job_description, "failed", all_generated_answers, "Stuck")
                    break
            except Exception as e:
                log.error(f"   ⚠️  Navigation error: {e}")
                break

async def main():
    bot = LinkedInBot()
    await bot.run()
