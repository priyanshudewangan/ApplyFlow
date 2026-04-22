"""
RAG-based Knowledge Base using ChromaDB.

Actually implements what was previously faked:
1. Loads .md files from data/experiences/
2. Chunks text into ~300-token segments
3. Embeds and stores in ChromaDB (persistent)
4. Provides semantic search per question

Also indexes profile.json fields as searchable documents.
"""
import json
import os
import re
import hashlib

import chromadb

from utils import config
from utils.logger import get_logger

log = get_logger("knowledge_base")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILE_PATH = config.get_path("paths.profile")
EXPERIENCES_DIR = config.get_path("rag.experiences_dir")
CHROMA_DIR = config.get_path("rag.chroma_db_dir")

CHUNK_SIZE = config.get("rag.chunk_size", 300)
CHUNK_OVERLAP = config.get("rag.chunk_overlap", 50)
TOP_K = config.get("rag.top_k", 3)


# ── ChromaDB Client (Persistent) ──────────────────────────

_client = None
_collection = None


def _get_collection():
    """Get or create the ChromaDB collection (lazy init)."""
    global _client, _collection
    if _collection is not None:
        return _collection

    os.makedirs(CHROMA_DIR, exist_ok=True)
    _client = chromadb.PersistentClient(path=CHROMA_DIR)
    _collection = _client.get_or_create_collection(
        name="experiences",
        metadata={"hnsw:space": "cosine"},
    )
    return _collection


# ── Text Chunking ─────────────────────────────────────────

def _chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """
    Split text into overlapping chunks by word count.
    This ensures each chunk is a coherent segment for embedding.
    """
    words = text.split()
    chunks = []
    start = 0

    while start < len(words):
        end = start + chunk_size
        chunk = " ".join(words[start:end])
        if chunk.strip():
            chunks.append(chunk.strip())
        start += chunk_size - overlap

    return chunks if chunks else [text.strip()]


def _make_id(source: str, index: int) -> str:
    """Create a deterministic ID for a chunk."""
    raw = f"{source}::chunk_{index}"
    return hashlib.md5(raw.encode()).hexdigest()


# ── Document Loading ──────────────────────────────────────

def _load_experience_docs() -> list[dict]:
    """Load all .md files from the experiences directory."""
    docs = []

    if not os.path.exists(EXPERIENCES_DIR):
        log.warning(f"⚠️  Experiences directory not found: {EXPERIENCES_DIR}")
        return docs

    for filename in os.listdir(EXPERIENCES_DIR):
        if not filename.endswith(".md") or filename.upper() == "README.MD":
            continue

        filepath = os.path.join(EXPERIENCES_DIR, filename)
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read().strip()

            if not content:
                continue

            # Extract title from first heading
            title_match = re.match(r"^#\s+(.+)", content)
            title = title_match.group(1) if title_match else filename.replace(".md", "")

            chunks = _chunk_text(content)
            for i, chunk in enumerate(chunks):
                docs.append({
                    "id": _make_id(filename, i),
                    "text": chunk,
                    "metadata": {
                        "source": filename,
                        "title": title,
                        "chunk_index": i,
                        "type": "experience",
                    },
                })

            log.debug(f"   Loaded {filename}: {len(chunks)} chunks")

        except Exception as e:
            log.warning(f"   ⚠️  Failed to load {filename}: {e}")

    return docs


def _load_profile_docs() -> list[dict]:
    """Load profile.json fields as searchable documents."""
    docs = []
    try:
        with open(PROFILE_PATH, "r") as f:
            profile = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return docs

    # Index key profile sections as documents
    personal = profile.get("personal", {})
    education = profile.get("education", {})
    skills = profile.get("skills", [])
    custom = profile.get("custom_answers", {})

    sections = [
        (
            "profile_education",
            f"Education: {education.get('degree', '')} at {education.get('college', '')}. "
            f"GPA: {education.get('gpa', '')}. Graduation: {education.get('graduation_year', '')}. "
            f"Currently in {education.get('current_year', '')}."
        ),
        (
            "profile_skills",
            f"Technical skills: {', '.join(skills)}."
        ),
        (
            "profile_background",
            profile.get("cover_letter_default", "")
        ),
        (
            "profile_motivation",
            custom.get("why_internship", "")
        ),
    ]

    for source_id, text in sections:
        if text and len(text.strip()) > 10:
            docs.append({
                "id": _make_id(source_id, 0),
                "text": text.strip(),
                "metadata": {
                    "source": "profile.json",
                    "type": "profile",
                },
            })

    # Index experiences and projects from profile
    for i, exp in enumerate(profile.get("experiences", [])):
        text = f"Experience: {exp.get('title', '')} at {exp.get('company', '')}. {exp.get('duration', '')}. {exp.get('description', '')}"
        if len(text.strip()) > 20:
            docs.append({
                "id": _make_id("profile_experience", i),
                "text": text.strip(),
                "metadata": {"source": "profile.json", "type": "experience"},
            })

    for i, proj in enumerate(profile.get("projects", [])):
        text = f"Project: {proj.get('name', '')}. Tech: {proj.get('tech_stack', '')}. {proj.get('description', '')}"
        if len(text.strip()) > 20:
            docs.append({
                "id": _make_id("profile_project", i),
                "text": text.strip(),
                "metadata": {"source": "profile.json", "type": "project"},
            })

    return docs


# ── Public API ────────────────────────────────────────────

def load_and_index():
    """
    Load all experience documents and profile data,
    embed them, and store in ChromaDB.
    """
    collection = _get_collection()

    # Gather all documents
    all_docs = _load_experience_docs() + _load_profile_docs()

    if not all_docs:
        log.warning("⚠️  No documents found to index. Add .md files to data/experiences/")
        return

    # Upsert into ChromaDB (idempotent — won't duplicate)
    collection.upsert(
        ids=[d["id"] for d in all_docs],
        documents=[d["text"] for d in all_docs],
        metadatas=[d["metadata"] for d in all_docs],
    )

    log.info(f"✅ Knowledge base indexed: {len(all_docs)} chunks from {len(set(d['metadata']['source'] for d in all_docs))} sources")


def get_relevant_context(question: str, k: int = None) -> str:
    """
    Semantic search: find the most relevant experience chunks
    for a given question.

    Returns a formatted string ready to inject into an LLM prompt.
    """
    if k is None:
        k = TOP_K

    collection = _get_collection()

    if collection.count() == 0:
        return _get_fallback_context()

    try:
        results = collection.query(
            query_texts=[question],
            n_results=min(k, collection.count()),
        )
    except Exception as e:
        log.warning(f"⚠️  RAG query failed: {e}")
        return _get_fallback_context()

    if not results["documents"] or not results["documents"][0]:
        return _get_fallback_context()

    # Format retrieved chunks
    context_parts = []
    for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
        source = meta.get("title", meta.get("source", "Unknown"))
        context_parts.append(f"[From: {source}]\n{doc}")

    return "\n\n".join(context_parts)


def _get_fallback_context() -> str:
    """Minimal context from profile.json when RAG has no results."""
    try:
        with open(PROFILE_PATH, "r") as f:
            profile = json.load(f)
        personal = profile.get("personal", {})
        education = profile.get("education", {})
        skills = profile.get("skills", [])
        return (
            f"Name: {personal.get('name', 'Applicant')}. "
            f"Education: {education.get('degree', '')} at {education.get('college', '')}. "
            f"Skills: {', '.join(skills)}. "
            f"{profile.get('cover_letter_default', '')}"
        )
    except Exception:
        return "Skilled computer science student seeking internship opportunities."


def get_profile() -> dict:
    """Load and return the profile dict."""
    try:
        with open(PROFILE_PATH, "r") as f:
            content = f.read().strip()
            if content:
                return json.loads(content)
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return {}
