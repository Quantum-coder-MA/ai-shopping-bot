"""
bot/bot.py
──────────
Initializes the Telegram Application and registers all handlers.
Supports both webhook mode (production on Render) and polling (local dev).
"""

from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
)

from bot.handlers import (
    start_handler,
    help_handler,
    search_handler,
    monitor_handler,
    subscriptions_handler,
    stop_handler,
    button_callback_handler,
    message_handler,
)
from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)


def build_application() -> Application:
    """
    Build and configure the Telegram Application.
    Registers every handler and returns the application object.
    """
    app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()

    # ── Command handlers ─────────────────────────────────────────────────
    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(CommandHandler("help", help_handler))
    app.add_handler(CommandHandler("search", search_handler))
    app.add_handler(CommandHandler("monitor", monitor_handler))
    app.add_handler(CommandHandler("subscriptions", subscriptions_handler))
    app.add_handler(CommandHandler("stop", stop_handler))

    # ── Inline keyboard callbacks ─────────────────────────────────────────
    app.add_handler(CallbackQueryHandler(button_callback_handler))

    # ── Free-text message handler ─────────────────────────────────────────
    # Catches all non-command text messages
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler)
    )

    logger.info("Telegram handlers registered.")
    return app


async def start_webhook(app: Application) -> None:
    """
    Start the bot in webhook mode (Render.com production).
    Render provides HTTPS automatically.
    """
    webhook_path = f"/webhook/{config.TELEGRAM_BOT_TOKEN}"
    webhook_full_url = f"{config.WEBHOOK_URL.rstrip('/')}{webhook_path}"

    logger.info(f"Starting webhook on {webhook_full_url}")

    await app.bot.set_webhook(
        url=webhook_full_url,
        drop_pending_updates=True,
    )

    await app.run_webhook(
        listen="0.0.0.0",
        port=config.PORT,
        url_path=webhook_path,
        webhook_url=webhook_full_url,
        drop_pending_updates=True,
    )


async def start_polling(app: Application) -> None:
    """Start the bot in polling mode (local development)."""
    logger.info("Starting bot in polling mode…")
    await app.run_polling(drop_pending_updates=True)
