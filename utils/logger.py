"""
Structured logging with colored console output and file logging.
Replaces all print() calls across the project.
"""
import logging
import os
import sys
from utils import config

# ── Setup ──────────────────────────────────────────────────
LOG_DIR = config.get_path("paths.logs")
os.makedirs(LOG_DIR, exist_ok=True)

LOG_FILE = os.path.join(LOG_DIR, "bot.log")


class EmojiFormatter(logging.Formatter):
    """Console formatter that preserves emoji and colors."""

    COLORS = {
        logging.DEBUG: "\033[90m",      # Gray
        logging.INFO: "\033[0m",        # Default
        logging.WARNING: "\033[33m",    # Yellow
        logging.ERROR: "\033[31m",      # Red
        logging.CRITICAL: "\033[1;31m", # Bold Red
    }
    RESET = "\033[0m"

    def format(self, record):
        color = self.COLORS.get(record.levelno, self.RESET)
        message = super().format(record)
        return f"{color}{message}{self.RESET}"


def get_logger(name: str = "bot") -> logging.Logger:
    """Get or create a named logger with console + file handlers."""
    logger = logging.getLogger(name)

    if logger.handlers:
        return logger  # Already configured

    logger.setLevel(logging.DEBUG)

    # Console handler — INFO+ with emoji support
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(EmojiFormatter("%(message)s"))
    logger.addHandler(console)

    # File handler — DEBUG+ with timestamps
    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s | %(name)-12s | %(levelname)-7s | %(message)s")
    )
    logger.addHandler(file_handler)

    return logger
