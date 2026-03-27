"""
utils/config.py
───────────────
Centralized configuration loaded from environment variables.
All other modules import from here — never from os.environ directly.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Application-wide settings."""

    # ── Telegram ──────────────────────────────────────────────────────────
    TELEGRAM_BOT_TOKEN: str = os.environ["TELEGRAM_BOT_TOKEN"]
    WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", "")           # empty = polling mode
    PORT: int = int(os.getenv("PORT", "8000"))

    # ── MongoDB ───────────────────────────────────────────────────────────
    MONGO_URI: str = os.environ["MONGO_URI"]
    DB_NAME: str = os.getenv("DB_NAME", "shopping_bot")

    # ── Groq / LLM ────────────────────────────────────────────────────────
    GROQ_API_KEY: str = os.environ["GROQ_API_KEY"]
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama3-8b-8192")

    # ── Scraping ──────────────────────────────────────────────────────────
    SCRAPER_TIMEOUT_MS: int = int(os.getenv("SCRAPER_TIMEOUT_MS", "30000"))
    SCRAPER_HEADLESS: bool = os.getenv("SCRAPER_HEADLESS", "true").lower() == "true"

    # ── Search ────────────────────────────────────────────────────────────
    MAX_RESULTS: int = int(os.getenv("MAX_RESULTS", "10"))

    # ── Scheduler ─────────────────────────────────────────────────────────
    SCHEDULER_INTERVAL_MINUTES: int = int(
        os.getenv("SCHEDULER_INTERVAL_MINUTES", "5")
    )

    # ── Logging ───────────────────────────────────────────────────────────
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()

    @classmethod
    def is_webhook_mode(cls) -> bool:
        """Returns True when a webhook URL is configured (production)."""
        return bool(cls.WEBHOOK_URL)


# Singleton instance used throughout the app
config = Config()
