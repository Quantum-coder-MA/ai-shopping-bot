"""
scheduler/jobs.py
─────────────────
Background job scheduler powered by APScheduler.

Jobs:
  • refresh_subscriptions  — runs every N minutes (config.SCHEDULER_INTERVAL_MINUTES)
    For each active subscription:
      1. Re-run the search with the stored parsed query
      2. Pass results to alert_service.process_subscription_alerts
      3. Alerts are sent if new listings or price drops are detected

The scheduler is started once in main.py and runs in the background
alongside the Telegram bot event loop.
"""

from __future__ import annotations

import asyncio

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from telegram import Bot

from database.models import get_all_active_subscriptions
from services.search_service import run_search
from services.alert_service import process_subscription_alerts
from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)


async def refresh_subscriptions(bot: Bot) -> None:
    """
    Main background job: refresh all active subscriptions and dispatch alerts.

    This function is called by APScheduler on a fixed interval.
    It runs all subscription searches concurrently using asyncio.gather.
    """
    logger.info("⏰ Scheduler: refresh_subscriptions started.")

    subscriptions = await get_all_active_subscriptions()
    if not subscriptions:
        logger.info("  No active subscriptions. Sleeping.")
        return

    logger.info(f"  Processing {len(subscriptions)} subscription(s).")

    # Process each subscription concurrently
    tasks = [
        _process_single_subscription(bot, sub)
        for sub in subscriptions
    ]
    await asyncio.gather(*tasks)

    logger.info("⏰ Scheduler: refresh_subscriptions complete.")


async def _process_single_subscription(bot: Bot, sub: dict) -> None:
    """
    Safely process one subscription: scrape → alert → update cache.
    Exceptions are caught per subscription so one failure doesn't block others.
    """
    sub_id = str(sub["_id"])
    query  = sub.get("query", "unknown")

    try:
        logger.debug(f"  Processing sub {sub_id}: '{query}'")
        parsed_query = sub.get("parsed_query", {})

        if not parsed_query or not parsed_query.get("product"):
            logger.warning(f"  Sub {sub_id} has no valid parsed_query, skipping.")
            return

        # Re-run the search
        current_results = await run_search(parsed_query)

        # Diff results against cache and send alerts
        await process_subscription_alerts(bot, sub, current_results)

    except Exception as e:
        logger.error(f"  Error processing sub {sub_id}: {e}", exc_info=True)


# ─── Scheduler factory ─────────────────────────────────────────────────────────

def build_scheduler(bot: Bot) -> AsyncIOScheduler:
    """
    Create and configure the APScheduler instance.

    Args:
        bot: Telegram Bot instance, passed to jobs for sending alerts.

    Returns:
        Configured AsyncIOScheduler (not yet started).
    """
    scheduler = AsyncIOScheduler()

    scheduler.add_job(
        func=refresh_subscriptions,
        trigger=IntervalTrigger(minutes=config.SCHEDULER_INTERVAL_MINUTES),
        args=[bot],
        id="refresh_subscriptions",
        name="Refresh all active deal subscriptions",
        replace_existing=True,
        max_instances=1,        # Prevent overlapping runs
        coalesce=True,          # Skip missed runs if previous is still running
    )

    logger.info(
        f"Scheduler configured: refresh_subscriptions every "
        f"{config.SCHEDULER_INTERVAL_MINUTES} minute(s)."
    )
    return scheduler
