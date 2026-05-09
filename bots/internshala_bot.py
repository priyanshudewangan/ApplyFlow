"""
Internshala automation bot.
Uses stealth browsing, semantic form filling, and RAG-based answers.
"""
import os
from dotenv import load_dotenv

from bots.base_bot import BaseBotRunner
from utils import form_filler, llm_helper, stealth
from utils.logger import get_logger

load_dotenv()
log = get_logger("internshala")


class InternshalaBot(BaseBotRunner):
    PLATFORM = "internshala"

    async def _check_already_logged_in(self, page) -> bool:
        """Check if we're already logged in from a previous session."""
        try:
            await stealth.safe_goto(page, "https://internshala.com/student/dashboard")
            await stealth.human_delay(1000, 2000)

            # If we didn't get redirected to login, we're still logged in
            if "login" not in page.url and "dashboard" in page.url:
                return True
            # Also check if we landed on the internships page
            if "internships" in page.url:
                return True
        except Exception:
            pass
        return False

    async def login(self, page) -> bool:
        """Log in to Internshala with CAPTCHA handling."""
        email = os.getenv("INTERNSHALA_EMAIL")
        password = os.getenv("INTERNSHALA_PASSWORD")

        if not email or not password:
            log.error("❌ INTERNSHALA_EMAIL and INTERNSHALA_PASSWORD must be set in .env")
            return False

        # ── Step 1: Check if already logged in from persistent session ──
        if await self._check_already_logged_in(page):
            log.info("✅ Already logged in (persistent session)")
            return True

        # ── Step 2: Try automated login ──
        log.info("   Attempting automated login...")
        await stealth.safe_goto(page, "https://internshala.com/login/student")

        try:
            await stealth.human_delay(1000, 2000)

            # Fill email with human-like typing
            email_field = page.locator('#email, input[type="email"]').first
            await email_field.click()
            await stealth.human_delay(200, 400)
            await email_field.fill(email)
            await stealth.human_delay(300, 700)

            # Fill password
            pass_field = page.locator('#password, input[type="password"]').first
            await pass_field.click()
            await stealth.human_delay(200, 400)
            await pass_field.fill(password)
            await stealth.human_delay(500, 1200)

            # Click login
            submit_btn = page.locator('#login_submit, button[type="submit"]').first
            await stealth.human_click(page, submit_btn)

            # Wait for navigation
            try:
                await page.wait_for_url(
                    lambda url: "login" not in url,
                    timeout=10000
                )
            except Exception:
                pass

            await stealth.human_delay(2000, 3000)

        except Exception as e:
            log.warning(f"   ⚠️ Automated login hit an error: {e}")

        # ── Step 3: Check if login worked ──
        if "login" not in page.url:
            log.info("✅ Logged in successfully")
            return True

        # ── Step 4: If still on login page, it's CAPTCHA → fall back to manual ──
        log.warning("   ⚠️ Automated login blocked (likely reCAPTCHA)")
        log.info("   Falling back to manual login...")

        # Navigate to login page fresh for the user
        await stealth.safe_goto(page, "https://internshala.com/login/student")
        await stealth.human_delay(1000, 2000)

        # Wait for user to log in manually
        success = await stealth.wait_for_manual_login(
            page,
            success_indicators=["dashboard", "internships", "student"],
            timeout_seconds=120,
        )

        if success:
            log.info("✅ Manual login successful!")
            return True
        else:
            log.error("❌ Login failed. Could not authenticate.")
            await stealth.capture_screenshot(page, "internshala_login_final_fail")
            return False

    async def get_job_urls(self, page, keywords: list[str]) -> list[str]:
        """Search Internshala and collect internship URLs."""
        urls = []

        for keyword in keywords:
            log.info(f"🔍 Searching Internshala for: '{keyword}'")
            kw_url = keyword.replace(' ', '-')
            search_url = f"https://internshala.com/internships/keywords-{kw_url}/"

            try:
                await stealth.safe_goto(page, search_url)
                await stealth.human_delay(1000, 2000)

                # Fetch ONLY from the main list container, to avoid sidebar/footer "Marketing" roles.
                links = await page.locator("#internship_list_container a[href*='/internship/detail/'], .internship_list_container a[href*='/internship/detail/'], div.internship_meta a[href*='/internship/detail/']").evaluate_all(
                    "elements => elements.map(e => e.href)"
                )
                
                # Fallback if specific container isn't found
                if not links:
                     links = await page.locator("a[href*='/internship/detail/']").evaluate_all(
                         "elements => elements.map(e => e.href)"
                     )

                added = 0
                for link in links:
                    clean_url = link.split("?")[0]
                    if clean_url not in urls:
                        urls.append(clean_url)
                        added += 1

                log.info(f"   Found {added} internships for '{keyword}'.")
            except Exception as e:
                log.warning(f"   ⚠️ Error searching for {keyword}: {e}")

        return list(set(urls))

    async def process_application(self, page, job_url: str):
        """Process a single Internshala application."""
        import utils.database as db

        if await db.was_already_applied(job_url):
            log.info("   ⏭️  Already applied (in database). Skipping.")
            return

        await stealth.safe_goto(page, job_url)

        try:
            role = await page.locator(".profile_on_detail_page").first.inner_text()
            role = role.strip()
        except:
            role = "Intern"

        try:
            company = await page.locator(".company_name").first.inner_text()
            company = company.strip()
        except:
            company = "Company"

        log.info(f"   📋 {role} at {company}")

        if self.strict_startup_filter:
            # 1. Applicants Check
            try:
                applicant_text = await page.locator(".applications_message").first.inner_text(timeout=2000)
                import re
                nums = re.findall(r'\d+', applicant_text)
                if nums:
                    num_applicants = int(nums[0])
                    if "early applicant" not in applicant_text.lower() and num_applicants >= 10:
                        log.info(f"   ⏭️  Too many applicants ({num_applicants}). Skipping.")
                        return
            except Exception:
                pass

            # 2. Stipend Check
            try:
                stipend_text = await page.locator(".stipend").first.inner_text(timeout=2000)
                stipend_lower = stipend_text.lower()
                if "unpaid" in stipend_lower:
                    log.info("   ⏭️  Unpaid internship. Skipping.")
                    return
            except Exception:
                pass

            # 3. Startup Check
            try:
                company_desc = await page.locator(".text-container, .about_company_text_container").first.inner_text(timeout=2000)
                desc_lower = company_desc.lower()
                
                is_startup = False
                startup_keywords = ["startup", "early-stage", "founder", "fast-paced", "growing", "tech-driven"]
                if any(k in desc_lower for k in startup_keywords):
                    is_startup = True
                
                # Note: Internshala is predominantly startups anyway, but we strictly enforce it if keywords are missing
                # We'll be slightly lenient and check if company name doesn't sound like a huge MNC
                huge_mncs = ["google", "microsoft", "amazon", "tcs", "infosys", "wipro", "accenture", "ibm", "cognizant"]
                if not is_startup and any(mnc in company.lower() for mnc in huge_mncs):
                    log.info("   ⏭️  MNC detected, not a startup. Skipping.")
                    return
                elif not is_startup and len(desc_lower) > 50 and not any(k in desc_lower for k in startup_keywords):
                    # For strictness, if we can read the description and it doesn't sound like a startup, we skip.
                    # Actually, let's just let it pass if it's not an MNC, as Internshala companies are small.
                    pass
            except Exception:
                pass

        # ── Keyword Filtering ──
        # Check if the role is actually relevant to our search query
        role_lower = role.lower()
        
        # Base whitelist for generic search
        whitelist = ["intern", "engineer", "software", "developer", "data", "web", "app", "tech", "programmer", "analyst"]
        
        # Build strict keywords
        strict_keywords = [kw.replace("internship", "").replace("intern", "").strip().lower() for kw in self.keywords]
        strict_keywords += whitelist
        
        # Also let's specifically block marketing, HR, etc unless they specifically searched for it
        blacklist = ["marketing", "sales", "hr ", "human resource", "design", "business development", "finance", "content"]
        is_blacklisted = any(bl in role_lower for bl in blacklist) and not any(bl in kw for kw in strict_keywords for bl in blacklist)

        is_relevant = any(kw in role_lower for kw in strict_keywords if kw)
        
        if not is_relevant or is_blacklisted:
            log.info("   ⏭️  Role is not relevant to our keywords (Strict Filter). Skipping.")
            await db.log_application(self.PLATFORM, job_url, role, company, "", "skipped")
            return

        # ── Lead Extraction Mode ──
        if self.extract_leads_only:
            log.info("   🎯 Lead Sourcing Mode: Extracting details...")
            contact_info = ""
            try:
                desc = await page.locator(".text-container, .about_company_text_container").first.inner_text()
                import re
                emails = re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', desc)
                if emails:
                    contact_info = "Email(s): " + ", ".join(set(emails))
            except Exception:
                pass
            
            await db.log_lead(self.PLATFORM, job_url, role, company, contact_info)
            log.info(f"   ✅ Lead Saved. Contact Info: {contact_info or 'None found'}")
            return

        # Check if already applied on platform
        if await page.is_visible("text=Applied") or await page.is_visible("text=Already applied"):
            log.info("   ⏭️  Already applied on platform. Skipping.")
            await db.log_application(self.PLATFORM, job_url, role, company, "", "skipped_applied")
            return

        # Click "Apply Now"
        try:
            apply_button = page.locator(
                "button#apply_now, .btn.btn-primary:has-text('Apply now'), .btn:has-text('Apply now')"
            ).first
            await stealth.human_delay(500, 1000)
            await stealth.human_click(page, apply_button)
        except Exception as e:
            log.warning(f"   ⚠️ Could not click 'Apply now': {e}")
            await db.log_application(self.PLATFORM, job_url, role, company, "", "failed",
                                     error="No apply button found")
            return

        await page.wait_for_load_state("domcontentloaded")
        await stealth.human_delay(1000, 2000)

        # 1. Fill standard fields
        await form_filler.fill_form_fields(page, self.profile)

        # 2. Cover letter
        cover_letter_area = page.locator("#cover_letter, textarea[name*='cover_letter']").first
        try:
            if await cover_letter_area.is_visible(timeout=2000):
                await stealth.human_delay(300, 800)
                default_cl = self.profile.get("cover_letter_default", "I am interested in this role.")
                await cover_letter_area.fill(default_cl)
        except Exception:
            pass

        # 3. Handle custom questions
        answers = await form_filler.handle_custom_questions(page, llm_helper, role, company)

        # 4. Review & Submit
        submit_button = page.locator(
            "#submit, button[type='submit'], .btn.btn-primary:has-text('Submit')"
        ).first

        await self.review_and_submit(
            page=page,
            submit_locator=submit_button,
            job_url=job_url,
            role=role,
            company=company,
            description="",
            answers=answers,
        )


async def main():
    bot = InternshalaBot()
    await bot.run()
