"""
main.py
───────
Application entry point.

Startup sequence:
  1. Connect to MongoDB Atlas
  2. Build the Telegram Application (handlers registered)
  3. Build and start the APScheduler
  4. Start the bot (webhook on Render, polling locally)
  5. On shutdown: stop scheduler, disconnect MongoDB

Run locally:
  python main.py

Run in production (Render sets WEBHOOK_URL automatically via env var):
  python main.py
"""

import asyncio
import sys

from database.mongo import connect as mongo_connect, disconnect as mongo_disconnect
from bot.bot import build_application, start_webhook, start_polling
from scheduler.jobs import build_scheduler
from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)


async def main() -> None:
    logger.info("=" * 60)
    logger.info("  AI Shopping Agent — Starting up")
    logger.info(f"  Mode: {'WEBHOOK' if config.is_webhook_mode() else 'POLLING'}")
    logger.info(f"  DB:   {config.DB_NAME}")
    logger.info(f"  Model:{config.GROQ_MODEL}")
    logger.info("=" * 60)

    # ── 1. Connect to MongoDB ──────────────────────────────────────────────
    await mongo_connect()

    # ── 2. Build Telegram Application ─────────────────────────────────────
    app = build_application()

    # ── 3. Build and start the scheduler ──────────────────────────────────
    scheduler = build_scheduler(app.bot)
    scheduler.start()
    logger.info("Scheduler started.")

    # ── 4. Start the bot ───────────────────────────────────────────────────
    try:
        if config.is_webhook_mode():
            await start_webhook(app)
        else:
            await start_polling(app)
    finally:
        # ── 5. Graceful shutdown ───────────────────────────────────────────
        logger.info("Shutting down…")
        scheduler.shutdown(wait=False)
        await mongo_disconnect()
        logger.info("Shutdown complete.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Interrupted by user.")
        sys.exit(0)
