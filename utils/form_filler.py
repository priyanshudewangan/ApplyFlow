"""
Enhanced Form Filler.

Handles text inputs, textareas, dropdowns, radio buttons, checkboxes,
and file uploads with human-like interaction patterns.
"""
import os
from typing import Dict, Any

from utils import config
from utils import stealth
from utils.logger import get_logger

log = get_logger("form_filler")

FIELD_TIMEOUT = config.get("form.field_timeout_ms", 2000)

# ── Field Mapping ─────────────────────────────────────────

def _build_field_mappings(profile: Dict[str, Any]) -> list[dict]:
    """Build the list of form field mappings from profile data."""
    personal = profile.get("personal", {})
    education = profile.get("education", {})
    custom = profile.get("custom_answers", {})

    return [
        {
            "label": "name",
            "value": personal.get("name"),
            "selectors": [
                'input[name*="name" i]',
                'input[placeholder*="Name" i]',
                'input[aria-label*="name" i]',
                '#name', '#full_name', '#fullName',
            ],
        },
        {
            "label": "email",
            "value": personal.get("email"),
            "selectors": [
                'input[name*="email" i]',
                'input[type="email"]',
                'input[aria-label*="email" i]',
                '#email',
            ],
        },
        {
            "label": "phone",
            "value": personal.get("phone"),
            "selectors": [
                'input[name*="phone" i]',
                'input[name*="mobile" i]',
                'input[type="tel"]',
                'input[aria-label*="phone" i]',
                '#phone', '#mobile', '#phoneNumber',
            ],
        },
        {
            "label": "city",
            "value": personal.get("city"),
            "selectors": [
                'input[name*="city" i]',
                'input[placeholder*="City" i]',
                'input[aria-label*="city" i]',
                'input[name*="location" i]',
                '#city', '#location',
            ],
        },
        {
            "label": "linkedin",
            "value": personal.get("linkedin"),
            "selectors": [
                'input[name*="linkedin" i]',
                'input[placeholder*="LinkedIn" i]',
                'input[aria-label*="linkedin" i]',
                '#linkedin', '#linkedinUrl',
            ],
        },
        {
            "label": "github",
            "value": personal.get("github"),
            "selectors": [
                'input[name*="github" i]',
                'input[placeholder*="GitHub" i]',
                'input[aria-label*="github" i]',
                '#github', '#github_url', '#githubUrl',
            ],
        },
        {
            "label": "portfolio",
            "value": personal.get("portfolio"),
            "selectors": [
                'input[name*="portfolio" i]',
                'input[name*="website" i]',
                'input[aria-label*="portfolio" i]',
                'input[aria-label*="website" i]',
                '#portfolio', '#portfolio_url', '#website',
            ],
        },
        {
            "label": "college",
            "value": education.get("college"),
            "selectors": [
                'input[name*="college" i]',
                'input[name*="university" i]',
                'input[name*="school" i]',
                'input[aria-label*="college" i]',
                '#college', '#university',
            ],
        },
        {
            "label": "degree",
            "value": education.get("degree"),
            "selectors": [
                'input[name*="degree" i]',
                'input[name*="qualification" i]',
                'input[aria-label*="degree" i]',
                '#degree',
            ],
        },
        {
            "label": "graduation_year",
            "value": education.get("graduation_year"),
            "selectors": [
                'input[name*="graduation" i]',
                'select[name*="year" i]',
                'input[aria-label*="graduation" i]',
                '#graduation_year', '#gradYear',
            ],
        },
        {
            "label": "gpa",
            "value": education.get("gpa"),
            "selectors": [
                'input[name*="gpa" i]',
                'input[name*="cgpa" i]',
                'input[aria-label*="gpa" i]',
                '#gpa', '#cgpa',
            ],
        },
        {
            "label": "resume",
            "value": personal.get("resume_link") or profile.get("resume_link"),
            "selectors": [
                'input[name*="resume" i]',
                'input[placeholder*="Resume" i]',
                '#resume_link', '#resumeUrl',
            ],
        },
        {
            "label": "notice_period",
            "value": custom.get("notice_period"),
            "selectors": [
                'input[name*="notice" i]',
                'select[name*="notice" i]',
            ],
        },
        {
            "label": "expected_stipend",
            "value": custom.get("expected_stipend"),
            "selectors": [
                'input[name*="stipend" i]',
                'input[name*="salary" i]',
                'input[name*="compensation" i]',
            ],
        },
    ]


# ── Fill Standard Fields ──────────────────────────────────

async def fill_form_fields(page, profile_data: Dict[str, Any]):
    """
    Fill all detectable form fields using profile data.
    Uses human-like typing and handles selects/inputs.
    """
    mappings = _build_field_mappings(profile_data)
    filled_count = 0

    for mapping in mappings:
        value = mapping.get("value")
        if not value or "YOUR_" in str(value):
            continue

        for selector in mapping["selectors"]:
            try:
                element = page.locator(selector).first
                if not await element.is_visible(timeout=FIELD_TIMEOUT):
                    continue
                if not await element.is_enabled(timeout=500):
                    continue

                # Check if already filled
                current = await element.input_value()
                if current and current.strip():
                    break  # Already has a value, skip

                tag = await element.evaluate("el => el.tagName.toLowerCase()")

                if tag == "select":
                    try:
                        await element.select_option(label=str(value))
                    except Exception:
                        try:
                            await element.select_option(value=str(value))
                        except Exception:
                            continue
                else:
                    await element.click()
                    await element.fill("")  # Clear first
                    await stealth.human_delay(100, 300)
                    await element.fill(str(value))

                filled_count += 1
                log.debug(f"   ✏️  Filled '{mapping['label']}' = '{str(value)[:30]}...'")
                await stealth.human_delay(200, 500)
                break  # Found and filled, move to next field

            except Exception:
                continue

    if filled_count > 0:
        log.info(f"   ✏️  Auto-filled {filled_count} form fields")

    return filled_count


# ── Handle File Uploads ───────────────────────────────────

async def handle_file_upload(page, profile_data: Dict[str, Any]):
    """Handle resume/file upload fields."""
    resume_path = profile_data.get("resume_path")
    if not resume_path or not os.path.exists(resume_path):
        return False

    upload_selectors = [
        'input[type="file"]',
        'input[accept*="pdf"]',
        'input[name*="resume" i]',
        'input[name*="cv" i]',
    ]

    for selector in upload_selectors:
        try:
            file_input = page.locator(selector).first
            if await file_input.count() > 0:
                await file_input.set_input_files(resume_path)
                log.info(f"   📎 Uploaded resume: {os.path.basename(resume_path)}")
                return True
        except Exception:
            continue

    return False


# ── Handle Custom Questions (Textareas) ───────────────────

async def handle_custom_questions(
    page,
    llm_helper,
    role: str,
    company: str,
    job_description: str = "",
) -> dict:
    """
    Find empty textareas, detect their labels, and generate
    LLM-powered answers using RAG context.
    """
    answers = {}
    textareas = await page.locator("textarea").all()

    for area in textareas:
        try:
            if not await area.is_visible():
                continue

            current_val = await area.input_value()
            if current_val and current_val.strip():
                continue  # Already filled

            # Detect the question label
            label = await _detect_field_label(page, area)

            if not label or len(label.strip()) < 5:
                continue

            label_clean = label.strip()[:200]  # Cap label length
            log.info(f"   🤖 Generating answer for: {label_clean[:60]}...")

            answer = await llm_helper.generate_custom_answer(
                label_clean, company, role, job_description
            )

            await area.click()
            await stealth.human_delay(200, 500)
            await area.fill(answer)

            answers[label_clean] = answer
            log.debug(f"      → {answer[:80]}...")
            await stealth.human_delay(300, 700)

        except Exception as e:
            log.warning(f"   ⚠️ Error filling custom question: {e}")

    if answers:
        log.info(f"   🤖 Generated {len(answers)} custom answers")

    return answers


# ── Handle Select Dropdowns ───────────────────────────────

async def handle_dropdowns(page, profile_data: Dict[str, Any]):
    """Handle select dropdowns that weren't covered by standard fields."""
    selects = await page.locator("select").all()
    handled = 0

    for select in selects:
        try:
            if not await select.is_visible():
                continue

            # Check if already has a non-default selection
            current = await select.input_value()
            if current and current != "" and current != "0":
                continue

            label = await _detect_field_label(page, select)
            if not label:
                continue

            # Try to match common patterns
            label_lower = label.lower()

            if any(w in label_lower for w in ["year", "experience"]):
                # Try to select "0" or "Less than 1" or similar
                options = await select.locator("option").all()
                for opt in options:
                    opt_text = (await opt.inner_text()).lower()
                    if any(w in opt_text for w in ["0", "less", "fresher", "no experience"]):
                        await select.select_option(label=await opt.inner_text())
                        handled += 1
                        break

            elif any(w in label_lower for w in ["gender"]):
                options = await select.locator("option").all()
                for opt in options:
                    opt_text = (await opt.inner_text()).lower()
                    if "male" in opt_text and "female" not in opt_text:
                        await select.select_option(label=await opt.inner_text())
                        handled += 1
                        break

        except Exception:
            continue

    return handled


# ── Handle Radio Buttons ──────────────────────────────────

async def handle_radio_buttons(page, profile_data: Dict[str, Any]):
    """Handle common yes/no or multiple choice radio buttons."""
    radio_groups = await page.locator('input[type="radio"]').all()
    # Radio handling is highly form-specific, so we just log what we find
    for radio in radio_groups:
        try:
            if not await radio.is_visible():
                continue
            label = await _detect_field_label(page, radio)
            if label:
                log.debug(f"   📻 Found radio button: {label[:50]}")
        except Exception:
            continue


# ── Label Detection ───────────────────────────────────────

async def _detect_field_label(page, element) -> str:
    """
    Detect the label/question for a form element.
    Tries multiple strategies: for attribute, aria-label, nearby text.
    """
    try:
        # Strategy 1: aria-label attribute
        aria = await element.get_attribute("aria-label")
        if aria and len(aria.strip()) > 3:
            return aria.strip()

        # Strategy 2: placeholder attribute
        placeholder = await element.get_attribute("placeholder")
        if placeholder and len(placeholder.strip()) > 3:
            return placeholder.strip()

        # Strategy 3: Associated <label> via 'for' attribute
        elem_id = await element.get_attribute("id")
        if elem_id:
            label_el = page.locator(f"label[for='{elem_id}']")
            if await label_el.count() > 0:
                text = await label_el.first.inner_text()
                if text and len(text.strip()) > 3:
                    return text.strip()

        # Strategy 4: Parent label element
        parent_label = await element.evaluate(
            """el => {
                let parent = el.closest('label');
                if (parent) return parent.innerText;
                return null;
            }"""
        )
        if parent_label and len(parent_label.strip()) > 3:
            return parent_label.strip()

        # Strategy 5: Previous sibling or parent text
        nearby = await element.evaluate(
            """el => {
                // Check previous sibling
                let prev = el.previousElementSibling;
                if (prev && prev.innerText && prev.innerText.trim().length > 3) {
                    return prev.innerText.trim();
                }
                // Check parent's direct text
                let parent = el.parentElement;
                if (parent) {
                    let label = parent.querySelector('label, .label, .field-label, .form-label, h3, h4, p');
                    if (label) return label.innerText.trim();
                }
                // Walk up further
                let grandparent = el.parentElement?.parentElement;
                if (grandparent) {
                    let label = grandparent.querySelector('label, .label, .field-label, .form-label, h3, h4');
                    if (label) return label.innerText.trim();
                }
                return null;
            }"""
        )
        if nearby and len(nearby.strip()) > 3:
            return nearby.strip()

    except Exception:
        pass

    return ""
