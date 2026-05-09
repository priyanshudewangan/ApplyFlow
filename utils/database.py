"""
Application tracking database.

Single initialization, connection reuse, resume-from-failure support.
"""
import aiosqlite
import json
import os
from datetime import datetime

from utils import config
from utils.logger import get_logger

log = get_logger("database")

DB_PATH = config.get_path("paths.database")

# ── Initialization ────────────────────────────────────────

_initialized = False


async def init():
    """Initialize the database. Call once at startup."""
    global _initialized
    if _initialized:
        return

    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL,
                url TEXT UNIQUE NOT NULL,
                job_title TEXT,
                company TEXT,
                description TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                generated_answers TEXT DEFAULT '{}',
                error_message TEXT,
                screenshot_path TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_status ON applications(status)
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_platform ON applications(platform)
        """)
        
        await db.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL,
                url TEXT UNIQUE NOT NULL,
                job_title TEXT,
                company TEXT,
                contact_info TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()

    _initialized = True
    log.debug("Database initialized")


# ── Core Operations ───────────────────────────────────────

async def was_already_applied(url: str) -> bool:
    """Check if we've already applied or attempted this URL."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT status FROM applications WHERE url = ?", (url,)
        ) as cursor:
            row = await cursor.fetchone()
            if row is None:
                return False
            # Allow retrying failed applications
            return row[0] in ("applied", "skipped_applied")


async def log_application(
    platform: str,
    url: str,
    title: str,
    company: str,
    description: str = "",
    status: str = "pending",
    answers: dict = None,
    error: str = None,
    screenshot: str = None,
):
    """Log or update an application attempt."""
    answers_json = json.dumps(answers) if answers else "{}"
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                """
                INSERT INTO applications
                    (platform, url, job_title, company, description, status,
                     generated_answers, error_message, screenshot_path, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    status = excluded.status,
                    generated_answers = excluded.generated_answers,
                    error_message = excluded.error_message,
                    screenshot_path = excluded.screenshot_path,
                    updated_at = excluded.updated_at
                """,
                (
                    platform, url, title, company, description,
                    status, answers_json, error, screenshot,
                    datetime.now().isoformat(),
                ),
            )
            await db.commit()
        except Exception as e:
            log.error(f"Database error: {e}")


# ── Resume From Failure ───────────────────────────────────

async def get_pending_urls(platform: str) -> list[str]:
    """Get URLs that were started but not completed (for resume-from-failure)."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT url FROM applications WHERE platform = ? AND status IN ('pending', 'failed')",
            (platform,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [row[0] for row in rows]


# ── Lead Sourcing ─────────────────────────────────────────

async def log_lead(
    platform: str,
    url: str,
    title: str,
    company: str,
    contact_info: str = "",
):
    """Log an extracted lead to the leads table."""
    async with aiosqlite.connect(DB_PATH) as db:
        try:
            await db.execute(
                """
                INSERT INTO leads
                    (platform, url, job_title, company, contact_info)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    job_title = excluded.job_title,
                    company = excluded.company,
                    contact_info = excluded.contact_info
                """,
                (platform, url, title, company, contact_info),
            )
            await db.commit()
        except Exception as e:
            log.error(f"Database error (log_lead): {e}")

async def get_recent_leads(limit: int = 100) -> list[dict]:
    """Get recently extracted leads."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT platform, job_title, company, contact_info, url, created_at
            FROM leads
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


# ── Stats & Reporting ─────────────────────────────────────

async def get_stats(platform: str = None) -> dict:
    """Get application statistics, optionally filtered by platform."""
    async with aiosqlite.connect(DB_PATH) as db:
        if platform:
            query = "SELECT status, COUNT(*) FROM applications WHERE platform = ? GROUP BY status"
            params = (platform,)
        else:
            query = "SELECT status, COUNT(*) FROM applications GROUP BY status"
            params = ()

        async with db.execute(query, params) as cursor:
            rows = await cursor.fetchall()
            return dict(rows)


async def get_total_applied() -> int:
    """Get total number of successful applications."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM applications WHERE status = 'applied'"
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0


async def get_recent_applications(limit: int = 10) -> list[dict]:
    """Get recent application history."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT platform, job_title, company, status, updated_at
            FROM applications
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (limit,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


def print_stats(stats: dict):
    """Pretty-print application statistics."""
    total = sum(stats.values())
    log.info("\n╔══════════════════════════════════╗")
    log.info("║      📊 Application Stats        ║")
    log.info("╠══════════════════════════════════╣")
    if not stats:
        log.info("║  No applications yet.            ║")
    else:
        for status, count in sorted(stats.items()):
            emoji = {
                "applied": "✅",
                "skipped": "⏭️ ",
                "skipped_applied": "⏭️ ",
                "failed": "❌",
                "pending": "⏳",
            }.get(status, "  ")
            line = f"  {emoji} {status.capitalize()}: {count}"
            log.info(f"║{line:<33}║")
        log.info(f"║  ─────────────────────────────  ║")
        log.info(f"║  Total: {total:<24}║")
    log.info("╚══════════════════════════════════╝")
