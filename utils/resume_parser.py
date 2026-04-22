# utils/resume_parser.py
"""
PDF resume parser. Extracts text from a PDF resume and uses Gemini
to structure it into profile.json format.
"""
import os
import json
import fitz  # PyMuPDF
from aioconsole import ainput


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILE_PATH = os.path.join(BASE_DIR, "data", "profile.json")


def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract all text from a PDF file."""
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"Resume not found at: {pdf_path}")

    doc = fitz.open(pdf_path)
    text = ""
    for page in doc:
        text += page.get_text()
    doc.close()
    return text.strip()


async def parse_resume_to_profile(pdf_path: str, llm_generate_func) -> dict:
    """
    Parse a PDF resume and use LLM to structure it into profile JSON.

    Args:
        pdf_path: Path to the PDF resume file
        llm_generate_func: Async function that takes a prompt and returns text
    """
    print(f"📄 Extracting text from: {pdf_path}")
    raw_text = extract_text_from_pdf(pdf_path)

    if not raw_text:
        print("❌ Could not extract any text from the PDF.")
        return None

    print(f"   Extracted {len(raw_text)} characters. Sending to LLM for structuring...")

    prompt = f"""Extract structured profile information from this resume text and return ONLY valid JSON (no markdown, no code blocks, no explanation).

Resume Text:
---
{raw_text}
---

Return this exact JSON structure, filling in whatever you can find. Use "N/A" for fields you can't determine:

{{
    "personal": {{
        "name": "",
        "email": "",
        "phone": "",
        "city": "",
        "linkedin": "",
        "github": "",
        "portfolio": ""
    }},
    "education": {{
        "college": "",
        "degree": "",
        "gpa": "",
        "graduation_year": "",
        "current_year": ""
    }},
    "skills": [],
    "experiences": [
        {{
            "title": "",
            "company": "",
            "duration": "",
            "description": ""
        }}
    ],
    "projects": [
        {{
            "name": "",
            "tech_stack": "",
            "description": ""
        }}
    ],
    "resume_link": "N/A",
    "cover_letter_default": "",
    "custom_answers": {{
        "why_internship": "",
        "notice_period": "Immediately available",
        "expected_stipend": ""
    }}
}}

For cover_letter_default, write a concise 2-sentence cover letter based on their background.
For why_internship, write a genuine 1-sentence motivation based on their skills and experience.
Return ONLY the JSON object, nothing else."""

    response = await llm_generate_func(prompt)

    # Clean up response — strip markdown code fences if present
    response = response.strip()
    if response.startswith("```"):
        response = response.split("\n", 1)[1]  # Remove first line
    if response.endswith("```"):
        response = response.rsplit("\n", 1)[0]  # Remove last line
    response = response.strip()

    try:
        profile = json.loads(response)
    except json.JSONDecodeError as e:
        print(f"❌ LLM returned invalid JSON: {e}")
        print(f"   Raw response (first 300 chars): {response[:300]}")
        return None

    return profile


async def save_profile(profile: dict):
    """Save parsed profile to data/profile.json."""
    # Load existing profile to preserve any manual overrides
    existing = {}
    if os.path.exists(PROFILE_PATH):
        try:
            with open(PROFILE_PATH, "r") as f:
                content = f.read().strip()
                if content:
                    existing = json.loads(content)
        except (json.JSONDecodeError, Exception):
            pass

    # Merge: new data fills in gaps, doesn't overwrite existing non-placeholder values
    def merge(base, new):
        if not isinstance(base, dict) or not isinstance(new, dict):
            return new if new and str(new) != "N/A" else base
        merged = dict(base)
        for key, value in new.items():
            if key not in merged or not merged[key] or "YOUR_" in str(merged.get(key, "")):
                merged[key] = value
            elif isinstance(value, dict):
                merged[key] = merge(merged.get(key, {}), value)
            elif isinstance(value, list) and value:
                merged[key] = value  # Replace lists entirely with new data
        return merged

    merged_profile = merge(existing, profile)

    with open(PROFILE_PATH, "w") as f:
        json.dump(merged_profile, f, indent=4)

    print(f"✅ Profile saved to {PROFILE_PATH}")
    return merged_profile


async def run_resume_parser(llm_generate_func):
    """Interactive resume parsing flow."""
    data_dir = os.path.join(BASE_DIR, "data")

    # Look for PDF in data directory
    pdf_path = os.path.join(data_dir, "resume.pdf")

    if not os.path.exists(pdf_path):
        # Ask user for path
        custom_path = (await ainput(f"\n📄 No resume.pdf found in data/.\n   Enter full path to your resume PDF: ")).strip()
        if not custom_path or not os.path.exists(custom_path):
            print("❌ Invalid path. Aborting.")
            return
        pdf_path = custom_path

    profile = await parse_resume_to_profile(pdf_path, llm_generate_func)
    if profile:
        print("\n📋 Parsed Profile Preview:")
        print(json.dumps(profile.get("personal", {}), indent=2))
        print(f"   Skills: {', '.join(profile.get('skills', []))}")
        print(f"   Projects: {len(profile.get('projects', []))}")
        print(f"   Experiences: {len(profile.get('experiences', []))}")

        confirm = (await ainput("\n   Save to profile.json? (y/n): ")).strip().lower()
        if confirm == "y":
            await save_profile(profile)
        else:
            print("   Discarded.")
