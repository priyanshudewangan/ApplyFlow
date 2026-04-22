"""
LLM Helper — Gemini integration with retry, caching, and validation.

Uses the modern google-genai SDK (not the deprecated google.generativeai).
Integrates with the RAG knowledge base for context-aware answers.
"""
import hashlib
import os

from dotenv import load_dotenv
from google import genai
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from utils import config
from utils.knowledge_base import get_relevant_context
from utils.logger import get_logger

load_dotenv()
log = get_logger("llm")

# ── Client Setup ──────────────────────────────────────────

_api_key = os.getenv("GEMINI_API_KEY")
if not _api_key:
    log.error("❌ GEMINI_API_KEY not set in .env")
    raise EnvironmentError("GEMINI_API_KEY is required")

_client = genai.Client(api_key=_api_key)
_model = config.get("llm.model", "gemini-2.0-flash")
_temperature = config.get("llm.temperature", 0.7)
_max_tokens = config.get("llm.max_output_tokens", 250)
_max_words = config.get("llm.max_answer_words", 100)
_max_retries = config.get("llm.max_retries", 3)

# ── Response Cache ────────────────────────────────────────

_cache: dict[str, str] = {}
_cache_enabled = config.get("llm.cache_enabled", True)


def _cache_key(question: str, company: str, role: str) -> str:
    """Generate a deterministic cache key."""
    raw = f"{question.strip().lower()}|{company.strip().lower()}|{role.strip().lower()}"
    return hashlib.md5(raw.encode()).hexdigest()


# ── Core Generation ───────────────────────────────────────

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type(Exception),
    reraise=True,
)
async def _call_llm(prompt: str) -> str:
    """Make an async LLM call with retry logic."""
    response = await _client.aio.models.generate_content(
        model=_model,
        contents=prompt,
        config=genai.types.GenerateContentConfig(
            temperature=_temperature,
            max_output_tokens=_max_tokens,
        ),
    )
    return response.text.strip()


def _validate_response(text: str) -> str:
    """Clean up and validate LLM response."""
    # Remove common preambles
    unwanted_prefixes = [
        "Here is the answer:",
        "Here's my answer:",
        "Sure, here",
        "Answer:",
        "Response:",
    ]
    for prefix in unwanted_prefixes:
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix):].strip()

    # Remove quotes if the entire response is wrapped in them
    if text.startswith('"') and text.endswith('"'):
        text = text[1:-1].strip()

    # Truncate if too long (by word count)
    words = text.split()
    if len(words) > _max_words + 20:  # Some slack
        text = " ".join(words[:_max_words]) + "."

    return text


# ── Public API ────────────────────────────────────────────

async def generate_custom_answer(
    question: str,
    company: str,
    role: str,
    job_description: str = "",
) -> str:
    """
    Generate a tailored answer for a job application question.

    Uses RAG to retrieve relevant experience context,
    then generates with Gemini.
    """
    # Check cache first
    if _cache_enabled:
        key = _cache_key(question, company, role)
        if key in _cache:
            log.debug(f"   Cache hit for: {question[:40]}...")
            return _cache[key]

    # RAG: retrieve relevant context for this specific question
    rag_context = get_relevant_context(question)

    prompt = f"""You are helping a candidate apply for an internship/job.
Write a concise, genuine, professional answer (under {_max_words} words) to the following form question.

CANDIDATE CONTEXT (retrieved from their experiences):
{rag_context}

JOB CONTEXT:
Role: {role}
Company: {company}
Job Description Snippet: {job_description[:500] if job_description else 'Not available'}

QUESTION TO ANSWER: {question}

RULES:
- Sound human, genuine, and direct. No corporate fluff or buzzwords.
- Tailor the answer using the candidate's specific experiences and skills.
- If no exact experience matches, pivot to related skills and enthusiasm to learn.
- DO NOT include signatures, greetings, or preambles like "Here is the answer".
- Output ONLY the answer text, nothing else."""

    try:
        raw_response = await _call_llm(prompt)
        answer = _validate_response(raw_response)

        # Cache the result
        if _cache_enabled:
            _cache[key] = answer

        log.debug(f"   LLM generated {len(answer.split())} words for: {question[:40]}...")
        return answer

    except Exception as e:
        log.error(f"   ❌ LLM Error after retries: {e}")
        # Contextual fallback instead of generic garbage
        return _generate_fallback(question, role, company)


async def generate_raw(prompt: str) -> str:
    """Raw LLM call for resume parsing and other uses."""
    try:
        return await _call_llm(prompt)
    except Exception as e:
        log.error(f"LLM raw generation failed: {e}")
        raise


def _generate_fallback(question: str, role: str, company: str) -> str:
    """Generate a contextual fallback when LLM fails."""
    q_lower = question.lower()
    if any(w in q_lower for w in ["why", "motivation", "interest"]):
        return f"I'm excited about the {role} role at {company} because it aligns with my skills and career goals. I'm eager to contribute and learn in a real-world environment."
    elif any(w in q_lower for w in ["experience", "project", "built"]):
        return f"I have hands-on experience with multiple projects including full-stack web development and computer vision systems. I'm confident these skills transfer well to the {role} position."
    elif any(w in q_lower for w in ["strength", "skill"]):
        return "My key strengths are quick learning ability, strong problem-solving skills, and hands-on experience with modern technologies from academic projects."
    else:
        return f"I am enthusiastic about this {role} opportunity at {company} and believe my technical background and eagerness to learn make me a strong fit."
