"""
Abstract base class for bot runners.
Encapsulates shared logic: browser lifecycle, login flow, 
job processing loop, stats, and resume-from-failure.
"""
import asyncio
from abc import ABC, abstractmethod

from aioconsole import ainput

from utils import config, stealth, database, form_filler
from utils.logger import get_logger

log = get_logger("bot")


class BaseBotRunner(ABC):
    """Base class for platform-specific bots."""

    PLATFORM: str = "unknown"  # Override in subclass

    def __init__(self):
        from utils import knowledge_base  # lazy import — avoids chromadb at startup
        self.profile = knowledge_base.get_profile()
        self.page = None
        self.browser = None
        self.context = None
        self.pw = None
        self.human_review = config.get("form.human_review", True)
        self.max_applications = config.get("search.max_applications_per_run", 50)
        self.strict_startup_filter = True
        self.extract_leads_only = False

    # ── Abstract Methods (implement in subclass) ──────────

    @abstractmethod
    async def login(self, page) -> bool:
        """Platform-specific login flow."""
        ...

    @abstractmethod
    async def get_job_urls(self, page, keywords: list[str]) -> list[str]:
        """Platform-specific job URL collection."""
        ...

    @abstractmethod
    async def process_application(self, page, job_url: str):
        """Platform-specific application process."""
        ...

    # ── Shared Flow ───────────────────────────────────────

    async def run(self):
        """Main execution flow."""
        from utils import knowledge_base  # lazy import — avoids chromadb at startup
        # Initialize systems
        await database.init()
        knowledge_base.load_and_index()

        # Get search keywords
        self.keywords = await self._get_search_keywords()
        if not self.keywords:
            log.error("❌ No search keywords provided.")
            return

        max_pages = config.get("search.max_pages_per_keyword", 2)
        log.info(f"\n   Will search {len(self.keywords)} keywords, {max_pages} pages each")
        log.info(f"   (~{len(self.keywords) * max_pages * 25} potential jobs)\n")

        # Launch browser with persistent session for this platform
        self.pw, self.browser, self.context, self.page = (
            await stealth.create_stealth_browser(platform=self.PLATFORM)
        )

        try:
            # Login
            if not await self.login(self.page):
                log.error("❌ Login failed. Aborting.")
                return

            # Collect job URLs
            job_urls = await self.get_job_urls(self.page, self.keywords)

            if not job_urls:
                log.info("❌ No jobs found.")
                return

            # Cap at max
            if len(job_urls) > self.max_applications:
                log.info(
                    f"   Capping at {self.max_applications} applications "
                    f"(found {len(job_urls)})"
                )
                job_urls = job_urls[:self.max_applications]

            log.info(f"\n✅ Found {len(job_urls)} jobs. Starting applications...\n")

            # Process each job
            for i, url in enumerate(job_urls, 1):
                log.info(f"\n[{i}/{len(job_urls)}]")
                try:
                    await self.process_application(self.page, url)
                except Exception as e:
                    log.error(f"   ❌ Unexpected error: {e}")
                    await stealth.capture_screenshot(self.page, f"{self.PLATFORM}_error")
                    await database.log_application(
                        self.PLATFORM, url, "Unknown", "Unknown",
                        "", "failed", error=str(e),
                    )

                await stealth.human_delay(
                    config.get("delays.between_applications_min", 3000),
                    config.get("delays.between_applications_max", 8000),
                )

        finally:
            # Always show stats and cleanup
            stats = await database.get_stats(self.PLATFORM)
            database.print_stats(stats)

            log.info("\n👋 Done. Closing browser in 3 seconds...")
            await asyncio.sleep(3)
            # Persistent context: close context (which closes browser too)
            if self.context:
                try:
                    await self.context.close()
                except Exception:
                    pass
            if self.pw:
                await self.pw.stop()

    # ── Keyword Selection ─────────────────────────────────

    async def _get_search_keywords(self) -> list[str]:
        """Automatically return ML internship without prompting."""
        log.info("\n🔎 Automatically using search keywords: 'machine learning intern', 'ml intern'")
        return ["machine learning intern", "ml intern"]

    # ── Review Mode ───────────────────────────────────────

    async def review_and_submit(
        self, page, submit_locator, job_url, role, company, 
        description, answers, on_skip=None,
    ) -> bool:
        """
        Shared review-before-submit flow.
        Returns True if submitted, False if skipped.
        """
        if self.human_review:
            log.info(f"\n   ── 🔍 REVIEW MODE ──")
            log.info(f"   Role: {role} at {company}")
            log.info(f"   Check the browser. Press ENTER to submit or 's' to skip.")
            response = await ainput("   Response: ")

            if response.strip().lower() == "s":
                log.info("   ⏭️  Skipped by user.")
                if on_skip:
                    await on_skip()
                await database.log_application(
                    self.PLATFORM, job_url, role, company,
                    description, "skipped", answers,
                )
                return False

        # Submit
        try:
            await stealth.human_delay(300, 800)
            await submit_locator.click()
            log.info("   ✅ Submitted successfully!")
            await database.log_application(
                self.PLATFORM, job_url, role, company,
                description, "applied", answers,
            )
            return True
        except Exception as e:
            log.error(f"   ❌ Submit failed: {e}")
            screenshot = await stealth.capture_screenshot(page, "submit_fail")
            await database.log_application(
                self.PLATFORM, job_url, role, company,
                description, "failed", answers, str(e), screenshot,
            )
            return False
